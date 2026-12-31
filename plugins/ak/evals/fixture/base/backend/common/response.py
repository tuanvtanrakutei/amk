from __future__ import annotations

import logging
from typing import Any

from django.http import Http404
from rest_framework import exceptions
from rest_framework.response import Response

logger = logging.getLogger(__name__)


class ApiResponse:
    @staticmethod
    def success(data: Any, pagination: dict | None = None, meta: dict | None = None) -> Response:
        body: dict[str, Any] = {"data": data}
        if pagination is not None:
            body["pagination"] = pagination
        if meta is not None:
            body["meta"] = meta
        return Response(body, status=200)

    @staticmethod
    def _error(status: int, code: str, message: str, details: Any = None) -> Response:
        return Response({"error": {"code": code, "message": message, "details": details or {}}}, status=status)

    @classmethod
    def unauthorized(cls, message: str = "ログインしてください。") -> Response:
        return cls._error(401, "unauthorized", message)

    @classmethod
    def forbidden(cls, message: str = "この操作を行う権限がありません。") -> Response:
        return cls._error(403, "forbidden", message)

    @classmethod
    def not_found(cls, message: str = "対象のデータがありません。") -> Response:
        return cls._error(404, "not_found", message)

    @classmethod
    def method_not_allowed(cls, message: str = "この操作はできません。") -> Response:
        return cls._error(405, "method_not_allowed", message)

    @classmethod
    def conflict(cls, message: str = "データが競合しています。") -> Response:
        return cls._error(409, "conflict", message)

    @classmethod
    def validation_error(cls, details: Any, message: str = "入力内容に誤りがあります。") -> Response:
        return cls._error(422, "validation_error", message, details)

    @classmethod
    def internal_error(cls, message: str = "システムエラーが発生しました。") -> Response:
        return cls._error(500, "internal_error", message)


def exception_handler(exc: Exception, context: dict) -> Response:
    """Map every framework exception to the project's error payload."""
    if isinstance(exc, (exceptions.NotAuthenticated, exceptions.AuthenticationFailed)):
        return ApiResponse.unauthorized()
    if isinstance(exc, exceptions.PermissionDenied):
        return ApiResponse.forbidden(str(exc.detail))
    if isinstance(exc, (exceptions.NotFound, Http404)):
        return ApiResponse.not_found()
    if isinstance(exc, exceptions.MethodNotAllowed):
        return ApiResponse.method_not_allowed()
    if isinstance(exc, exceptions.ValidationError):
        return ApiResponse.validation_error(exc.detail)
    logger.error("unhandled error in %s", context.get("view").__class__.__name__, exc_info=exc)
    return ApiResponse.internal_error()
