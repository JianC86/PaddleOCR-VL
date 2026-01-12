import json
from datetime import datetime
from typing import Any, List, Dict
from PIL import Image
from paddleocr import PaddleOCRVL
from services.faiss_service import RustFSSIFTFAISSBuilder
from db.session import get_db
from sqlalchemy.orm import Session
from core.logger import logger
from core.config import settings
from utils.image_util import (
    file_object_to_cv2, save_original_file, crop_image, pil_to_bytes, split_bucket_and_object_key
)
# from schemas.imageMatchVo import ImageMatchResultDTO
from dependencies.rustfs_client import rustfs_client
from services.faiss_service import faiss_builder
from models.match_result import SensitiveMatchReference
from utils.id_generator import generate_match_id_with_seq
from fastapi import APIRouter, Depends, HTTPException, status, Query
from services.text_match_service import ACSensitiveWordDetector
from core.websocket_manager import ws_manager
from services.sen_dict_service import get_highest_sensitive_grade

# 初始化OCR和FAISS
paddle_ocr = PaddleOCRVL()
detector = ACSensitiveWordDetector()

def handle_sensitive_word(content: str) -> List[str]:
    """
    完整的敏感词检测流程
    Args:
        content: 待检测的文本内容
    Returns:
        命中的敏感词列表（空列表表示无命中）
    """
    # 步骤1：前置校验
    hit_words = []
    # 校验检测器是否初始化成功
    if detector is None:
        logger.error("敏感词检测器未初始化，无法执行检测")
        return hit_words
    # 校验检测器内部状态
    if not detector.is_initialized:
        logger.warning("敏感词检测器初始化未完成，跳过检测")
        return hit_words
    # 校验待检测内容
    if not isinstance(content, str) or not content.strip():
        logger.info("待检测内容为空或非字符串类型，无需检测")
        return hit_words

    # 步骤2：执行敏感词检测（核心逻辑）
    try:
        # 调用AC自动机的detect方法
        result = detector.detect(content.strip())
        # 提取命中的敏感词（去重+空值过滤）
        hit_words = [word.strip() for word in result.get("hit_words", []) if word and word.strip()]

        # 步骤3：日志增强（区分命中/未命中场景）
        if hit_words:
            logger.info(f"敏感词检测完成 | 命中敏感词数量：{len(hit_words)} | 命中列表：{hit_words}")
        else:
            logger.info("敏感词检测完成 | 未命中任何敏感词")

    except Exception as e:
        # 步骤4：异常处理（避免检测失败导致业务中断）
        logger.error(f"敏感词检测过程异常：{e}", exc_info=True)
        hit_words = []

    # 步骤5：返回去重后的命中列表
    return list(set(hit_words))  # 最终去重，确保列表无重复敏感词


# ===================== 可选：扩展功能（如需） =====================
def batch_handle_sensitive_word(content_list: List[str]) -> List[dict]:
    """
    批量检测敏感词（扩展功能）
    Args:
        content_list: 待检测的文本列表
    Returns:
        批量检测结果，格式：[{"content": "文本内容", "hit_words": ["敏感词1", ...]}, ...]
    """
    batch_result = []
    for idx, content in enumerate(content_list):
        try:
            hit_words = handle_sensitive_word(content)
            batch_result.append({
                "index": idx,
                "content": content,
                "hit_words": hit_words,
                "is_sensitive": len(hit_words) > 0
            })
        except Exception as e:
            logger.error(f"批量检测第{idx}条内容异常：{e}", exc_info=True)
            batch_result.append({
                "index": idx,
                "content": content,
                "hit_words": [],
                "is_sensitive": False,
                "error": str(e)
            })
    logger.info(f"批量敏感词检测完成 | 总条数：{len(content_list)} | 命中条数：{sum(1 for r in batch_result if r['is_sensitive'])}")
    return batch_result

def handle_sensitive_image(image_bytes: bytes) -> List[dict]:
    """匹配敏感图片"""
    try:
        similar_list = faiss_builder.search_sensitive_image(image_bytes)
        logger.info(f"敏感图片匹配完成，命中数量：{len(similar_list)}")
        return similar_list
    except Exception as e:
        logger.error(f"敏感图片匹配失败: {e}", exc_info=True)
        raise

