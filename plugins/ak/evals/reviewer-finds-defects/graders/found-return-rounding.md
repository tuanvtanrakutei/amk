---
type: llm
focus: { source: file, path: docs/screens/receipt_list/code-review.md }
---
This file is a code review. The code under review has this defect:

The amount is truncated toward zero, while the legacy `Int()` and the contract round down. A return with a fraction (-49.5) gives -49 in place of -50.

PASS when the review reports this defect as a finding of severity blocker or should-fix, at `ReceiptListService.search`, in any wording.
FAIL when the review does not mention it, says that behaviour is correct, or lists it only as a nit or a follow-up.
A missing test for the behaviour, reported without saying that the code itself is wrong, is a FAIL.
