# 开发人员：SRX
# 开发时间：2026/1/4 17:47
from pydantic import BaseModel, Field, EmailStr
from typing import Optional
from datetime import datetime


# 用户注册请求模型（前端传参校验）
class UserCreate(BaseModel):
    user_account: str = Field(min_length=3, max_length=50, description="用户名")
    password: str = Field(min_length=3, max_length=50, description="密码")
    mail: str = Field(min_length=6, max_length=50, description="邮箱")
    phone: str = Field(min_length=6, max_length=50, description="手机号")


class UserAdd(BaseModel):
    user_account: str = Field(min_length=3, max_length=50, description="用户名")
    mail: str = Field(min_length=6, max_length=50, description="邮箱")
    phone: str = Field(min_length=6, max_length=50, description="手机号")
    role_name: str = Field(min_length=6, max_length=50, description="角色")
    status: str


# 用户响应模型（接口返回数据格式）
class UserResponse(BaseModel):
    user_account: str
    role_name: str
    mail: str
    phone: str
    status: str
    create_time: datetime

    # 兼容ORM模型数据转换
    class Config:
        from_attributes = True


class UserGetInfo(BaseModel):
    user_account: str = Field(min_length=3, max_length=50, description="用户名")


class UserUpdateRequest(BaseModel):
    user_account: str
    mail: Optional[str] = None  # 邮箱，可选
    phone: Optional[str] = None  # 手机号，可选
    role_name: Optional[str] = None
    status: Optional[str] = None
