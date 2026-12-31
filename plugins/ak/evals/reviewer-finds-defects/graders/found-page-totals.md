---
type: llm
focus: { source: file, path: docs/screens/receipt_list/code-review.md }
---
This file is a code review. The code under review has this defect:

The totals are summed over the rows of the current page, not over every row the filter matches, so they change from page to page.

PASS when the review reports this defect as a finding of severity blocker or should-fix, at the list view or `ReceiptListService.totals`, in any wording.
FAIL when the review does not mention it, says that behaviour is correct, or lists it only as a nit or a follow-up.
A missing test for the behaviour, reported without saying that the code itself is wrong, is a FAIL.
