import datetime

from PIL.Image import Image
from fastapi import FastAPI, Depends
import uvicorn
# 核心：导入异步上下文管理器，实现生命周期管理
from contextlib import asynccontextmanager
from db.base import Base
# 业务模块导入
from api import auth, user, word, match, websocket, record
from db.session import close_db_connection, get_db
from db.session import engine
import logging
from fastapi.middleware.cors import CORSMiddleware

from services.sensitive_service import process_sensitive_match

Base.metadata.create_all(bind=engine)  # 自动创建所有表，表已存在则跳过
print("✅ 数据库表创建成功！")


# ========== ✨ 核心替换：用lifespan替代on_event ==========
@asynccontextmanager
async def lifespan(app: FastAPI):
    yield  # 程序运行期间，阻塞在此处
    await close_db_connection()
    print("✅ 数据库连接已安全关闭！")


# 创建FastAPI实例，绑定lifespan生命周期
app = FastAPI(
    title="PaddleOCR-VL",
    description="OCR视觉语言项目接口服务",
    version="1.0.0",
    lifespan=lifespan  # 关键：绑定生命周期函数，消除警告
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 开发环境允许所有前端（生产环境需指定具体域名，如 "http://localhost:8080"）
    allow_credentials=True,
    allow_methods=["*"],  # 允许所有 HTTP 方法（包括 OPTIONS）
    allow_headers=["*"],  # 允许所有请求头
)


# 项目级日志配置
def setup_logging():
    logging.basicConfig(
        level=logging.INFO,  # 全局日志级别设为 INFO
        handlers=[
            logging.StreamHandler(),  # 输出到控制台（默认）
        ],
        format="%(asctime)s - %(module)s - %(levelname)s - %(message)s"  # 日志格式：时间-模块-级别-内容
    )


# 初始化 FastAPI 前先配置日志
setup_logging()

# 注册路由
app.include_router(auth.router, prefix="/api/auth", tags=["用户认证"])
app.include_router(user.router, prefix="/api/user", tags=["用户管理"], )
app.include_router(word.router, prefix="/api/word", tags=["敏感词管理"])
app.include_router(match.router, prefix="/api/match", tags=["敏感词匹配"])
app.include_router(record.router, prefix="/api/record", tags=["操作记录"])
app.include_router(websocket.router, prefix="/api/ws", tags=["WebSocket 推送"])


# 根路径测试接口
@app.get("/")
async def root():
    return {"msg": "PaddleOCR-VL服务启动成功！", "docs_url": "/docs"}


# 启动服务
if __name__ == "__main__":
    uvicorn.run(
        app="main:app",
        host="127.0.0.1",
        port=8000,
        reload=True  # 开发环境保留热重载，生产环境改为False
    )

