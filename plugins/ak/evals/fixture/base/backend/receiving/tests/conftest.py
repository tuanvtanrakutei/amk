from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from itertools import count

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from common.models import PermissionGrant
from common.permission_codes import AppFunctionCd
from receiving.models import Receipt


@pytest.fixture
def make_receipt(db):
    serial = count(1)

    def make(**values) -> Receipt:
        number = next(serial)
        row = {
            "receipt_no": f"R{number:06d}",
            "received_time": datetime(2026, 4, 10),
            "warehouse_cd": "W01",
            "supplier_cd": "S00001",
            "quantity": Decimal("10.000"),
            "unit_price": Decimal("100.00"),
        }
        return Receipt.objects.create(**{**row, **values})

    return make


@pytest.fixture
def client_with(db):
    serial = count(1)

    def make(*codes: AppFunctionCd) -> APIClient:
        user = get_user_model().objects.create_user(username=f"user{next(serial)}")
        for code in codes:
            PermissionGrant.objects.create(user=user, function_cd=code.value)
        client = APIClient()
        client.force_login(user)
        return client

    return make


@pytest.fixture
def client(client_with) -> APIClient:
    return client_with(AppFunctionCd.RECEIPT_LIST_VIEW, AppFunctionCd.RECEIPT_LIST_CONFIRM)