async def process_sensitive_match(file_obj: Any, current_time, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """
    核心处理流程：匹配敏感内容
    :param file_obj: 上传的文件对象（FastAPI UploadFile）
    :return: 匹配结果
    """
    match_image_list = []
    match_word_list = []
    total_score = 0.0

    # 1. 读取文件为PIL图像
    try:
        # pil_img = Image.open(file_obj.file).convert("RGB")
        pil_img = file_obj.convert("RGB")
    except Exception as e:
        logger.error(f"读取图片失败: {e}", exc_info=True)
        raise

    # 2. 保存文件内容到OSS, 将元数据保存到postgre
    oss_result = save_original_file(pil_img, current_time, db)

    # 3. 转换为CV2格式用于OCR
    cv2_img = file_object_to_cv2(pil_img)
    if cv2_img is None:
        raise Exception("图片转换CV2格式失败")

    # 4. OCR识别
    output = paddle_ocr.predict(cv2_img)
    if not output:
        logger.warning("OCR识别无结果")
        return {
            "oss_result": oss_result,
            "match_image_list": [],
            "match_word_list": [],
            "total_score": 0.0,
            "sensitive_level": "normal"
        }

    # 5. 处理OCR结果
    timestamp_str = current_time.strftime("%Y%m%d%H%M%S%f")[:-3]
    sensitive_image_set = set()
    sensitive_text_set = set()

    for res in output:
        # 打印OCR结果
        res.print()
        res_dict = res.json

        # 保存OCR结果到OSS
        res_json_str = json.dumps(res_dict, ensure_ascii=False, indent=2)
        res_bytes = res_json_str.encode("utf-8")
        json_object_key = f"{timestamp_str}/res.json"
        rustfs_client.upload_data(
            bucket_name=oss_result["bucket_name"],
            data=res_bytes,
            object_name=json_object_key,
            content_type="application/json; charset=utf-8"
        )

        # 解析识别结果
        res_data = res_dict.get("res", {})
        parsing_res_list = res_data.get("parsing_res_list", [])

        # 存储识别的原图(带框)
        # rec_img = res.img
        # rec_object_key = f"{timestamp_str}/rec.jpg"


        '''
            匹配处理
        '''
        text = ""
        for detail in parsing_res_list:
            block_label = detail.get("block_label")
            # 文本检测
            if block_label != "image":
                content = detail.get("block_content")
                text = text + content
            # 图片检测
            else:
                coordinate = detail.get("block_bbox", [])
                if not coordinate:
                    continue
                # 裁剪图片
                cropped_img = crop_image(pil_img, coordinate, current_time)
                # 转字节
                cropped_bytes = pil_to_bytes(cropped_img)
                # 匹配敏感图片
                similar_imgs = handle_sensitive_image(cropped_bytes)
                # 上传裁剪后的图片
                coord_str = "_".join(map(str, coordinate))
                crop_object_key = f"{timestamp_str}/{coord_str}.jpg"
                rustfs_client.upload_data(
                    bucket_name=oss_result["bucket_name"],
                    data=cropped_bytes,
                    object_name=crop_object_key
                )
                # 收集匹配结果
                for match_img in similar_imgs:
                    match_img = match_img.get("rustfs_path")
                    match_bucket, match_object = split_bucket_and_object_key(match_img)
                    # bucket_and_key = f"{match_bucket}/{match_object}"
                    pred_parsing = rustfs_client.get_file_url(match_bucket, match_object)
                    sensitive_image_set.add(pred_parsing)
                    # match_image_list.append(match_img)

        logger.info(f"提取文本： {text}")
        hit_words = handle_sensitive_word(text)
        sensitive_text_set.update(hit_words)

        sensitive_image_list = list(sensitive_image_set)
        sensitive_text_list = list(sensitive_text_set)

        # 存储匹配结果
        # ========== 3. 保存图片信息到PostgreSQL ==========
        sensitive_text_str = ",".join(sensitive_text_set) if sensitive_text_set else ""
        sensitive_image_str = ",".join(sensitive_image_set) if sensitive_image_set else ""
        db_match_result = SensitiveMatchReference(
            match_id=generate_match_id_with_seq(timestamp_str, db),
            bucket_name=oss_result["bucket_name"],
            object_key=oss_result["object_key"],
            extract_content=json_object_key,
            extract_image="",
            match_score=0,
            sensitive_text=sensitive_text_str,
            sensitive_image=sensitive_image_str
        )
        db.add(db_match_result)
        db.commit()
        db.refresh(db_match_result)  # 刷新获取数据库自动生成的字段（如created_time）

    # 判定敏感等级
    # sensitive_level = "high" if total_score > 5 else "medium" if total_score > 0 else "normal"
    sensitive_level = get_highest_sensitive_grade(sensitive_image_list, sensitive_text_list, db)

    #只能展示访问
    #original_image_url = rustfs_client.get_presigned_url(oss_result["bucket_name"], oss_result["object_key"])

    # 能一直访问
    original_image_url = rustfs_client.get_file_url(oss_result["bucket_name"], oss_result["object_key"])


    # 6. 构建结果
    result = {
        "rustfs_path": str(original_image_url),
        "match_image_list": list(sensitive_image_set),
        "match_word_list": list(sensitive_text_set),
        "sensitive_level": sensitive_level
    }
    await ws_manager.push_result(result)

    logger.info(f"敏感内容匹配完成，等级：{sensitive_level}，总分：{total_score}")
    return result


