# 开发人员：SRX
# 开发时间：2026/1/6 13:42
# core/password.py 完整代码（新增文件）
from passlib.context import CryptContext

# 初始化密码加密上下文（指定加密算法，通用配置）
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# 密码加密：明文密码 → 哈希密文
def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


# 密码校验：明文密码 vs 数据库哈希密文 → 布尔值
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)
