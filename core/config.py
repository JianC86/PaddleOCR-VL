# 开发人员：SRX
# 开发时间：2026/1/4 17:46
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Any
from pathlib import Path  # 导入Path类型（如果用str类型则不需要）
from typing import ClassVar  # 可选：如果不想把该属性作为模型字段时用



class Settings(BaseSettings):
    # API配置
    API_V1_STR: str = "/api/v1"
    SERVER_HOST: str = "127.0.0.1"
    SERVER_PORT: int = 8000

    # PostgreSQL数据库配置
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "864479373"
    DB_HOST: str = "127.0.0.1"
    DB_PORT: str = "5432"
    DB_NAME: str = "sensitive_match"
    # ✅ 自定义你的Schema名称（按需修改，比如ocr_schema/paddleocr）
    DB_SCHEMA: str = "public"

    # RustFS配置
    RUSTFS_ENDPOINT: str = "http://localhost:9000"
    RUSTFS_ACCESS_KEY: str = "rustfsadmin"
    RUSTFS_SECRET_KEY: str = "rustfsadmin"
    RUSTFS_REGION: str = "us-east-1"
    RUSTFS_SECURE: bool = "False"

    # 日志配置
    LOG_LEVEL: str = "INFO"
    LOG_FILE: str = "app.log"

    # FAISS 敏感图片索引配置
    FAISS_INDEX_SAVE_DIR: Path = Path("faiss_index")
    FAISS_INDEX_TYPE: str = "flat"  # cosine/flat
    FAISS_TOP_K: int = 5  # 匹配的特征点个数
    FAISS_SIMILARITY_THRESHOLD_COS:   float = 0.7
    FAISS_SIMILARITY_THRESHOLD_FLAT:  float = 0.2  # 匹配相似度阈值


    # RustFS 敏感图片桶配置
    SENSITIVE_IMAGE_BUCKET: str = "sensitiveimage"
    SENSITIVE_IMAGE_PREFIX: str = ""

    @property
    def DATABASE_URL(self) -> str:
        # 格式：postgresql://账号:密码@地址:端口/数据库名?options=-csearch_path%3D指定schema
        return f"postgresql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}?options=-csearch_path%3D{self.DB_SCHEMA}"

    # JWT配置（完全不变）
    SECRET_KEY: str = "dev-secret-key-666-paddleocr-vl-2026"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # 读取.env文件（完全不变）
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


    from dotenv import load_dotenv

    # 加载环境变量
    load_dotenv()

# 全局配置实例（项目全局复用，完全不变）
settings = Settings()
