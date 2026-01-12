# 开发人员：SRX
# 开发时间：2026/1/4 17:47
# ✅ 核心修改1：删除异步导入、新增同步SQLAlchemy导入
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from core.config import settings
from db.base import Base

# ✅ 核心修改2：异步引擎 → 同步引擎（删除create_async_engine，改用create_engine）
engine = create_engine(
    settings.DATABASE_URL,
    echo=False,  # 开发环境可设为True，打印SQL语句；生产环境False
    pool_pre_ping=True,  # 连接前校验，避免失效连接（保留，同步模式同样生效）
    pool_size=10,  # 连接池大小（保留）
    max_overflow=20,  # 最大溢出连接数（保留）
)

# ✅ 核心修改3：异步会话工厂 → 同步会话工厂（删除async_sessionmaker）
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,  # 提交后不失效对象（保留，同步模式同样生效）
)


# ✅ 核心修改4：异步依赖 → 同步依赖（删除async/await，返回Session）
def get_db() -> Session:
    """依赖注入：获取数据库会话（每次请求独立会话）"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()  # ✅ 同步关闭，删除await


def close_db_connection() -> None:
    """关闭数据库连接池"""
    engine.dispose()  # ✅ 同步销毁引擎，删除await
    print("✅ PostgreSQL数据库连接池已关闭！")
