# 开发人员：SRX
# 开发时间：2026/1/6 18:07
from datetime import datetime

from crud import record
from crud.record import get_record_list, get_word_by_match_ids

from typing import Optional

from fastapi import Query
import logging

from sqlalchemy.orm import Session
from core.constants import HttpStatus
from core.security import get_current_user
from crud.word import get_word_list, create_sensitive_word, get_word_by_sensitive_word, get_word_by_sensitive_id, \
    get_word_by_sensitive_ids

from db.session import get_db
from models.response import BaseResponse
from models.user import User
from schemas.page import PageParams

from fastapi import APIRouter, Depends, HTTPException, status
from schemas.page import PageResponse
from schemas.word import WordResponse, WordCreate, WordUpdateRequest, WordIds
from db.session import get_db

from models.user import User
from schemas.page import PageParams

from fastapi import APIRouter, Depends
from schemas.page import PageResponse
from schemas.record import RecordResponse, RecordIds

router = APIRouter()


@router.get("/list", summary="记录-分页查询", response_model=PageResponse)
def get_word_page(
        match_score: Optional[int] = Query(None, description="敏感得分"),
        start_time: Optional[datetime] = Query(None, description="开始时间"),
        # status: Optional[str] = Query(None, description="状态"),
        end_time: Optional[datetime] = Query(None, description="结束时间"),
        page_params: PageParams = Depends(),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user)
):
    logging.info(f"当前登录用户：{current_user.user_account}")

    orm_items, total = get_record_list(
        db=db,
        page=page_params.page,
        page_size=page_params.page_size,
        match_score=match_score,
        start_time=start_time,
        # status=status,
        end_time=end_time)

    items = [RecordResponse.from_orm(item) for item in orm_items]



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


@router.delete("/delete", summary="删除记录")
def delete_word(ids: RecordIds, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    logging.info(f" 当前登录用户：{current_user.user_account}")
    if current_user.role_name == "normal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,  # 关键：403 表示权限不足
            detail=(
                f"无权限执行此操作，请勿重复提交！"
            )
        )
    if not ids.match_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="敏感词ID列表不能为空"
        )

    db_record = get_word_by_match_ids(db, match_id=ids.match_id)

    existing_ids = [record.match_id for record in db_record]  # 实际存在的敏感词ID
    non_existing_ids = list(set(ids.match_id) - set(existing_ids))  # 不存在的ID

    if db_record:
        for word in db_record:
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