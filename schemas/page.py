# 开发人员：SRX
# 开发时间：2026/1/6 14:16
from pydantic import BaseModel, Field
from fastapi import Query
from typing import Generic, TypeVar, List

# 分页参数模型（自动校验+默认值）
from models.response import BaseResponse
from schemas.user import UserResponse
from schemas.word import WordResponse

# 定义类型变量（T 代表任意数据模型，如 UserResponse、WordResponse）
T = TypeVar("T")


class PageParams(BaseModel):
    page: int = Field(Query(1, ge=1, description="当前页码，最小为1"))  # 页码≥1
    page_size: int = Field(Query(10, ge=1, le=100, description="每页条数，1-100"))  # 条数限制1-100


# 分页返回模型（统一格式）
# class PageResponse(BaseModel, Generic[T]):
#     items: list[T]  # 当前页数据列表
#     total: int  # 数据总条数
#     page: int  # 当前页码
#     page_size: int  # 每页条数
#     total_page: int  # 总页数
#
#     class Config:
#         from_attributes = True
T = TypeVar("T")


class PageResponse(BaseResponse[dict[str, List[T] | int]]):
    """分页响应模型（继承全局统一格式）"""
    # 无需重复定义 items/total 等字段，而是通过 data 字段承载
    pass
