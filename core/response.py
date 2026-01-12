# 开发人员：SRX
# 开发时间：2026/1/7 14:29
from typing import Any

from models.response import BaseResponse


def success_response(data: Any = None, msg: str = "操作成功") -> BaseResponse:
    """成功响应：返回 code=200 + 自定义消息 + 数据"""
    return BaseResponse(code=200, msg=msg, data=data)


def fail_response(code: int = 400, msg: str = "操作失败", data: Any = None) -> BaseResponse:
    """失败响应：返回自定义状态码 + 错误消息 + 可选错误数据"""
    return BaseResponse(code=code, msg=msg, data=data)
