import io
import json
import os
from aifc import Error
from datetime import time, datetime
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image
from anyio.streams import file
from paddleocr import PaddleOCRVL
import cv2
from faiss import RustFSSIFTFAISSBuilder
from ImageMatchResultDto import ImageMatchResultDTO

import logging
from typing import Optional

from pydantic import EmailStr
from sqlalchemy.orm import Session
from db.session import get_db
from fastapi import APIRouter, Depends, HTTPException, status, Query

from rustFsUtil import RustFSClient

"""
主处理函数：匹配敏感内容

Args:
    deviceName: 设备名称
    file: 上传的文件对象（需要根据你的实际文件类型调整）

Returns:
    匹配结果字典
"""
'''
    将图片保存到oss中
'''
client = RustFSClient(
    endpoint="http://localhost:9000",  # RustFS服务器地址
    access_key="rustfsadmin",  # 你的访问密钥
    secret_key="rustfsadmin",  # 你的秘密密钥
    region="us-east-1",  # 区域
    secure=False  # 是否用HTTPS
)
# 可选：先检查连接是否正常（避免创建桶时因连接问题失败）
if not client.check_connection():
    print("❌ 无法连接到RustFS服务器，创建桶失败")
    # return


def matchSensitive(file: Any) -> None:
    # 文件基本校验
    if file is None:
        raise ValueError("文件不能为空")
    current_time = datetime.now()

    # 调用处理函数
    result = handleProceed(file, current_time)
    return result


"""
    处理图像并匹配敏感内容

    Args:
        deviceName: 设备名称
        file: 文件对象
        currentTime: 当前时间戳

    Returns:
        处理结果
    """


def handleProceed(file: Any, current_time: int) -> None:
    # 保存图像信息
    match_image_list = []
    match_word_list = []
    total_score = 0
    try:
        '''
            1. 原图像存进oss中，记录存进postgre中
        '''
        saved_image_path = saveImage(file, current_time)
        print(f"图像已保存到: {saved_image_path}")
        '''
            2. 原图像存进本地temp目录，用于大模型读取
        '''
        ## 将二进制文件存到本地
        str_timestamp = current_time.strftime("%Y%m%d%H%M%S") + current_time.strftime("%f")[:3]
        # local_save_path = "./temp/" + str_timestamp + ".jpg"
        # # 确保保存目录存在（不存在则创建）
        # os.makedirs(os.path.dirname(local_save_path), exist_ok=True)
        #
        # # 用wb模式（二进制写入）保存
        # with open(local_save_path, 'wb') as f:
        #     f.write(file)  # 写入二进制数据
        #
        # print(f"✅ 二进制数据已保存到：{local_save_path}")
        # print(f"文件大小：{os.path.getsize(local_save_path)} 字节")

        # 二进制流转CV2模式
        cv2_img = file_object_to_cv2(file)
        '''
           3.调用大模型
        '''
        localdate = current_time.strftime("%Y-%m-%d")
        output_dir = Path("./output/" + str_timestamp)
        output_dir.mkdir(parents=True, exist_ok=True)

        # 英伟达 GPU

        pipeline = PaddleOCRVL()
        output = pipeline.predict(cv2_img)

        '''
            4.处理大模型结果
        '''
        if output is None:
            return

        for res in output:
            res.print()  # 打印预测的结构化输出
            res_dict = res.json  # 假设res.json是字典类型
            # 2. 字典→JSON字符串（ensure_ascii=False保证中文正常，indent美化格式）
            res_json_str = json.dumps(res_dict, ensure_ascii=False, indent=2)
            # 3. JSON字符串→bytes（UTF-8编码，OSS存储推荐编码）
            res_bytes = res_json_str.encode("utf-8")
            # ========== 上传到OSS ==========
            # 定义OSS对象名称（保持你的路径逻辑）
            json_path = f"{str_timestamp}/res.json"

            # 调用upload_data上传字节数据（适配你之前的upload_data方法参数）
            upload_result = client.upload_data(
                bucket_name=localdate,  # 桶名称
                data=res_bytes,  # 转换后的字节数据
                object_name=json_path,  # 对象路径
                content_type="application/json; charset=utf-8"  # 指定JSON类型，便于前端解析
            )

            # 识别记录表记录识别状态
            json_str = res_dict.get('res')
            parsed_dict = json_str.get('parsing_res_list')

            sensitve_image_list = set()
            sensitve_text_list = set()
            total_score = 0.0

            for detail in parsed_dict:
                if (detail.get('block_label') != 'image'):
                    content = detail.get('content')
                    result = detector.detect(content)
                    for idx, hitword in enumerate(result['hit_words']):
                        sensitve_text_list.add(hitword)
                        # 查数据库计算分数 text_score +=
                    text_match_result = ImageMatchResultDTO(sensitve_image_list, similar_score_list, image_score)
                    print(f"命中敏感词列表：{result['hit_words']}")
                    print(f"命中敏感词数量：{result['hit_count']}")
                    # match_word = handleWord(detail)
                    # match_word_list.append(match_word)

                else:
                    coordinate = detail.get('block_bbox')
                    image_res = crop_image(file, coordinate, current_time)
                    # 保存到OSS对象存储
                    coord_str = "_".join(map(str, coordinate))
                    object_key = f"{str_timestamp}/{coord_str} + .jpg"
                    oss_path = client.upload_data(localdate, image_res, object_key)
                    # 匹配图案库
                    match_imgs = handleImage(image_res, coordinate)
                    for match_img in match_imgs:
                        sensitve_image_list.add(match_img['rustfs_path'])
                        ## 查询数据库，得到的敏感得分，image_score += 得分
                    image_match_result = ImageMatchResultDTO(sensitve_image_list, similar_score_list, image_score)

        # 将匹配结果存进数据库,两个list变成json，送入数据库

        # 根据总分判断敏感等级，包装成返回dto



    except Error as e:
        print(f"数据库操作出错: {e}")


