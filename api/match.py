from datetime import datetime
import io
from typing import Any

from PIL import Image

from core.logger import logger
from services.sensitive_service import process_sensitive_match

from sqlalchemy.orm import Session
from core.constants import HttpStatus

from db.session import get_db
from models.response import BaseResponse

from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File

router = APIRouter()

@router.post("/process", summary="匹配敏感词敏感图", response_model=BaseResponse[None])
async def process(
        file: UploadFile = File(...),
        db: Session = Depends(get_db)  # 依赖参数放前面（无查询模型时，直接放依赖）

):
    try:
        # 读取文件内容（bytes）
        file_bytes = await file.read()
        # 转为字节流，再用PIL打开（避免写入本地文件）
        img_stream = io.BytesIO(file_bytes)
        pil_image = Image.open(img_stream)

        # 文件基本校验
        if file is None:
            raise ValueError("文件不能为空")
        current_time = datetime.now()

        # 调用处理函数
        result = await process_sensitive_match(pil_image, current_time, db)
    except Exception as e:
        logger.error(f"处理敏感内容失败: {e}", exc_info=True)
    return BaseResponse(
        code=HttpStatus.OK,
        msg="获取信息成功",
        data=None
    )