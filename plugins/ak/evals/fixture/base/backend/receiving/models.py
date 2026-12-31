from __future__ import annotations

from django.db import models


class Receipt(models.Model):
    """One goods-received slip (legacy T_入庫)."""

    receipt_no = models.CharField(max_length=10, unique=True, verbose_name="入庫番号", help_text="旧 T_入庫.入庫番号")
    received_time = models.DateTimeField(db_index=True, verbose_name="入庫日時", help_text="旧 T_入庫.入庫日(時刻を含む)")
    warehouse_cd = models.CharField(max_length=4, verbose_name="倉庫コード", help_text="旧 T_入庫.倉庫コード")
    supplier_cd = models.CharField(max_length=6, verbose_name="仕入先コード", help_text="旧 T_入庫.仕入先コード")
    quantity = models.DecimalField(
        max_digits=12, decimal_places=3, verbose_name="数量", help_text="返品はマイナス"
    )
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, verbose_name="単価", help_text="円")
    confirmed_flg = models.BooleanField(default=False, verbose_name="確認済", help_text="旧 T_入庫.確認区分")
    confirmed_time = models.DateTimeField(null=True, blank=True, verbose_name="確認日時", help_text="確認した日時")
    deleted_flg = models.BooleanField(default=False, verbose_name="削除", help_text="旧 T_入庫.削除区分")

    class Meta:
        db_table = "receipts"
        verbose_name = "入庫"
        ordering = ["received_time", "receipt_no"]


class ReceiptConfirmLog(models.Model):
    """One row per confirmation (legacy T_確認履歴)."""

    receipt = models.ForeignKey(
        Receipt,
        on_delete=models.PROTECT,
        related_name="confirm_logs",
        verbose_name="入庫",
        help_text="確認した入庫",
    )
    confirmed_by_cd = models.CharField(max_length=150, verbose_name="確認者コード", help_text="確認した利用者")
    confirmed_time = models.DateTimeField(verbose_name="確認日時", help_text="確認した日時")

    class Meta:
        db_table = "receipt_confirm_logs"
        verbose_name = "入庫確認履歴"
        ordering = ["id"]
