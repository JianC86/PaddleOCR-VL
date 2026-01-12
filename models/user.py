# 开发人员：SRX
# 开发时间：2026/1/4 17:47
# class User(Base):
#     """用户表模型（PostgreSQL实际数据表）"""
#
#     __tablename__ = "users"
#     print(f"✅ 当前加载的User模型，指定表名是：{__tablename__}")
#     # 核心字段
#     user_account: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False, comment="登录账号（唯一）")
#     nickname: Mapped[str] = mapped_column(String(50), nullable=False, comment="用户昵称")
#     hashed_password: Mapped[str] = mapped_column(String(255), nullable=False, comment="加密密码")
#     email: Mapped[str] = mapped_column(String(100), nullable=True, comment="邮箱（可选）")
#
# # 扩展字段（支持后续用户管理扩展） is_active: Mapped[bool] = mapped_column(Boolean, default=True, comment="是否启用（True=正常，False=禁用）")
# is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, comment="是否超级管理员") create_time: Mapped[datetime]
# = mapped_column(DateTime, default=datetime.now, comment="创建时间") update_time: Mapped[datetime] = mapped_column(
# DateTime, default=datetime.now, onupdate=datetime.now, comment="更新时间")


from datetime import datetime
from pydantic import EmailStr
from sqlalchemy import String, DateTime, text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from db.base import Base


class User(Base):
    """用户表模型（PostgreSQL实际数据表）- 严格对齐设计文档"""
    # 数据表名，与设计文档保持一致
    __tablename__ = "user_master"

    # ===================== 核心字段（1:1 匹配设计文档）=====================
    # 用户名 - 主键、非空、长度50、注释精准对应
    user_account: Mapped[str] = mapped_column(
        String(50),
        primary_key=True,  # ✅ 新增：设计文档明确为主键
        nullable=False,
        comment="用户名"
    )

    # 角色名称 - 外键 ✅ 已完整补全（核心修正）
    role_name: Mapped[str] = mapped_column(
        String(20),
        ForeignKey("user_role_dict.role_name", ondelete="RESTRICT"),  # ✅ 外键核心配置 ✔️
        nullable=False,
        default="normal",
        comment="角色名称(normal-普通用户,admin-管理员)【外键，关联角色表user_role_dict】"
    )

    # 密码 - 非空、长度255、字段名与设计文档一致
    password: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="密码"
    )

    # 邮箱 - 可选、长度100、匹配设计文档字段名+注释
    mail: Mapped[str] = mapped_column(
        String(100),
        nullable=True,
        comment="邮箱"
    )

    # 手机号 - 可选、长度20（适配手机号格式）、注释精准对应
    phone: Mapped[str] = mapped_column(
        String(20),
        nullable=True,
        comment="手机号"
    )

    # 状态 - 非空、长度20、枚举约束（running/stopping）、注释精准对应
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="running",  # ✅ 新增：默认正常状态，符合业务逻辑
        comment="状态(running-正常,stopping-停用)"
    )

    # ===================== 时间字段（适配PostgreSQL TIMESTAMPZ）=====================
    # 最后登录时间 - 可选、时区感知时间类型
    last_login: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="最后登录时间"
    )
    create_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("NOW()"), comment="创建时间"
    )
    update_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),
        onupdate=lambda: datetime.now(),  # ✅ 优化：适配时区的自动更新写法
        comment="更新时间"
    )


class UserRoleDict(Base):
    """角色字典表模型（PostgreSQL实际数据表）- 严格对齐设计文档"""
    # 数据表名，与数据库表完全一致（必须和外键关联的表名匹配）
    __tablename__ = "user_role_dict"

    # ===================== 核心字段（1:1 匹配设计文档）=====================
    # 角色名称 - 主键、非空、长度50、注释精准对应（外键关联目标）
    role_name: Mapped[str] = mapped_column(
        String(50),  # 与 user_master.role_name 长度保持一致（你的 user_master 是 20，可按实际调整为 20）
        primary_key=True,  # 设计文档明确为主键（替代传统 id 主键）
        nullable=False,
        comment="角色名称(normal-普通用户,admin-管理员)【主键，供用户表外键关联】"
    )

    # 角色描述 - 可选、长度200、注释精准对应
    description: Mapped[str | None] = mapped_column(  # 支持 None（nullable=True）
        String(200),
        nullable=True,
        comment="角色描述"
    )

    # ===================== 时间字段（适配PostgreSQL TIMESTAMPZ，与 user_master 格式一致）=====================
    # 创建时间 - 非空、时区感知、默认当前时间（复用 user_master 的 server_default=text("NOW()") 写法）
    create_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),  # 适配 PostgreSQL TIMESTAMPZ 类型
        nullable=False,
        server_default=text("NOW()"),  # 数据库层面默认当前时间（比 Python 层面更可靠）
        comment="创建时间（默认当前时间）"
    )

    # 更新时间 - 非空、时区感知、默认当前时间、更新时自动刷新（完全对齐 user_master 写法）
    update_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("NOW()"),  # 首次创建默认当前时间
        onupdate=lambda: datetime.now(datetime.timezone.utc),  # 优化：带时区的当前时间（避免偏移）
        comment="更新时间（默认当前时间，更新时自动刷新）"
    )
