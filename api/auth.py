# 开发人员：SRX
# 开发时间：2026/1/4 17:46
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status

from sqlalchemy.orm import Session

from core.config import settings
from core.response import success_response
from core.security import create_access_token
from crud.user import authenticate_user, create_user, get_user_by_user_account
from db.session import get_db
from models.response import BaseResponse
from schemas.token import TokenRequest, TokenResponse
from schemas.user import UserCreate, UserResponse

router = APIRouter()


# ✅ 同步改造核心：删async + AsyncSession→Session
@router.post("/register", summary="用户注册", response_model=UserResponse)
def user_register(user_in: UserCreate, db: Session = Depends(get_db)):
    """用户注册接口：校验账号唯一性，加密密码后入库"""
    db_user = get_user_by_user_account(db, user_account=user_in.user_account)
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="该账号已存在，请更换账号注册"
        )
    return create_user(db=db, user_in=user_in)


# ✅ 同步改造核心：删async + AsyncSession→Session + 删所有await
@router.post("/login", summary="账号密码登录", response_model=BaseResponse[TokenResponse])
def user_login(form_data: TokenRequest, db: Session = Depends(get_db)):
    """登录接口：校验账号密码，返回JWT令牌"""
    user = authenticate_user(db, form_data.user_account, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="账号或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # 生成Token过期时间
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    # 生成JWT Token
    token = create_access_token(
        subject=user.user_account, expires_delta=access_token_expires
    )
    return success_response(data={"token": token}, msg="登录成功")
