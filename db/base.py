# 开发人员：SRX
# 开发时间：2026/1/4 17:47
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, declared_attr


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 模型基类（适配各表自定义主键）"""
    __abstract__ = True  # 保留：抽象类，不生成数据表，仅做父类被继承

    # ✅ 保留：自动表名生成规则（类名转小写，如User→user，无需手动写__tablename__）
    @declared_attr.directive
    def __tablename__(cls) -> str:
        return cls.__name__.lower()
