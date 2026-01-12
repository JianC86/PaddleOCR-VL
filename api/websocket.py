# 开发人员：SRX
# 开发时间：2026/1/8 13:50
# api/websocket.py
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from core.websocket_manager import ws_manager
import uuid

router = APIRouter(tags=["WebSocket"])


# 仅定义连接入口，无其他逻辑
@router.websocket("/audit")  # 前端连接地址：ws://localhost:8000/ws/audit
async def websocket_endpoint(websocket: WebSocket):
    client_id = str(uuid.uuid4())
    try:
        await ws_manager.connect(client_id, websocket)  # 建立连接
        while True:
            await websocket.receive_text()  # 保持连接（无需处理消息）
    except WebSocketDisconnect:
        ws_manager.disconnect(client_id)
