from __future__ import annotations

import logging

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from common.pagination import CursorPagination
from common.permission_codes import AppFunctionCd
from common.permissions import require_permission
from common.response import ApiResponse
from receiving.serializers.receipt_list import (
    ErrorResponseSerializer,
    ReceiptConfirmResponseSerializer,
    ReceiptConfirmSerializer,
    ReceiptListQuerySerializer,
    ReceiptListResponseSerializer,
    ReceiptRowSerializer,
    ReceiptTotalsSerializer,
)
from receiving.services.receipt_list import ReceiptConflictError, ReceiptListService, ReceiptNotFoundError

logger = logging.getLogger(__name__)

SCREEN_NAME = "入庫一覧画面"


def _handle_receipt_service_error(exc: Exception) -> Response:
    if isinstance(exc, ReceiptNotFoundError):
        return ApiResponse.not_found(exc.message)
    if isinstance(exc, ReceiptConflictError):
        return ApiResponse.conflict(exc.message)
    logger.error("unexpected receipt service error", exc_info=exc)
    return ApiResponse.internal_error()


class ReceiptListView(ListAPIView):
    serializer_class = ReceiptRowSerializer
    pagination_class = CursorPagination
    pagination_ordering = ("received_time", "receipt_no")

    @extend_schema(
        tags=["receiving"],
        operation_id="receiving_receipt_list_search",
        summary=f"{SCREEN_NAME}: 検索",
        description="入庫日の範囲と倉庫で入庫を検索し、条件に合う全行の合計を meta.totals で返す。",
        parameters=[
            ReceiptListQuerySerializer,
            OpenApiParameter("cursor", str, description="次ページまたは前ページのカーソル"),
            OpenApiParameter("page_size", int, description="1ページの行数(最大200)"),
        ],
        responses={
            200: ReceiptListResponseSerializer,
            401: ErrorResponseSerializer,
            403: ErrorResponseSerializer,
            404: ErrorResponseSerializer,
            422: ErrorResponseSerializer,
            500: ErrorResponseSerializer,
        },
    )
    @require_permission(AppFunctionCd.RECEIPT_LIST_VIEW)
    def get(self, request: Request, *args, **kwargs) -> Response:
        query = ReceiptListQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        service = ReceiptListService()
        rows = service.search(**query.validated_data)
        page = self.paginate_queryset(rows)
        totals = ReceiptTotalsSerializer(service.totals(page)).data
        return self.paginator.get_response(self.get_serializer(page, many=True).data, meta={"totals": totals})


class ReceiptConfirmView(APIView):
    @extend_schema(
        tags=["receiving"],
        operation_id="receiving_receipt_list_confirm",
        summary=f"{SCREEN_NAME}: 確認",
        description="未確認の入庫を確認済みにし、確認履歴を1行追加する。",
        request=None,
        responses={
            200: ReceiptConfirmResponseSerializer,
            401: ErrorResponseSerializer,
            403: ErrorResponseSerializer,
            404: ErrorResponseSerializer,
            409: ErrorResponseSerializer,
            500: ErrorResponseSerializer,
        },
    )
    @require_permission(AppFunctionCd.RECEIPT_LIST_CONFIRM)
    def post(self, request: Request, receipt_id: int) -> Response:
        try:
            receipt = ReceiptListService().confirm(receipt_id, request.user.get_username())
        except Exception as exc:
            return _handle_receipt_service_error(exc)
        return ApiResponse.success(ReceiptConfirmSerializer(receipt).data)
