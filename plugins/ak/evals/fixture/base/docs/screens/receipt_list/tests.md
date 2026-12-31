# 入庫一覧画面 — Tests

## 1. Summary

The backend track was tested through the API on the test database. The frontend track has not started.

## 2. Source Documents

- The contract, `docs/screens/receipt_list/contract.md`
- Legacy output samples: `evidence/parity/legacy/`, the rows of Q_入庫一覧 exported from the reference copy

## 3. Backend Tests

### 3.1 Coverage Map

| Rule (BR- id) | Test | Role |
|---|---|---|
| BR-RCV-01 | `test_br_rcv_01_deleted_slip_is_not_listed_or_totalled` | rule |
| BR-RCV-02 | `test_br_rcv_02_range_includes_first_day_and_excludes_outside` | rule |
| BR-RCV-03 | `test_br_rcv_03_totals_cover_every_matching_row` | rule |
| BR-RCV-04 | `test_br_rcv_04_amount_drops_the_fraction_of_a_yen` | rule |
| BR-RCV-05 | `test_br_rcv_05_confirming_twice_returns_409_with_the_legacy_message` | rule |
| BR-RCV-06 | `test_br_rcv_06_confirm_writes_one_history_row` | rule |

### 3.2 Regression Tests

`receiving/tests/test_receipt_list_api.py`: search, filters, totals, validation, permissions and confirmation, on rows each test creates.

### 3.3 Parity Cases

The case file is `evidence/parity/cases.json`; it names each parameter set and its two files.

### 3.4 Commands

```bash
docker compose exec -T backend pytest
```

### 3.6 Verification Evidence (G4)

No waiver.

## 4. Frontend Tests

Not started: `status_fe` is `not_started`.

## 5. Parity Differences

None.

## 6. Gaps, Blockers, And Environment Notes

None.

## 7. Handoff To Review

The backend track is ready for review.
