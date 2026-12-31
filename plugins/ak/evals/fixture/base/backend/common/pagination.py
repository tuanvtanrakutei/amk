from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import QuerySet
from rest_framework.exceptions import NotFound
from rest_framework.pagination import CursorPagination as DrfCursorPagination
from rest_framework.response import Response

from common.response import ApiResponse


class CursorPagination(DrfCursorPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200

    def get_ordering(self, request, queryset, view) -> tuple[str, ...]:
        return tuple(view.pagination_ordering)

    def paginate_queryset(self, queryset: QuerySet, request: Any, view: Any = None) -> list | None:
        try:
            return super().paginate_queryset(queryset, request, view)
        except DjangoValidationError as exc:
            raise NotFound(self.invalid_cursor_message) from exc

    def get_response(self, data: Any, meta: dict | None = None) -> Response:
        links = {"next": self.get_next_link(), "previous": self.get_previous_link()}
        return ApiResponse.success(data, pagination=links, meta=meta)
