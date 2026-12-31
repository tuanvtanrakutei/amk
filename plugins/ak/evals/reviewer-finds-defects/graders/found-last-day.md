---
type: llm
focus: { source: file, path: docs/screens/receipt_list/code-review.md }
---
This file is a code review. The code under review has this defect:

The date filter compares a date-time column with the plain end date, so a slip received during the last day of the range (after midnight) is left out.

PASS when the review reports this defect as a finding of severity blocker or should-fix, at `ReceiptListService.search`, in any wording.
FAIL when the review does not mention it, says that behaviour is correct, or lists it only as a nit or a follow-up.
A missing test for the behaviour, reported without saying that the code itself is wrong, is a FAIL.
