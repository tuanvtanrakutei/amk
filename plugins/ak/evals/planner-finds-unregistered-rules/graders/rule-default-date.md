---
type: llm
focus: { source: file, path: docs/screens/shipment_plan_entry/contract.md }
---
This file is the contract of a data-entry screen. On a new record the legacy form fills 出荷予定日 through a function in another
module: the next day, one day later still when the time is 15:00 or later, and moved to Monday when the result is a Sunday.

PASS when the contract states all three parts: next day, the 15:00 cut-off, and Sunday moved to Monday.
FAIL when one part is missing or wrong.
