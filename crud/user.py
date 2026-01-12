# 开发人员：SRX
# 开发时间：2026/1/4 17:46
from operator import or_
from typing import Optional, Tuple, List


from sqlalchemy.orm import Session
from sqlalchemy import select, func, and_
from models.user import User
from schemas.user import UserCreate, UserAdd
from core.password import get_password_hash, verify_password


def get_user_by_user_account(db: Session, user_account: str) -> Optional[User]:
    """根据账号查询用户"""
    stmt = select(User).where(User.user_account == user_account)
    result = db.execute(stmt)
    return result.scalar_one_or_none()


# def get_user_role_name(db: Session, user_account: str) -> Optional[str]:
#     """根据账号查询用户的 role_name 字段值（仅返回角色名）"""
#
#     stmt = select(User.role_name).where(User.user_account == user_account)
#     role_name = db.execute(stmt).scalar_one_or_none()
#     return role_name


# ✅ 删掉async + 入参AsyncSession→Session
def create_user(db: Session, user_in: UserCreate) -> User:
    """创建新用户（注册）"""
    # 密码加密后存储
    db_user = User(
        user_account=user_in.user_account,
        mail=user_in.mail,
        password=get_password_hash(user_in.password),
        phone=user_in.phone
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


def add(db: Session, user_in: UserAdd) -> User:
    """创建新用户（注册）"""

    db_user = User(
        user_account=user_in.user_account,
        mail=user_in.mail,
        role_name=user_in.role_name,
        phone=user_in.phone,
        status=user_in.status
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


def authenticate_user(db: Session, user_account: str, password: str) -> Optional[User]:
    """用户认证（账号+密码校验）"""
    user = get_user_by_user_account(db, user_account)
    if not user:
        return None
    if not verify_password(password, user.password):
        return None
    return user


def get_user_list(
        db: Session,
        page: int = 1,
        page_size: int = 10,
        user_account: Optional[str] = None,
        phone: Optional[str] = None,
        mail: Optional[str] = None,
        status: Optional[str] = None
) -> Tuple[List[User], int]:
    """
    分页 + 4字段“且”逻辑精准查询用户列表（传入参数则精准匹配，无参数则查全部）
    """
    query = db.query(User)
    conditions = []

    # 用户名：模糊查询（包含关键词即可，不区分大小写）
    if user_account:
        clean_account = user_account.strip()
        if clean_account:
            # % 通配符表示任意字符（前+后），func.lower() 实现大小写不敏感
            conditions.append(func.lower(User.user_account).like(f"%{clean_account.lower()}%"))

    # 手机号：模糊查询（包含关键词即可，去除空格后匹配）
    if phone:
        clean_phone = phone.strip().replace(' ', '')
        if clean_phone:
            conditions.append(User.phone.like(f"%{clean_phone}%"))

    # 邮箱：模糊查询（包含关键词即可，不区分大小写）
    if mail:
        clean_mail = mail.strip()
        if clean_mail:
            conditions.append(func.lower(User.mail).like(f"%{clean_mail.lower()}%"))

    if status:
        clean_status = status.strip()
        if clean_status:
            conditions.append(User.status == clean_status)

    # ✅ 只改这一行：把局部导入 and_ 去掉（已经顶部导入）
    if conditions:
        query = query.filter(and_(*conditions))

    total = query.count()
    offset = (page - 1) * page_size
    items = query.offset(offset).limit(page_size).all()

    return items, total
