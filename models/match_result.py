from datetime import datetime
from sqlalchemy import String, DateTime, text, ForeignKey, SmallInteger
from sqlalchemy.orm import Mapped, mapped_column
from db.base import Base

class SensitiveMatchReference(Base):
    """敏感匹配结果表（对应sensitive_match_reference表）"""
    __tablename__ = "sensitive_match_reference"

    # ===================== 核心字段（1:1匹配设计文档）=====================
    # 匹配ID - 主键（时间戳+6位自增）
    match_id: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,
        comment="匹配ID（主键，格式：时间戳+6位自增)"
    )

    # 桶名称 - 外键（关联image_master表）
    bucket_name: Mapped[str] = mapped_column(
        String(50),
        comment="桶名称（外键，关联image_master表）"
    )

    # 对象逻辑路径 - 外键（关联image_master表）
    object_key: Mapped[str] = mapped_column(
        String(255),
        comment="对象逻辑路径（外键，关联image_master表）"
    )

    # 识别的完整内容（在RustFS中的位置）
    extract_content: Mapped[str] = mapped_column(
        String(500),
        comment="识别的完整内容（在RustFS中的位置，格式：object_key）"
    )

    # 识别的图片（在RustFS中的位置）
    extract_image: Mapped[str] = mapped_column(
        String(500),
        comment="识别的图片（在RustFS中的位置，格式：object_key）"
    )

    # 敏感得分
    match_score: Mapped[int] = mapped_column(
        SmallInteger,
        comment="敏感得分"
    )

    # 敏感词列表（逗号分隔）
    sensitive_text: Mapped[str] = mapped_column(
        String(128),
        comment="审核状态"
    )

    # 敏感词列表（逗号分隔）
    sensitive_text: Mapped[str] = mapped_column(
        String(500),
        comment="敏感词列表（用逗号分隔）"
    )

    # 敏感图片列表（逗号分隔）
    sensitive_image: Mapped[str] = mapped_column(
        String(1000),
        comment="敏感图片列表（对象key列表，用逗号分隔）"
    )

    # 创建时间（时区感知）
    create_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        comment="创建时间"
    )