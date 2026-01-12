# 开发人员：SRX
# 开发时间：2026/1/6 9:39
from datetime import datetime
from sqlalchemy import String, DateTime, text
from sqlalchemy.orm import Mapped, mapped_column
from db.base import Base  # 继承你修改后的通用基类


class Role(Base):
    """角色表模型（PostgreSQL）- 严格对齐设计文档"""
    # 数据表名，与设计文档匹配，同时满足User表外键关联要求
    __tablename__ = "user_role_dict"

    # ===================== 核心字段（1:1 匹配设计文档）=====================
    # 角色名称 - 主键、枚举值(normal/admin)、非空、长度20
    role_name: Mapped[str] = mapped_column(
        String(20),
        primary_key=True,  # ✅ 设计文档明确为主键
        nullable=False,
        comment="角色名称(normal-普通用户,admin-管理员)【主键】"
    )

    # 角色描述 - 可选、长度255（适配任意描述内容）
    description: Mapped[str] = mapped_column(
        String(255),
        nullable=True,
        comment="角色描述"
    )

    # ===================== 时间字段（适配PostgreSQL TIMESTAMPZ）=====================
    # 创建时间 - 带时区、非空、数据库默认当前时间
    create_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),  # ✅ 对应设计文档 TIMESTAMPZ 类型
        nullable=False,
        server_default=text("NOW()"),
        comment="创建时间"
    )

    # 更新时间 - 带时区、非空、更新时自动刷新
    update_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),  # ✅ 对应设计文档 TIMESTAMPZ 类型
        nullable=False,
        server_default=text("NOW()"),
        onupdate=datetime.now,
        comment="更新时间"
    )