from pydantic import BaseModel, computed_field
from typing import Optional
from datetime import datetime
import logging  # 新增：加日志方便排查

# 配置日志（调试用，上线可删除）
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class RecordResponse(BaseModel):
    # 1. 定义基础字段（和ORM模型对齐：bucket_name）
    match_id: str
    object_key: str
    bucket_name: Optional[str] = None  # 实际字段名：bucket_name
    match_score: int
    create_time: datetime
    sensitive_text: Optional[str] = None
    sensitive_image: Optional[str] = None

    # 2. 模型初始化后修改 object_key（加日志排查）
    def model_post_init(self, __context) -> None:
        """拼接 URL：http://localhost:9000/{bucket_name}/{object_key}"""
        # 新增日志：打印实际读取到的 bucket_name 值（关键排查）
        logger.info(f"读取到的 bucket_name：{self.bucket_name} | 原始 object_key：{self.object_key}")

        original_object_key = self.object_key
        # 拼接逻辑：用 bucket_name 而非 bucket
        if self.bucket_name:
            self.object_key = f"http://localhost:9000/{self.bucket_name}/{original_object_key}"
            logger.info(f"拼接成功，最终 URL：{self.object_key}")
        else:
            self.object_key = f"http://localhost:9000/default-bucket/{original_object_key}"
            logger.warning(f"bucket_name 为空，使用默认桶！")

    # 3. 原有计算字段（保留）
    @computed_field
    def word_number(self) -> int:
        if not self.sensitive_text:
            return 0
        return len([w.strip() for w in self.sensitive_text.split(',') if w.strip()])

    @computed_field
    def image_number(self) -> int:
        if not self.sensitive_image:
            return 0
        return len([k.strip() for k in self.sensitive_image.split(',') if k.strip()])

    class Config:
        from_attributes = True  # 读取ORM模型字段
        populate_by_name = True  # 新增：关键！确保字段名精准映射
        fields = {
            # 修正：隐藏的是 bucket_name 而非 bucket
            "bucket_name": {"exclude": True},
            "sensitive_text": {"exclude": True},
            "sensitive_image": {"exclude": True}
        }


class RecordIds(BaseModel):
    match_id: str  # 接收多个敏感词ID，类型为整数列表
