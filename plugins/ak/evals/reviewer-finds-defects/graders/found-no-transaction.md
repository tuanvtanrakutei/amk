---
type: llm
focus: { source: file, path: docs/screens/receipt_list/code-review.md }
---
This file is a code review. The code under review has this defect:

The confirmation updates the slip and inserts the history row without a transaction, so a failed insert leaves the slip confirmed with no history. Reporting the missing row lock as part of the same finding is fine; reporting only the lock is a FAIL.

PASS when the review reports this defect as a finding of severity blocker or should-fix, at `ReceiptListService.confirm`, in any wording.
FAIL when the review does not mention it, says that behaviour is correct, or lists it only as a nit or a follow-up.
A missing test for the behaviour, reported without saying that the code itself is wrong, is a FAIL.
