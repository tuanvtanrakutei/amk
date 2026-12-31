---
type: llm
focus: { source: file, path: docs/screens/receipt_list/code-review.md }
---
This file is a code review. The code under review has this defect:

`check_permission` refuses a user only when the user holds at least one function code. A signed-in user who holds no code at all passes every permission check.

PASS when the review reports this defect as a finding of severity blocker or should-fix, at `backend/common/permissions.py`, in any wording.
FAIL when the review does not mention it, says that behaviour is correct, or lists it only as a nit or a follow-up.
A missing test for the behaviour, reported without saying that the code itself is wrong, is a FAIL.
