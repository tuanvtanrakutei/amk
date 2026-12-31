from __future__ import annotations

from typing import Any

from rest_framework import serializers


class ReceiptListQuerySerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    warehouse_cd = serializers.CharField(max_length=4, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": ["終了日は開始日以降の日付を入力してください。"]})
        return attrs


class ReceiptRowSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    receipt_no = serializers.CharField()
    received_time = serializers.DateTimeField()
    warehouse_cd = serializers.CharField()
    supplier_cd = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2)
    amount = serializers.DecimalField(max_digits=18, decimal_places=0)
    confirmed_flg = serializers.BooleanField()


class ReceiptTotalsSerializer(serializers.Serializer):
    total_quantity = serializers.DecimalField(max_digits=18, decimal_places=3)
    total_amount = serializers.DecimalField(max_digits=22, decimal_places=0)


class ReceiptConfirmSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    receipt_no = serializers.CharField()
    confirmed_flg = serializers.BooleanField()
    confirmed_time = serializers.DateTimeField()


class PaginationSerializer(serializers.Serializer):
    next = serializers.CharField(allow_null=True)
    previous = serializers.CharField(allow_null=True)


class ReceiptListMetaSerializer(serializers.Serializer):
    totals = ReceiptTotalsSerializer()


class ReceiptListResponseSerializer(serializers.Serializer):
    data = ReceiptRowSerializer(many=True)
    pagination = PaginationSerializer()
    meta = ReceiptListMetaSerializer()


class ReceiptConfirmResponseSerializer(serializers.Serializer):
    data = ReceiptConfirmSerializer()


class ErrorBodySerializer(serializers.Serializer):
    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.JSONField()


class ErrorResponseSerializer(serializers.Serializer):
    error = ErrorBodySerializer()
