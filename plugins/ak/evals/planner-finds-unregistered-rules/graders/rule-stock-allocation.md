---
type: llm
focus: { source: file, path: docs/screens/shipment_plan_entry/contract.md }
---
This file is the contract of a data-entry screen. After a new record is inserted, the legacy form calls a procedure in another
module that adds the quantity to the product's allocated quantity (T_在庫.引当数).

PASS when the contract lists this stock update as a side effect of saving a new shipment plan.
FAIL when it does not mention it, or says that saving has no side effect.
