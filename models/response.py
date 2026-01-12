# 开发人员：SRX
# 开发时间：2026/1/7 14:28
from pydantic import BaseModel
from typing import Generic, TypeVar

# 泛型类型（支持任意数据类型 T）
T = TypeVar("T")


class BaseResponse(BaseModel, Generic[T]):
    """全局统一响应格式，与前端 BaseResponse 接口对齐"""
    code: int = 200  # 状态码，默认 200（成功）
    msg: str = "操作成功"  # 提示消息，默认成功
    data: T | None = None  # 业务数据，支持任意类型，默认 None

    # 配置：让 Pydantic 模型支持 ORM 对象（如 SQLAlchemy 模型）直接序列化
    class Config:
        from_attributes = True  # FastAPI 2.0+ 用这个；旧版本用 orm_mode = True
