from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, QuerySet, Sum
from django.db.models.functions import Floor
from django.utils import timezone

from receiving.models import Receipt, ReceiptConfirmLog

LIST_FIELDS = (
    "id",
    "receipt_no",
    "received_time",
    "warehouse_cd",
    "supplier_cd",
    "quantity",
    "unit_price",
    "amount",
    "confirmed_flg",
)
MSG_ALREADY_CONFIRMED = "既に確認済みです。"
MSG_NOT_FOUND = "対象の入庫データがありません。"


class ReceiptNotFoundError(Exception):
    def __init__(self, message: str = MSG_NOT_FOUND) -> None:
        super().__init__(message)
        self.message = message


class ReceiptConflictError(Exception):
    def __init__(self, message: str = MSG_ALREADY_CONFIRMED) -> None:
        super().__init__(message)
        self.message = message


class ReceiptListService:
    def search(self, date_from: date, date_to: date, warehouse_cd: str = "") -> QuerySet[Receipt, dict[str, Any]]:
        product = ExpressionWrapper(
            F("quantity") * F("unit_price"), output_field=DecimalField(max_digits=24, decimal_places=5)
        )
        rows = Receipt.objects.filter(
            deleted_flg=False,
            received_time__gte=date_from,
            received_time__lte=datetime.combine(date_to, time.max),
        )
        if warehouse_cd:
            rows = rows.filter(warehouse_cd=warehouse_cd)
        amount = Floor(product, output_field=DecimalField(max_digits=18, decimal_places=0))
        return rows.annotate(amount=amount).order_by("received_time", "receipt_no").values(*LIST_FIELDS)

    def totals(self, rows: QuerySet[Receipt, dict[str, Any]]) -> dict[str, Decimal]:
        found = rows.aggregate(total_quantity=Sum("quantity"), total_amount=Sum("amount"))
        return {name: value if value is not None else Decimal("0") for name, value in found.items()}

    def confirm(self, receipt_id: int, user_cd: str) -> Receipt:
        with transaction.atomic():
            receipt = Receipt.objects.select_for_update().filter(pk=receipt_id, deleted_flg=False).first()
            if receipt is None:
                raise ReceiptNotFoundError()
            if receipt.confirmed_flg:
                raise ReceiptConflictError()
            receipt.confirmed_flg = True
            receipt.confirmed_time = timezone.now()
            receipt.save(update_fields=["confirmed_flg", "confirmed_time"])
            ReceiptConfirmLog.objects.create(
                receipt=receipt, confirmed_by_cd=user_cd, confirmed_time=receipt.confirmed_time
            )
        return receipt
