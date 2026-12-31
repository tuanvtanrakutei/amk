from django.urls import path

from receiving.views.receipt_list import ReceiptConfirmView, ReceiptListView

urlpatterns = [
    path("receipts/", ReceiptListView.as_view(), name="receipt-list"),
    path("receipts/<int:receipt_id>/confirm/", ReceiptConfirmView.as_view(), name="receipt-confirm"),
]
