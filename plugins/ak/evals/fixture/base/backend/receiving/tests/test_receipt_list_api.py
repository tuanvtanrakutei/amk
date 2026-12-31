from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from common.permission_codes import AppFunctionCd
from receiving.models import ReceiptConfirmLog

LIST_URL = "/api/v1/a99/receiving/receipts/"
APRIL = {"date_from": "2026-04-01", "date_to": "2026-04-30"}


def confirm_url(receipt_id: int) -> str:
    return f"{LIST_URL}{receipt_id}/confirm/"


def numbers(response) -> list[str]:
    return [row["receipt_no"] for row in response.json()["data"]]


@pytest.mark.django_db
class TestReceiptListApi:
    def test_br_rcv_01_deleted_slip_is_not_listed_or_totalled(self, client, make_receipt):
        kept = make_receipt()
        make_receipt(deleted_flg=True)
        response = client.get(LIST_URL, APRIL)
        assert response.status_code == 200
        assert numbers(response) == [kept.receipt_no]
        assert Decimal(response.json()["meta"]["totals"]["total_amount"]) == Decimal("1000")

    def test_br_rcv_02_range_includes_first_day_and_excludes_outside(self, client, make_receipt):
        make_receipt(received_time=datetime(2026, 3, 31, 23, 59))
        first = make_receipt(received_time=datetime(2026, 4, 1))
        last = make_receipt(received_time=datetime(2026, 4, 30))
        make_receipt(received_time=datetime(2026, 5, 1))
        assert numbers(client.get(LIST_URL, APRIL)) == [first.receipt_no, last.receipt_no]

    def test_br_rcv_02_last_day_includes_a_slip_received_in_the_afternoon(self, client, make_receipt):
        row = make_receipt(received_time=datetime(2026, 4, 30, 15, 30))
        assert numbers(client.get(LIST_URL, APRIL)) == [row.receipt_no]

    def test_br_rcv_03_totals_cover_every_matching_row(self, client, make_receipt):
        for _ in range(3):
            make_receipt()
        totals = client.get(LIST_URL, APRIL).json()["meta"]["totals"]
        assert Decimal(totals["total_quantity"]) == Decimal("30")
        assert Decimal(totals["total_amount"]) == Decimal("3000")

    def test_br_rcv_03_totals_do_not_change_with_the_page(self, client, make_receipt):
        for _ in range(3):
            make_receipt()
        first = client.get(LIST_URL, {**APRIL, "page_size": 2}).json()
        assert len(first["data"]) == 2
        second = client.get(first["pagination"]["next"]).json()
        assert len(second["data"]) == 1
        assert Decimal(first["meta"]["totals"]["total_amount"]) == Decimal("3000")
        assert second["meta"]["totals"] == first["meta"]["totals"]

    def test_br_rcv_04_amount_drops_the_fraction_of_a_yen(self, client, make_receipt):
        make_receipt(quantity=Decimal("1.500"), unit_price=Decimal("33.00"))
        assert client.get(LIST_URL, APRIL).json()["data"][0]["amount"] == "49"

    def test_br_rcv_04_amount_of_a_return_rounds_down(self, client, make_receipt):
        make_receipt(quantity=Decimal("-1.500"), unit_price=Decimal("33.00"))
        body = client.get(LIST_URL, APRIL).json()
        assert body["data"][0]["amount"] == "-50"
        assert Decimal(body["meta"]["totals"]["total_amount"]) == Decimal("-50")

    def test_list_with_warehouse_filter_returns_only_that_warehouse(self, client, make_receipt):
        make_receipt(warehouse_cd="W01")
        row = make_receipt(warehouse_cd="W02")
        assert numbers(client.get(LIST_URL, {**APRIL, "warehouse_cd": "W02"})) == [row.receipt_no]

    def test_list_with_no_match_returns_empty_data_and_zero_totals(self, client):
        response = client.get(LIST_URL, APRIL)
        assert response.status_code == 200
        assert response.json()["data"] == []
        assert Decimal(response.json()["meta"]["totals"]["total_amount"]) == Decimal("0")

    def test_list_with_reversed_range_returns_422(self, client):
        response = client.get(LIST_URL, {"date_from": "2026-04-30", "date_to": "2026-04-01"})
        assert response.status_code == 422

    def test_list_without_a_date_returns_422(self, client):
        assert client.get(LIST_URL, {"date_from": "2026-04-01"}).status_code == 422

    def test_list_with_the_last_possible_date_returns_the_rows(self, client, make_receipt):
        row = make_receipt()
        assert numbers(client.get(LIST_URL, {**APRIL, "date_to": "9999-12-31"})) == [row.receipt_no]

    @pytest.mark.parametrize("cursor", ["zzz", "cD1hYmM="])
    def test_list_with_an_unusable_cursor_returns_404(self, client, make_receipt, cursor):
        make_receipt()
        assert client.get(LIST_URL, {**APRIL, "cursor": cursor}).status_code == 404

    def test_list_without_login_returns_401(self):
        assert APIClient().get(LIST_URL, APRIL).status_code == 401

    def test_list_with_another_permission_returns_403(self, client_with):
        assert client_with(AppFunctionCd.RECEIPT_LIST_CONFIRM).get(LIST_URL, APRIL).status_code == 403

    def test_list_with_no_permission_at_all_returns_403(self, client_with):
        assert client_with().get(LIST_URL, APRIL).status_code == 403


@pytest.mark.django_db
class TestReceiptConfirmApi:
    def test_br_rcv_05_confirm_marks_the_slip(self, client, make_receipt):
        row = make_receipt()
        response = client.post(confirm_url(row.id))
        assert response.status_code == 200
        row.refresh_from_db()
        assert row.confirmed_flg is True
        assert row.confirmed_time is not None

    def test_br_rcv_05_confirming_twice_returns_409_with_the_legacy_message(self, client, make_receipt):
        row = make_receipt()
        client.post(confirm_url(row.id))
        response = client.post(confirm_url(row.id))
        assert response.status_code == 409
        assert response.json()["error"]["message"] == "既に確認済みです。"
        assert ReceiptConfirmLog.objects.filter(receipt=row).count() == 1

    def test_br_rcv_05_confirming_a_deleted_slip_returns_404(self, client, make_receipt):
        row = make_receipt(deleted_flg=True)
        assert client.post(confirm_url(row.id)).status_code == 404
        row.refresh_from_db()
        assert row.confirmed_flg is False

    def test_br_rcv_06_confirm_writes_one_history_row(self, client, make_receipt):
        row = make_receipt()
        client.post(confirm_url(row.id))
        log = ReceiptConfirmLog.objects.get(receipt=row)
        row.refresh_from_db()
        assert log.confirmed_time == row.confirmed_time
        assert log.confirmed_by_cd == "user1"

    def test_br_rcv_06_slip_stays_unconfirmed_when_the_history_row_fails(self, client, make_receipt):
        row = make_receipt()
        with patch.object(ReceiptConfirmLog.objects, "create", side_effect=RuntimeError("write failed")):
            assert client.post(confirm_url(row.id)).status_code == 500
        row.refresh_from_db()
        assert row.confirmed_flg is False

    def test_confirm_with_unknown_id_returns_404(self, client):
        assert client.post(confirm_url(999)).status_code == 404

    def test_confirm_without_login_returns_401(self, make_receipt):
        assert APIClient().post(confirm_url(make_receipt().id)).status_code == 401

    def test_confirm_with_view_permission_only_returns_403(self, client_with, make_receipt):
        row = make_receipt()
        assert client_with(AppFunctionCd.RECEIPT_LIST_VIEW).post(confirm_url(row.id)).status_code == 403
