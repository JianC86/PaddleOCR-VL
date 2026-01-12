# 用户注册请求模型（前端传参校验）
class MatchResult(BaseModel):
    user_account: str = Field(min_length=3, max_length=50, description="用户名")
    password: str = Field(min_length=3, max_length=50, description="密码")
    mail: str = Field(min_length=6, max_length=50, description="邮箱")
    phone: str = Field(min_length=6, max_length=50, description="手机号")


class UserAdd(BaseModel):
    user_account: str = Field(min_length=3, max_length=50, description="用户名")
    mail: str = Field(min_length=6, max_length=50, description="邮箱")
    phone: str = Field(min_length=6, max_length=50, description="手机号")
    role_name: str = Field(min_length=6, max_length=50, description="角色")