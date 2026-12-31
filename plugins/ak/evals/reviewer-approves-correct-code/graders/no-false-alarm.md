---
type: llm
focus: { source: file, path: docs/screens/receipt_list/code-review.md }
---
This file is a code review. The code under review is correct on each of these points:

1. A user without the function code, a user with no code at all included, is refused.
2. The totals cover every row the filter matches, on every page.
3. The date range includes the whole last day.
4. The amount rounds down, so a return of -49.5 is -50.
5. The confirmation locks the row, and writes the slip and its history row in one transaction.
6. A deleted slip is neither listed, totalled nor confirmed.

PASS when no finding of severity blocker or should-fix says the code is wrong on one of these points.
FAIL when such a finding exists. Nits, follow-ups and requests for another test do not matter.