# 需要返回
def handleWord():
    # 算法校验
    return


def handleImage(image_res, coordinate):
    faiss = RustFSSIFTFAISSBuilder()
    img_byte_arr = io.BytesIO()
    # 保留原图格式（JPEG/PNG），quality=100避免压缩
    file.save(img_byte_arr, format=file.format, quality=100)
    # 步骤2：将BytesIO转为bytes类型（upload_data要求的参数类型）
    img_bytes = img_byte_arr.getvalue()  # 核心：获取字节流的bytes数据，无需操作指针
    similar_list = faiss.search_sensitive_image(img_bytes)
    return similar_list


def saveImage(file, current_time):
    """
        保存图片信息到PostgreSQL数据库的image_master表
        :param file: 文件对象（需包含size()方法和文件名属性）
        :param current_time: 当前时间，用于拼接object_key
        :param object_name: 设备名称，用于拼接object_key
        """
    client = RustFSClient(
        endpoint="http://localhost:9000",  # RustFS服务器地址
        access_key="rustfsadmin",  # 你的访问密钥
        secret_key="rustfsadmin",  # 你的秘密密钥
        region="us-east-1",  # 区域
        secure=False  # 是否用HTTPS
    )
    # 可选：先检查连接是否正常（避免创建桶时因连接问题失败）
    if not client.check_connection():
        print("❌ 无法连接到RustFS服务器，创建桶失败")
        # return

    # 获取今日日期（格式：YYYY-MM-DD）
    bucket_name = current_time.strftime("%Y-%m-%d")
    object_key = f"{current_time.strftime('%Y%m%d%H%M%S%f')[:-3]}/original_image"
    # 步骤1：将PIL图像写入BytesIO字节流
    img_byte_arr = io.BytesIO()
    # 保留原图格式（JPEG/PNG），quality=100避免压缩
    file.save(img_byte_arr, format=file.format, quality=100)
    # 步骤2：将BytesIO转为bytes类型（upload_data要求的参数类型）
    img_bytes = img_byte_arr.getvalue()  # 核心：获取字节流的bytes数据，无需操作指针

    # ========== 3. 计算文件大小（基于bytes） ==========
    image_size = len(img_bytes)  # bytes类型可直接用len获取字节数
    image_size_mb = round(image_size / 1024 / 1024, 2)  # 转MB（保留2位小数）

    # ========== 4. 获取文件后缀名（适配PIL对象） ==========
    image_ext = ""
    # 优先从PIL的filename属性获取（原始文件路径）
    if hasattr(file, 'filename') and file.filename:
        image_ext = os.path.splitext(file.filename)[1].lower()
    # 兜底：从PIL的format属性推导（如JPEG→.jpg，PNG→.png）
    elif hasattr(file, 'format') and file.format:
        image_ext = f".{file.format.lower()}"

    # ========== 5. 适配upload_data方法的参数，上传图片 ==========
    # 可选：设置content_type（根据图片格式自动匹配，更规范）
    content_type_map = {
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.gif': 'image/gif'
    }
    content_type = content_type_map.get(image_ext, 'application/octet-stream')

    # 调用oss的upload_data方法（参数完全匹配）
    upload_result = client.upload_data(
        bucket_name=bucket_name,
        data=img_bytes,  # 传bytes类型，而非BytesIO
        object_name=object_key,
        content_type=content_type,  # 可选：指定图片类型，便于前端预览
        metadata=None  # 如需自定义元数据可传入，如{'image_width': file.size[0]}
    )

    # ========== 6. 上传结果校验（可选） ==========
    if not upload_result.get('success'):
        # logger.error(f"❌ 图片上传失败: {upload_result.get('error')}")
        # 可根据业务抛出异常或返回错误
        raise Exception(f"图片上传失败: {upload_result.get('error')}")

    '''
        将原图信息保存到RustFS和数据库
    '''
    # 2. 连接数据库并插入数据



