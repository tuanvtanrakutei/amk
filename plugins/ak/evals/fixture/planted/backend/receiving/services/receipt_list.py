from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Any

from django.db.models import DecimalField, ExpressionWrapper, F, QuerySet
from django.db.models.functions import Abs, Floor, Sign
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
            received_time__range=(date_from, date_to),
        )
        if warehouse_cd:
            rows = rows.filter(warehouse_cd=warehouse_cd)
        amount = ExpressionWrapper(
            Sign(product) * Floor(Abs(product)), output_field=DecimalField(max_digits=18, decimal_places=0)
        )
        return rows.annotate(amount=amount).order_by("received_time", "receipt_no").values(*LIST_FIELDS)

    def totals(self, rows: Iterable[dict[str, Any]]) -> dict[str, Decimal]:
        total_quantity = Decimal("0")
        total_amount = Decimal("0")
        for row in rows:
            total_quantity += row["quantity"]
            total_amount += row["amount"]
        return {"total_quantity": total_quantity, "total_amount": total_amount}

    def confirm(self, receipt_id: int, user_cd: str) -> Receipt:
        receipt = Receipt.objects.filter(pk=receipt_id).first()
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
