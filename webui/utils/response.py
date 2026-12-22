"""
统一响应格式
"""
from ..compat import jsonify
from typing import Any, Optional


def add_no_store_headers(response):
    """Apply defensive no-store headers to dynamic WebUI/API responses."""
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("Pragma", "no-cache")
    response.headers.setdefault("Expires", "0")
    return response


def success_response(data: Any = None, message: str = "成功"):
    """
    成功响应

    Args:
        data: 响应数据
        message: 响应消息

    Returns:
        JSON 响应和状态码
    """
    response = {
        'success': True,
        'message': message
    }
    if data is not None:
        response['data'] = data

    return jsonify(response), 200


def error_response(message: str = "失败", status_code: int = 400, data: Any = None):
    """
    错误响应

    Args:
        message: 错误消息
        status_code: HTTP 状态码
        data: 额外数据

    Returns:
        JSON 响应和状态码
    """
    response = {
        'success': False,
        'message': message
    }
    if data is not None:
        response['data'] = data

    return jsonify(response), status_code
