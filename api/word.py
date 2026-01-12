# 开发人员：SRX
# 开发时间：2026/1/6 18:07
from typing import Optional

from fastapi import Query, UploadFile, File
import logging

from sqlalchemy.orm import Session
from core.constants import HttpStatus
from core.security import get_current_user
from crud.word import get_word_list, create_sensitive_word, get_word_by_sensitive_word, get_word_by_sensitive_id, \
    get_word_by_sensitive_ids,get_word_by_sensitive_image

from db.session import get_db
from models.response import BaseResponse
from models.user import User
from schemas.page import PageParams

from fastapi import APIRouter, Depends, HTTPException, status,UploadFile, File, HTTPException
from schemas.page import PageResponse
from schemas.word import WordResponse, WordCreate, WordUpdateRequest, WordIds
from dependencies.rustfs_client import rustfs_client

from fastapi.responses import JSONResponse
import hashlib  # 哈希计算核心模块
import os

router = APIRouter()


@router.post("/uploadfile", summary="上传图片到RustFS")
async def upload_image_to_oss(file: UploadFile = File(...)):
    try:
        # 1. 校验文件类型（仅允许图片）
        allowed_extensions = {"jpg", "jpeg", "png", "gif"}
        # 处理无后缀的异常情况
        if "." not in file.filename:
            raise HTTPException(status_code=400, detail="文件无后缀，无法识别图片格式")

        file_ext = file.filename.split(".")[-1].lower()
        if file_ext not in allowed_extensions:
            raise HTTPException(status_code=400, detail="仅支持 jpg/jpeg/png/gif 格式的图片")

        # 2. 读取文件内容（bytes）
        file_bytes = await file.read()
        if not file_bytes:
            raise HTTPException(status_code=400, detail="上传的文件内容为空")

        # 3. 计算文件内容的MD5哈希值（核心：用内容哈希而非文件名，避免重复）
        # 可选：SHA256 替换 MD5 → hashlib.sha256(file_bytes).hexdigest()
        file_md5 = hashlib.md5(file_bytes).hexdigest()

        # 4. 构造 object_name（哈希值 + 文件后缀，保证唯一性+可识别格式）
        object_name = f"{file_md5}.{file_ext}"

        bucket_name = 'sensitiveimage'

        # 5. 自动识别文件的 Content-Type（避免手动指定出错）
        content_type_map = {
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "png": "image/png",
            "gif": "image/gif"
        }
        content_type = content_type_map[file_ext]

        # 6. 调用 rustfs_client 上传到 OSS
        upload_result = rustfs_client.upload_data(
            bucket_name=bucket_name,
            data=file_bytes,
            object_name=object_name,  # 使用哈希值作为object_name
            content_type=content_type
        )

        # 7. 构造并返回公开URL（根据 rustfs 返回结果调整）
        # 假设 upload_result 包含公开访问的url字段，若没有则拼接：
        # public_url = f"https://{bucket_name}.your-oss-endpoint/{object_name}"
        url = rustfs_client.get_file_url(bucket_name, object_name)
        return BaseResponse(
            code=HttpStatus.OK,
            msg="文件上传成功",
            data=url
        )

    except HTTPException as e:
        # 主动抛出的业务异常
        raise e
    except Exception as e:
        # 其他未知异常（如OSS连接失败、rustfs调用异常）
        raise HTTPException(status_code=500, detail=f"文件上传失败：{str(e)}")



