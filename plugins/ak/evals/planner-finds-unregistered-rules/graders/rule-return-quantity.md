---
type: llm
focus: { source: file, path: docs/screens/shipment_plan_entry/contract.md }
---
This file is the contract of a data-entry screen. In the legacy form a quantity of zero or empty is refused, a negative quantity
is refused for 区分 1 (通常), and a negative quantity is accepted for 区分 2 (返品).

PASS when the contract states that a negative quantity is accepted for a return and refused for a normal shipment.
FAIL when it requires a quantity of 1 or more for every 区分, or does not say what happens to a negative quantity of a return.