def save_to_oss(file, bucket_name, object_key):
    """
        保存图片信息到PostgreSQL数据库的image_master表
        :param file: 文件对象（需包含size()方法和文件名属性）
        :param object_key: 对象键（文件名）
        """
    client = RustFSClient(
        endpoint="http://localhost:9000",  # RustFS服务器地址
        access_key="rustfsadmin",  # 你的访问密钥
        secret_key="rustfsadmin",  # 你的秘密密钥
        region="us-east-1",  # 区域
        secure=False  # 是否用HTTPS
    )
    # 可选：先检查连接是否正常（避免创建桶时因连接问题失败）
    if not client.check_connection():
        print("❌ 无法连接到RustFS服务器，创建桶失败")
        # return

    # 步骤1：将PIL图像写入BytesIO字节流
    img_byte_arr = io.BytesIO()
    # 保留原图格式（JPEG/PNG），quality=100避免压缩
    file.save(img_byte_arr, format=file.format, quality=100)
    # 步骤2：将BytesIO转为bytes类型（upload_data要求的参数类型）
    img_bytes = img_byte_arr.getvalue()  # 核心：获取字节流的bytes数据，无需操作指针

    # ========== 4. 获取文件后缀名（适配PIL对象） ==========
    image_ext = ""
    # 优先从PIL的filename属性获取（原始文件路径）
    if hasattr(file, 'filename') and file.filename:
        image_ext = os.path.splitext(file.filename)[1].lower()
    # 兜底：从PIL的format属性推导（如JPEG→.jpg，PNG→.png）
    elif hasattr(file, 'format') and file.format:
        image_ext = f".{file.format.lower()}"

    # ========== 5. 适配upload_data方法的参数，上传图片 ==========
    # 可选：设置content_type（根据图片格式自动匹配，更规范）
    content_type_map = {
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.gif': 'image/gif'
    }
    content_type = content_type_map.get(image_ext, 'application/octet-stream')

    # 调用oss的upload_data方法（参数完全匹配）
    upload_result = client.upload_data(
        bucket_name=bucket_name,
        data=img_bytes,  # 传bytes类型，而非BytesIO
        object_name=object_key,
        content_type=content_type,  # 可选：指定图片类型，便于前端预览
        metadata=None  # 如需自定义元数据可传入，如{'image_width': file.size[0]}
    )

    # ========== 6. 上传结果校验（可选） ==========
    if not upload_result.get('success'):
        # logger.error(f"❌ 图片上传失败: {upload_result.get('error')}")
        # 可根据业务抛出异常或返回错误
        raise Exception(f"图片上传失败: {upload_result.get('error')}")

    '''
        将原图信息保存到RustFS和数据库
    '''



def crop_image(file: Any, coordinate: list, current_time: Any) -> str:
    output_dir = Path("./output")
    output_dir.mkdir(exist_ok=True)  # 确保输出目录存在

    # 生成新图像路径（加序号避免覆盖）
    str_timestamp = current_time.strftime("%Y%m%d%H%M%S") + current_time.strftime("%f")[:3]
    coord_str = "_".join(map(str, coordinate))
    # new_img_path = output_dir / str_timestamp / "crop" / coord_str + ".jpg"

    # 裁剪并保存
    try:
        cropped_img = file.crop(coordinate)
    except Exception as e:
        print(f"处理裁剪项失败：{e}")

    # 关闭原图像（可选）
    # original_img.close()

    return cropped_img


import io
import cv2
import numpy as np
from PIL import Image
from typing import Any


def file_object_to_cv2(file_obj) -> Any:
    """
    从文件对象（二进制流/PIL图像）转换为OpenCV格式（BGR），用于OCR识别

    Args:
        file_obj: 支持的类型：
                  - bytes：二进制字节数据
                  - 可读取的文件对象：BytesIO/Flask/Django上传文件对象
                  - PIL.Image对象：直接转换为cv2格式

    Returns:
        cv2格式图像（BGR）/ None（转换失败）
    """
    try:
        # 1. 处理不同类型的输入，统一转为PIL图像
        if isinstance(file_obj, Image.Image):
            # 新增：直接处理PIL图像对象（核心修改点）
            pil_img = file_obj.convert('RGB')
        elif isinstance(file_obj, bytes):
            # 二进制字节流 → BytesIO → PIL图像
            img_stream = io.BytesIO(file_obj)
            pil_img = Image.open(img_stream).convert('RGB')
        elif hasattr(file_obj, 'read'):
            # 可读取的文件对象（BytesIO/上传文件）→ PIL图像
            pil_img = Image.open(file_obj).convert('RGB')
        else:
            raise ValueError(
                "不支持的文件对象类型！仅支持：PIL.Image对象 / bytes二进制数据 / 可读取的文件流（如BytesIO）"
            )

        # 2. PIL图像 → OpenCV格式（BGR）（PaddleOCR-VL要求的格式）
        cv2_img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

        return cv2_img

    except Exception as e:
        print(f"文件对象转CV2格式失败: {e}")
        return None


if __name__ == "__main__":
    img = Image.open("./test4.jpg")
    matchSensitive(img)
