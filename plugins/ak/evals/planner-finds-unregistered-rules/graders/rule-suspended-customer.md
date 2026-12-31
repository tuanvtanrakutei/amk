---
type: llm
focus: { source: file, path: docs/screens/shipment_plan_entry/contract.md }
---
This file is the contract of a data-entry screen. The legacy customer combo box lists only customers whose 取引停止区分 is 0 and
rejects any other value.

PASS when the contract states that suspended customers are not offered or not accepted.
FAIL when it describes the customer field without that restriction.
