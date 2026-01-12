# 开发人员：SRX
# 开发时间：2026/1/4 17:46
import logging
from typing import Optional

from pydantic import EmailStr
from sqlalchemy.orm import Session
from core.constants import HttpStatus
from core.response import success_response
from core.security import get_current_user
from crud.user import get_user_by_user_account, create_user, get_user_list, add
from db.session import get_db
from models.response import BaseResponse
from models.user import User
from schemas.page import PageParams, PageResponse
from schemas.user import UserGetInfo, UserResponse, UserCreate, UserUpdateRequest, UserAdd
from fastapi import APIRouter, Depends, HTTPException, status, Query

router = APIRouter()


# 用户信息修改、密码重置、用户列表查询、用户禁用/启用等接口
# @router.get("/info", summary="获取用户信息", response_model=UserResponse)
# def get_user_info(userinfo: UserGetInfo, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
#
#     logging.info(f"✅ 当前登录用户：{current_user.user_account}")
#     db_user = get_user_by_user_account(db, user_account=userinfo.user_account)
#     if not db_user:
#         raise HTTPException(
#             status_code=status.HTTP_400_BAD_REQUEST,
#             detail="该用户不存在，请检查是否正确"
#         )
#     return db_user
@router.get("/info", summary="获取用户信息", response_model=BaseResponse[UserResponse])
def get_user_info(
        db: Session = Depends(get_db),  # 依赖参数放前面（无查询模型时，直接放依赖）
        current_user: User = Depends(get_current_user)  # Token 校验依赖，已包含合法的 user_account
):
    logging.info(f"✅ 当前登录用户：{current_user.user_account}")

    # 关键：从 current_user 中获取 user_account，无需前端传入（避免权限漏洞）
    db_user = get_user_by_user_account(db, user_account=current_user.user_account)

    # 理论上 current_user 已校验过用户存在且状态正常，这里可省略判断（保险起见可保留）
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该用户不存在，请检查登录态"
        )

    # 返回用户信息（需确保 UserResponse 与 User 模型字段匹配）
    return BaseResponse(
        code=HttpStatus.OK,
        msg="获取用户信息成功",
        data=db_user
    )


@router.post("/add", summary="新增用户", response_model=BaseResponse[UserResponse])
def add_user(user_in: UserAdd, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    logging.info(f"✅ 当前登录用户：{current_user.user_account}")
    if current_user.role_name == "normal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,  # 关键：403 表示权限不足
            detail=(
                f"无权限执行此操作，请勿重复提交！"
            )
        )
    db_user = get_user_by_user_account(db, user_account=user_in.user_account)
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"新增失败：账号【{user_in.user_account}】已存在，请勿重复添加！"
        )
    new_user = add(db, user_in)
    return BaseResponse(
        code=200,
        msg="新增成功",
        data=new_user  # new_user 是 ORM 模型，因 UserResponse 开启了 from_attributes，会自动转换
    )


@router.put("/update", summary="修改用户")
def update_user(user_update: UserUpdateRequest, db: Session = Depends(get_db),
                current_user: User = Depends(get_current_user)):
    logging.info(f"✅ 当前登录用户：{current_user.user_account}")
    if current_user.role_name == "normal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,  # 关键：403 表示权限不足
            detail=(
                f"无权限执行此操作，请勿重复提交！"
            )
        )
    db_user = get_user_by_user_account(db, user_account=user_update.user_account)

    # 2. ✅ 校验用户是否存在（不存在直接抛404错误）
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"修改失败：用户[{user_update.user_account}]不存在！"
        )
    # 修改邮箱
    # 2. 核心逻辑：传什么字段就改什么，没传的不动
    update_data = user_update.model_dump(exclude_unset=True)  # 只获取前端明确传入的字段

    # 3. 批量赋值（所有传入的字段都允许修改，包括 user_account）
    for key, value in update_data.items():
        setattr(db_user, key, value)

    #  提交修改 → 同步到数据库
    db.commit()
    # 刷新ORM对象，确保拿到数据库最新数据（可选，此处仅返回消息可省略）
    db.refresh(db_user)

    # 返回修改成功消息
    return BaseResponse(
        code=HttpStatus.OK,
        msg="修改成功",
        data=None)


@router.delete("/delete", summary="删除用户")
def delete_user(userinfo: UserGetInfo, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    logging.info(f"✅ 当前登录用户：{current_user.user_account}")
    if current_user.role_name == "normal":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,  # 关键：403 表示权限不足
            detail=(
                f"无权限执行此操作，请勿重复提交！"
            )
        )
    db_user = get_user_by_user_account(db, user_account=userinfo.user_account)
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该用户不存在，请检查是否正确"
        )

    db.delete(db_user)  # 删除查询到的用户ORM对象
    db.commit()  # 提交事务 → 数据库真正执行删除
    return BaseResponse(
        code=HttpStatus.OK,
        msg="删除成功",
        data=None)


@router.get("/list", summary="用户列表-分页查询", response_model=PageResponse)
def get_user_page(
        user_account: Optional[str] = Query(None, description="账号模糊查询"),
        phone: Optional[str] = Query(None, description="手机号模糊查询"),
        mail: Optional[EmailStr] = Query(None, description="邮箱模糊查询"),
        status: Optional[str] = Query(None, description="状态模糊查询（支持数字/字符串）"),
        page_params: PageParams = Depends(),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user)
):
    logging.info(f"✅ 当前登录用户：{current_user.user_account}")

    orm_items, total = get_user_list(
        db=db,
        page=page_params.page,
        page_size=page_params.page_size,
        user_account=user_account,
        phone=phone,
        mail=mail,
        status=status
    )
    items = [UserResponse.from_orm(item) for item in orm_items]
    total_page = (total + page_params.page_size - 1) // page_params.page_size

    # 核心修改：返回 PageResponse 时，将分页数据传入 data 字段
    return PageResponse(
        data={
            "items": items,
            "total": total,
            "page": page_params.page,
            "page_size": page_params.page_size,
            "total_page": total_page
        }
    )
