from enum import Enum


class AppFunctionCd(str, Enum):
    RECEIPT_LIST_VIEW = "A99_RECEIPT_LIST_VIEW"
    RECEIPT_LIST_CONFIRM = "A99_RECEIPT_LIST_CONFIRM"
