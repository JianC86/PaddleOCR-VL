from datetime import datetime
from sqlalchemy import String, DateTime, text, DECIMAL
from sqlalchemy.orm import Mapped, mapped_column
from db.base import Base  # 继承你修改后的通用基类

class ImageMaster(Base):
    """图像表模型（PostgreSQL实际数据表）- 严格对齐设计文档"""
    # 数据表名，与设计文档保持一致
    __tablename__ = "image_master"

    # ===================== 核心字段（1:1 匹配设计文档）=====================
    # 桶名称 - 联合主键、非空、长度适配业务场景、注释精准对应
    bucket_name: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,  # ✅ 设计文档明确：主键（联合）
        nullable=False,
        comment="桶名称【联合主键】"
    )

    # 对象逻辑路径 - 联合主键、非空、长度适配路径场景、注释精准对应
    object_key: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,  # ✅ 设计文档明确：主键（联合）
        nullable=False,
        comment="对象逻辑路径【联合主键】"
    )

    # 图像大小 - 非空、DECIMAL(5,2)类型、单位M、注释精准对应
    image_size: Mapped[float] = mapped_column(
        DECIMAL(5, 2),
        nullable=False,
        comment="图像大小（单位：M）"
    )

    # 图像后缀 - 非空、长度20（适配常见后缀如jpg/png/webp）、注释精准对应
    image_ext: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        comment="图像后缀"
    )

    # ===================== 时间字段（适配PostgreSQL TIMESTAMPZ）=====================
    # 创建时间 - 非空、时区感知时间类型、默认当前时间、注释精准对应
    created_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        comment="创建时间"
    )