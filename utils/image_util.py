import io
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Dict
import cv2
import numpy as np
from PIL import Image

from core.config import settings
from core.logger import logger
from dependencies.rustfs_client import rustfs_client
from db.session import get_db
from models.image import ImageMaster
from fastapi import APIRouter, Depends, HTTPException, status, Query
from db.session import get_db
from sqlalchemy.orm import Session


def file_object_to_cv2(file_obj: Any) -> Optional[np.ndarray]:
    """
    从文件对象转换为OpenCV格式（BGR）
    :param file_obj: PIL.Image / bytes / 可读取文件对象
    :return: cv2图像（BGR）/ None
    """
    try:
        # 统一转为PIL图像
        if isinstance(file_obj, Image.Image):
            pil_img = file_obj.convert('RGB')
        elif isinstance(file_obj, bytes):
            img_stream = io.BytesIO(file_obj)
            pil_img = Image.open(img_stream).convert('RGB')
        elif hasattr(file_obj, 'read'):
            pil_img = Image.open(file_obj).convert('RGB')
        else:
            raise ValueError("不支持的文件对象类型")

        # PIL → OpenCV（RGB→BGR）
        cv2_img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        return cv2_img

    except Exception as e:
        logger.error(f"文件对象转CV2失败: {e}", exc_info=True)
        return None


def pil_to_bytes(pil_img: Image.Image, img_format: str = None, quality: int = 100) -> bytes:
    """PIL图像转字节数据"""
    img_byte_arr = io.BytesIO()
    img_format = img_format or pil_img.format or "JPEG"
    pil_img.save(img_byte_arr, format=img_format.upper(), quality=quality)
    return img_byte_arr.getvalue()


def crop_image(pil_img: Image.Image, coordinate: list, current_time: datetime) -> Image.Image:
    """裁剪图片"""
    try:
        cropped_img = pil_img.crop(coordinate)
        logger.info(f"图片裁剪成功，坐标：{coordinate}")
        return cropped_img
    except Exception as e:
        logger.error(f"图片裁剪失败: {e}", exc_info=True)
        raise


def split_bucket_and_object_key(match_img_path: str) -> tuple[str, str]:
    """
    按 / 拆分match_img路径为bucket_name和object_key
    :param match_img_path: 格式如 "sensitiveimage/img_in_image_box_647_352_802_548.jpg" 的路径字符串
    :return: (bucket_name, object_key) 元组
    """
    # 处理空值/None情况
    if not match_img_path or match_img_path.strip() == "":
        raise ValueError("match_img_path 不能为空")

    # 去除首尾空格，避免干扰
    clean_path = match_img_path.strip()

    # 按第一个 / 拆分
    split_index = clean_path.find("/")
    if split_index == -1:
        # 没有 / 的情况（边界处理）：bucket_name为路径本身，object_key为空
        bucket_name = clean_path
        object_key = ""
    else:
        # 正常拆分：左边是bucket_name，右边是object_key
        bucket_name = clean_path[:split_index]
        object_key = clean_path[split_index + 1:]  # +1 去掉 / 本身

    return bucket_name, object_key

def save_original_file(
        pil_img: Image.Image,
        current_time: datetime,
        db: Session = Depends(get_db)
) -> Dict[str, Any]:
    """
    保存图片到OSS并将图片信息存入PostgreSQL，统一异常捕获
    :param pil_img: PIL图像对象
    :param current_time: 当前时间
    :param db: 数据库会话（FastAPI依赖注入）
    :return: 包含OSS上传结果和数据库存储信息的字典
    """
    # 初始化返回结果
    result = {}
    try:
        # ========== 1. 构建OSS路径和参数 ==========
        bucket_name = current_time.strftime("%Y-%m-%d")
        timestamp_str = current_time.strftime("%Y%m%d%H%M%S%f")[:-3]
        object_key = f"{timestamp_str}/original_image.jpg"

        # PIL图像转字节数据
        img_bytes = pil_to_bytes(pil_img)

        # 计算图片大小（MB，保留2位小数）
        image_size_mb = round(len(img_bytes) / 1024 / 1024, 2)

        # 获取文件后缀（兼容PIL格式）
        image_ext = f".{pil_img.format.lower()}" if pil_img.format else ".jpg"

        # 映射Content-Type（适配OSS预览）
        content_type_map = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif'
        }
        content_type = content_type_map.get(image_ext, 'application/octet-stream')

        # ========== 2. 上传图片到OSS ==========
        upload_result = rustfs_client.upload_data(
            bucket_name=bucket_name,
            data=img_bytes,
            object_name=object_key,
            content_type=content_type
        )
        if not upload_result.get("success"):
            raise Exception(f"OSS上传失败: {upload_result.get('error')}")

        logger.info(f"图片上传OSS成功，路径：{bucket_name}/{object_key}")

        # ========== 3. 保存图片信息到PostgreSQL ==========
        db_image = ImageMaster(
            bucket_name=bucket_name,
            object_key=f"{timestamp_str}/original_image",  # 与OSS object_key对应
            image_size=image_size_mb,
            image_ext=image_ext
        )
        db.add(db_image)
        db.commit()
        db.refresh(db_image)  # 刷新获取数据库自动生成的字段（如created_time）

        logger.info(
            f"图片信息存入PostgreSQL成功，ID：{db_image.id if hasattr(db_image, 'id') else bucket_name + '/' + object_key}")

        # ========== 4. 组装返回结果 ==========
        result = {
            "bucket_name": bucket_name,
            "object_key": object_key,
            "image_size_mb": image_size_mb,
            "image_ext": image_ext,
            "upload_result": upload_result,
            "db_record_id": db_image.id if hasattr(db_image, 'id') else None  # 补充数据库记录ID
        }

    except Exception as e:
        # 数据库操作异常时回滚
        if db:
            db.rollback()
        logger.error(f"保存原图（OSS+数据库）失败: {e}", exc_info=True)
        raise  # 抛出异常让上层处理（如FastAPI返回500）

    return result
