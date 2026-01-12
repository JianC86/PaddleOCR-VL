# core/websocket_manager.py
from fastapi import WebSocket
from typing import Dict, Optional
import json
import logging

# 增加日志，方便排查推送问题
logger = logging.getLogger(__name__)


class WebSocketManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}  # 连接池

    # 建立连接（在WebSocket路由中调用）
    async def connect(self, client_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[client_id] = websocket
        logger.info(f"✅ WebSocket客户端 {client_id} 连接成功，当前在线数：{len(self.active_connections)}")

    # 断开连接
    def disconnect(self, client_id: str):
        if client_id in self.active_connections:
            del self.active_connections[client_id]
            logger.info(f"❌ WebSocket客户端 {client_id} 断开连接，当前在线数：{len(self.active_connections)}")

    # 核心：业务处理完后调用这个方法推送数据（无需路由）
    async def push_result(self, data: dict):
        """识别结果处理完后，推送给所有在线前端"""
        # 新增：无在线客户端时打印日志
        if not self.active_connections:
            logger.warning("⚠️ 无在线WebSocket客户端，跳过推送")
            return

        send_data = json.dumps(data, ensure_ascii=False)
        # 遍历所有连接，推送数据（增加异常捕获和日志）
        failed_clients = []
        for client_id, conn in self.active_connections.items():
            try:
                await conn.send_text(send_data)
                logger.info(f"📤 推送给客户端 {client_id} 成功：{send_data[:100]}...")
            except Exception as e:
                logger.error(f"⚠️ 推送给客户端 {client_id} 失败：{str(e)}")
                failed_clients.append(client_id)

        # 清理推送失败的异常连接
        for client_id in failed_clients:
            self.disconnect(client_id)


# 全局实例（业务代码中直接导入这个实例调用push_result）
ws_manager = WebSocketManager()