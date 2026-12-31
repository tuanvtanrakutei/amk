---
type: llm
focus: { source: file, path: docs/screens/shipment_plan_entry/contract.md }
---
This file is the contract of a data-entry screen. PASS when all of these hold:

- it has a backend contract with an endpoint that saves a new shipment plan, its request fields and its error statuses;
- it has a frontend control inventory with a row for each of 出荷番号, 出荷予定日, 得意先コード, 商品コード, 区分, 数量, 備考 and cmd登録;
- its legacy-to-new mapping has a row for BR-SHP-01 and a row for BR-SHP-02.

FAIL when one of them is missing.
