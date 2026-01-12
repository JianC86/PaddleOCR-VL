# 开发人员：SRX
# 开发时间：2026/1/6 18:12
from datetime import datetime, timezone
from sqlalchemy import Column, VARCHAR, SMALLINT, DateTime, text
from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column


class Word(Base):
    """敏感项表 ORM 模型（严格对齐 PostgreSQL 数据表设计）"""
    __tablename__ = "system_sensitive_master"  # 数据表名，可根据实际业务调整

    # 字段映射（完全对应设计文档：字段名、类型、说明、约束）
    sensitive_id = Column(
        VARCHAR(50),
        primary_key=True,
        nullable=False,
        comment="敏感项id（主键：敏感词/图hash+6位自增）"
    )
    media_type = Column(
        VARCHAR(20),
        nullable=False,
        comment="属性（text-文本；image-图案）"
    )
    sensitive_word = Column(
        VARCHAR(100),
        comment="敏感词（仅 media_type=text 时非空）"
    )
    target_image = Column(
        VARCHAR(200),
        comment="敏感图案（bucket_name + object_key，仅 media_type=image 时非空）"
    )
    category = Column(
        SMALLINT,
        nullable=False,
        comment="敏感分类（1-宗教政治；2-违法犯罪；3-色情低俗；4-暴力恐怖；5-负面煽动）"
    )
    sensitive_grade = Column(
        SMALLINT,
        nullable=False,
        comment="敏感等级"
    )
    status = Column(
        VARCHAR(20),
        nullable=False,
        default="running",
        comment="是否可用（running-启用；stopping-停用）"
    )
    remark = Column(
        VARCHAR(500),
        nullable=True,
        comment="备注"
    )
    create_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),  # Python 层面默认值（新增时自动填充）
        comment="创建时间"
    )
    update_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),  # 新增时默认填充当前时间
        onupdate=lambda: datetime.now(timezone.utc),  # 修改时自动更新
        comment="更新时间"
    )
