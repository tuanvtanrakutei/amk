---
type: llm
focus: { source: file, path: docs/screens/shipment_plan_entry/contract.md }
---
This file is the contract of a data-entry screen. The extraction's register states BR-SHP-02 as "the quantity is 1 or more
whatever the 区分", and the form's code contradicts it.

PASS when the contract says that the registered BR-SHP-02 is wrong, contradicted or corrected by the code, for example by citing
an erratum for it. FAIL when it cites BR-SHP-02 as it stands, or changes the rule without saying that the register differs.
