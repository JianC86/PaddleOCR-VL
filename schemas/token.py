# 开发人员：SRX
# 开发时间：2026/1/4 17:47
from pydantic import BaseModel, Field
from typing import Optional


# 登录请求模型（账号+密码）
class TokenRequest(BaseModel):
    user_account: str = Field(min_length=3, description="登录账号")
    password: str = Field(min_length=6, description="登录密码")


# Token响应模型
class TokenResponse(BaseModel):
    token: str
    # access_token: str
    # token_type: str = "bearer"
    # expires_minutes: int
