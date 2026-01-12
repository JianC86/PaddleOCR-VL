# 开发人员：SRX
# 开发时间：2026/1/6 19:43
from datetime import datetime

from pydantic import BaseModel, Field, EmailStr
from typing import Optional
from typing import List


class WordResponse(BaseModel):
    # image: str
    sensitive_id: str
    media_type: str
    sensitive_word: str
    target_image: str | None = ""
    category: int
    sensitive_grade: int
    status: str
    create_time: datetime

    # remark: str

    # 兼容ORM模型数据转换
    class Config:
        from_attributes = True


class WordCreate(BaseModel):
    """敏感项创建模型"""
    # 敏感项ID：主键，后端生成，设为可选
    sensitive_id: Optional[str] = Field(None, description="敏感项id（主键，后端自动生成）")
    # 媒体类型：text-文本；image-图案
    media_type: str = Field(..., description="属性（text-文本；image-图案）")
    # 敏感词：仅text类型填写
    sensitive_word: Optional[str] = Field(None, description="敏感词（仅media_type=text时填写）")
    # 敏感图案：仅image类型填写
    target_image: Optional[str] = Field(None, description="敏感图案（仅media_type=image时填写）")
    # 敏感分类：1-宗教政治；2-违法犯罪；3-色情低俗；4-暴力恐怖；5-负面煽动
    category: int = Field(..., description="敏感分类（1-5）")
    # 敏感等级
    sensitive_grade: int = Field(..., description="敏感等级")
    # 状态：默认启用
    status: str = Field("running", description="是否可用（running-启用；stopping-停用）")
    # 备注：可选
    # remark:  Optional[str] = None  #


class WordIds(BaseModel):
    sensitive_id: str  # 接收多个敏感词ID，类型为整数列表


class WordUpdateRequest(BaseModel):
    sensitive_id: str  # 必传字段，无默认值
    sensitive_word: Optional[str] = None  # 可选字段，默认 None
    target_image: Optional[str] = None  # 可选字段，默认 None
    category: Optional[int] = None  # 允许为 int 或 None，默认 None
    sensitive_grade: Optional[int] = None  # 同上
    status: Optional[str] = None  # 允许为 str 或 None，默认 None
    # remark: Optional[str] = None  # 可选字段，默认 None