@router.get("/list", summary="敏感词-分页查询", response_model=PageResponse)
def get_word_page(
        media_type: Optional[str] = Query(None, description="敏感内容类型"),
        sensitive_word: Optional[str] = Query(None, description="敏感词"),
        category: Optional[int] = Query(None, description="敏感词类型"),
        status: Optional[str] = Query(None, description="敏感词/图案状态"),
        sensitive_grade: Optional[int] = Query(None, description="敏感等级"),
        page_params: PageParams = Depends(),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user)
):
    logging.info(f"当前登录用户：{current_user.user_account}")

    orm_items, total = get_word_list(
        db=db,
        page=page_params.page,
        page_size=page_params.page_size,
        media_type=media_type,
        sensitive_word=sensitive_word,
        category=category,
        status=status,
        sensitive_grade=sensitive_grade)

    items = [WordResponse.from_orm(item) for item in orm_items]

    total_page = (total + page_params.page_size - 1) // page_params.page_size
    # 统一格式返回
    return PageResponse(
        data={
            "items": items,
            "total": total,
            "page": page_params.page,
            "page_size": page_params.page_size,
            "total_page": total_page
        }
    )


@router.post("/add", summary="新增敏感词", response_model=BaseResponse[WordResponse])
def add_word(word_in: WordCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    logging.info(f"当前登录用户：{current_user.user_account}")
    if current_user.role_name == "normal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"无权限执行此操作，请勿重复提交！"
            )
        )
    if word_in.media_type == "text":
        db_word = get_word_by_sensitive_word(db, sensitive_word=word_in.sensitive_word, category=word_in.category)
    else:
        db_word = get_word_by_sensitive_image(db, target_image=word_in.target_image, category=word_in.category)

    if db_word:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"新增失败：敏感词【{word_in.sensitive_word}】已存在，请勿重复添加！"
        )
    new_word = create_sensitive_word(db, word_in)
    return BaseResponse(
        code=HttpStatus.OK,
        msg="新增成功",
        data=new_word)


@router.delete("/delete", summary="删除敏感词")
def delete_word(ids: WordIds, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    logging.info(f" 当前登录用户：{current_user.user_account}")
    if current_user.role_name == "normal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,  # 关键：403 表示权限不足
            detail=(
                f"无权限执行此操作，请勿重复提交！"
            )
        )

    if not ids.sensitive_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="敏感词ID列表不能为空"
        )

    db_words = get_word_by_sensitive_ids(db, sensitive_id=ids.sensitive_id)

    existing_ids = [word.sensitive_id for word in db_words]  # 实际存在的敏感词ID
    non_existing_ids = list(set(ids.sensitive_id) - set(existing_ids))  # 不存在的ID

    if db_words:
        for word in db_words:
            db.delete(word)
        db.commit()

    return BaseResponse(
        code=HttpStatus.OK,  # 替换为你的全局状态码（如 200）
        msg=f"批量删除完成！成功删除{len(existing_ids)}条记录，{len(non_existing_ids)}条记录不存在",
        data={
            "deleted_ids": existing_ids,
            "non_existing_ids": non_existing_ids
        }
    )


@router.put("/update", summary="修改敏感词")
def update_word(word_update: WordUpdateRequest, db: Session = Depends(get_db),
                current_user: User = Depends(get_current_user)):
    if current_user.role_name == "normal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,  # 关键：403 表示权限不足
            detail=(
                f"无权限执行此操作，请勿重复提交！"
            )
        )
    logging.info(f"✅ 当前登录用户：{current_user.user_account}")
    db_word = get_word_by_sensitive_id(db, sensitive_id=word_update.sensitive_id)

    if not db_word:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"修改失败：敏感词[{word_update.sensitive_id}]不存在！"
        )

    update_fields = {
        field: value
        for field, value in word_update.model_dump().items()
        if value is not None and field != "sensitive_id"
    }

    # 批量更新字段
    for field, value in update_fields.items():
        setattr(db_word, field, value)

    db.commit()

    db.refresh(db_word)

    # 返回修改成功消息
    return {"code": HttpStatus.OK, "msg": f"敏感词[{word_update.sensitive_id}]信息修改成功！"}

    db.refresh(db_word)

    # 返回修改成功消息
    return {"code": HttpStatus.OK, "msg": f"敏感词[{word_update.sensitive_id}]信息修改成功！"}
