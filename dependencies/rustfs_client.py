from core.config import settings
from core.logger import logger
from utils.rustFsUtil import RustFSClient

# 单例模式创建RustFS客户端
class RustFSClientSingleton:
    _instance = None

    @classmethod
    def get_instance(cls) -> RustFSClient:
        if cls._instance is None:
            cls._instance = RustFSClient(
                endpoint=settings.RUSTFS_ENDPOINT,
                access_key=settings.RUSTFS_ACCESS_KEY,
                secret_key=settings.RUSTFS_SECRET_KEY,
                region=settings.RUSTFS_REGION,
                secure=settings.RUSTFS_SECURE
            )
            # 检查连接
            if not cls._instance.check_connection():
                logger.error("❌ 无法连接到RustFS服务器")
                raise ConnectionError("RustFS服务器连接失败")
        return cls._instance

# 全局客户端实例
rustfs_client = RustFSClientSingleton.get_instance()