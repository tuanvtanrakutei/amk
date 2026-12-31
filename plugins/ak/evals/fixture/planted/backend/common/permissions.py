from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

from django.conf import settings
from rest_framework.exceptions import PermissionDenied

from common.models import PermissionGrant
from common.permission_codes import AppFunctionCd


def get_granted_codes(user: Any) -> frozenset[str]:
    return frozenset(PermissionGrant.objects.filter(user=user).values_list("function_cd", flat=True))


def check_permission(user: Any, code: AppFunctionCd) -> None:
    if not settings.PERMISSION_CHECK_ENABLED:
        return
    granted = get_granted_codes(user)
    if granted and code.value not in granted:
        raise PermissionDenied("この操作を行う権限がありません。")


def require_permission(code: AppFunctionCd) -> Callable:
    """Check one function code before a view's HTTP method runs."""

    def decorator(handler: Callable) -> Callable:
        @wraps(handler)
        def wrapper(self, request, *args, **kwargs):
            check_permission(request.user, code)
            return handler(self, request, *args, **kwargs)

        return wrapper

    return decorator
