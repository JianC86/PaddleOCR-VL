# 开发人员：SRX
# 开发时间：2026/1/4 17:46
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Union


from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from fastapi import Request
from db.session import get_db
from core.config import settings

# 密码加密上下文（BCrypt算法，生产级安全）
from crud.user import get_user_by_user_account

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def create_access_token(subject: Union[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """生成JWT访问令牌"""
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    # 载荷数据（可扩展：添加用户角色、权限等）
    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


# def get_current_user(
#         db: Session = Depends(get_db),
#         token: str = Depends(oauth2_scheme)
# ):
#     """
#     Token校验依赖：仅验证登录状态（不返回用户信息）
#     校验逻辑：Token合法 → 用户存在 → 用户状态为 running（正常）
#     状态说明：running=正常可用，stopping=禁用/冻结
#     校验失败 → 抛401（未认证）/403（已认证但禁用）异常
#     """
#     # 1. 未认证异常（Token无效/过期/无用户名）
#     credentials_exception = HTTPException(
#         status_code=status.HTTP_401_UNAUTHORIZED,
#         detail="认证失败：Token无效或已过期",
#         headers={"WWW-Authenticate": "Bearer"},
#     )
#
#     # 2. 已认证但账号禁用异常
#     disabled_exception = HTTPException(
#         status_code=status.HTTP_403_FORBIDDEN,
#         detail="账号已被禁用（状态：stopping），请联系管理员",
#     )
#
#     try:
#         # 解析Token（验证签名、算法、过期时间）
#         payload = jwt.decode(
#             token,
#             settings.SECRET_KEY,
#             algorithms=[settings.ALGORITHM],
#             options={"verify_exp": True}  # 强制验证过期时间
#         )
#         # 提取用户名（sub为JWT标准字段，允许为None，注解为Optional[str]）
#         user_account: Optional[str] = payload.get("sub")
#         if user_account is None:
#             raise credentials_exception
#     except JWTError:
#         # Token解析失败（篡改/过期/算法不匹配）
#         raise credentials_exception
#
#     # 3. 查询数据库中的用户（确认用户存在）
#     user = get_user_by_user_account(db, user_account=user_account)
#     if user is None:
#         raise credentials_exception
#
#     # 4. 校验用户状态（仅 running 状态允许访问）
#     # 注意：varchar 字段大小写敏感，根据数据库实际存储调整（如全小写/全大写）
#     if user.status != "running":
#         raise disabled_exception
#
#     # ✅ 所有校验通过，不返回任何值（仅拦截异常）
#     return user

def get_current_user(
        request: Request,  # 新增：用 Request 手动提取 Token
        db: Session = Depends(get_db)
):
    """
    Token校验依赖：仅验证登录状态（不返回用户信息）
    校验逻辑：Token合法 → 用户存在 → 用户状态为 running（正常）
    状态说明：running=正常可用，stopping=禁用/冻结
    校验失败 → 抛401（未认证）/403（已认证但禁用）异常
    """
    # 1. 未认证异常（Token无效/过期/无用户名）
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="认证失败：Token无效或已过期",
        headers={"WWW-Authenticate": "Token"},  # 改为 Token 提示（非必须，仅友好提示）
    )

    # 2. 已认证但账号禁用异常
    disabled_exception = HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="账号已被禁用（状态：stopping），请联系管理员",
    )

    # ❶ 核心修改：手动提取 Authorization 头的纯 Token（不校验 Bearer 前缀）
    token = request.headers.get("Authorization")
    if not token:  # 无 Token → 抛401
        raise credentials_exception

    try:
        # ❷ 原解析逻辑完全不变（直接用纯 Token 解码）
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"verify_exp": True}  # 强制验证过期时间
        )
        # 提取用户名（sub为JWT标准字段，允许为None，注解为Optional[str]）
        user_account: Optional[str] = payload.get("sub")
        if user_account is None:
            raise credentials_exception
    except JWTError:
        # Token解析失败（篡改/过期/算法不匹配）
        raise credentials_exception

    # 3. 查询数据库中的用户（确认用户存在）→ 原逻辑不变
    user = get_user_by_user_account(db, user_account=user_account)
    if user is None:
        raise credentials_exception

    # 4. 校验用户状态（仅 running 状态允许访问）→ 原逻辑不变
    if user.status != "running":
        raise disabled_exception

    # ✅ 所有校验通过，返回用户对象（供接口使用）
    return user