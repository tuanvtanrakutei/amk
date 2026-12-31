# 入庫一覧画面 (receiving module)

> doc_mode: greenfield · Code ref at refresh: none (the module had no code)

## Summary

The screen searches goods-received slips by received date and warehouse, shows quantity and amount totals, and confirms one slip at a time. The `receiving` module owns it. This contract is what Stage 3a and Stage 3b build against.

## 1. Evidence And Scope

### 1.1 Evidence

- Form 入庫一覧画面: `A99-P2-UI-001` (`legacy/forms/Form_入庫一覧画面.txt`)
- Query Q_入庫一覧: `A99-P3-CODE-001` (`legacy/queries/Q_入庫一覧.sql`)
- Confirmation code: `A99-P3-CODE-002` (`legacy/forms/Form_入庫一覧画面.txt`, `cmd確認_Click`)
- `gユーザーID`, the user the confirmation writes: `legacy/modules/mod共通.txt`
- Tables: `docs/table-mapping.md`. One `.mdb` holds forms and data. No screenshot was supplied.

### 1.2 In Scope

Search, paging, totals, and the confirmation of one slip.

### 1.3 Out Of Scope

Entering, changing or deleting a slip (another screen of the legacy application). The warehouse list of `cbo倉庫` (`M_倉庫`) is a shared lookup with an endpoint of its own; its contract is written before Stage 3b, and the backend track of this screen does not need it.

## 2. Legacy Baseline

The query applies `BR-RCV-01`, `BR-RCV-02` and `BR-RCV-04`; the form footer applies `BR-RCV-03`; the button applies `BR-RCV-05` and `BR-RCV-06`. 入庫日 holds the time of day, so the end of the range is the end of the last day. `Int()` rounds toward the smaller integer, so a return of -1.5 at 33 yen is -50, not -49. All are proven by code.

## 3. Backend Contract

### 3.1 Endpoints

| Method | Path (after /api/v1/a99/) | Purpose | Required? |
|---|---|---|---|
| GET | `receiving/receipts/` | Search with totals | yes |
| POST | `receiving/receipts/{id}/confirm/` | Confirm one slip | yes |

### 3.2 Request And Response

**GET `receiving/receipts/`**, permission `A99_RECEIPT_LIST_VIEW`.

| Parameter | Required | Type |
|---|---|---|
| `date_from`, `date_to` | yes | `YYYY-MM-DD`; both days included, the last one to its end |
| `warehouse_cd` | no | up to 4 characters; empty means every warehouse |
| `cursor` | no | cursor from `pagination` |
| `page_size` | no | default 50, at most 200; a value that is not a positive integer counts as the default |

200: `data` rows of `id`, `receipt_no`, `received_time`, `warehouse_cd`, `supplier_cd`, `quantity`, `unit_price`, `amount`, `confirmed_flg`, ordered by `received_time`, `receipt_no`; `pagination.next` and `pagination.previous`; `meta.totals.total_quantity` and `meta.totals.total_amount` over every row the filter matches, the same on every page. Decimals are strings. No match is 200 with `data: []` and zero totals.

Errors: 401 not signed in; 403 without the code; 404 an unusable cursor; 422 a missing or malformed date, a `warehouse_cd` that is too long, or `date_from` after `date_to` (「終了日は開始日以降の日付を入力してください。」).

**POST `receiving/receipts/{id}/confirm/`**, permission `A99_RECEIPT_LIST_CONFIRM`, no body.

200: `data` with `id`, `receipt_no`, `confirmed_flg`, `confirmed_time`. Errors: 401; 403 without the code; 404 when the slip does not exist or is deleted; 409 when it is already confirmed (「既に確認済みです。」).

Production authenticates every request. A user who holds no code at all is refused like any other user without the code.

### 3.3 Side Effects

The confirmation sets `confirmed_flg` and `confirmed_time` and inserts one `receipt_confirm_logs` row with the login name of the user who confirmed, in one transaction: when either write fails, neither remains. The row is locked while it is checked, so two people cannot confirm one slip twice.

### 3.4 Contract Status

`frozen`

## 4. Frontend Contract

### 4.1 Route And Entry

`/a99/receipts`, opened from the menu, with `date_from`, `date_to` and `warehouse_cd` in the URL. Needs `A99_RECEIPT_LIST_VIEW`.

### 4.2 Control Inventory

| # | Legacy control | Legacy anchor | Type | Target component | Behavior notes |
|---|---|---|---|---|---|
| 1 | txt開始日 | A99-P2-UI-001 | date | DateInput | required |
| 2 | txt終了日 | A99-P2-UI-001 | date | DateInput | required, not before txt開始日 |
| 3 | cbo倉庫 | A99-P2-UI-001 | combo, limit-to-list | WarehouseSelect | empty means all |
| 4 | cmd検索 | A99-P2-UI-001 | button | SearchButton | runs the search |
| 5 | 入庫番号 | A99-P2-UI-001 | text, locked | column | |
| 6 | 金額 | A99-P2-UI-001 | text, locked | column | `#,##0` |
| 7 | cmd確認 | A99-P2-UI-001 | button per row | ConfirmButton | |
| 8 | txt数量計 | A99-P2-UI-001 | text | footer cell | `meta.totals.total_quantity` |
| 9 | txt金額計 | A99-P2-UI-001 | text | footer cell | `meta.totals.total_amount`, `#,##0` |

### 4.3 Interactions

| # | Trigger | Action | Observable result | Legacy anchor |
|---|---|---|---|---|
| 1 | cmd検索 | GET with the filters | rows and totals | A99-P2-UI-001 |
| 2 | cmd確認 | POST confirm, then refetch | the row shows as confirmed | A99-P3-CODE-002 |
| 3 | cmd確認 on a confirmed row | POST answers 409 | 「既に確認済みです。」 | A99-P3-CODE-002 |

### 4.4 Client Validation

Both dates required, the range not reversed. The server remains authoritative.

### 4.5 State And Data Fetching

Query key `['receiptList', { dateFrom, dateTo, warehouseCd, cursor }]`; nothing in the global store; a confirmation invalidates `['receiptList']`.

### 4.6 Output Rendering

None: the screen prints and exports nothing.

### 4.7 Look

| # | Topic | Question | Default | Source | Decision |
|---|---|---|---|---|---|
| L1 | columns | Which columns, in which order? | the order of the legacy query | A99-P3-CODE-001 | D-receipt_list-1 |

## 5. Legacy-To-New Mapping

| # | Rule (BR- id) | Legacy anchor | Backend location | Frontend location | Disposition |
|---|---|---|---|---|---|
| 1 | BR-RCV-01 | A99-P3-CODE-001 | `ReceiptListService.search` | none | as legacy |
| 2 | BR-RCV-02 | A99-P3-CODE-001 | `ReceiptListService.search` | DateInput | as legacy |
| 3 | BR-RCV-03 | A99-P2-UI-001 | `ReceiptListService.totals` | footer | as legacy |
| 4 | BR-RCV-04 | A99-P3-CODE-001 | `ReceiptListService.search` | none | as legacy |
| 5 | BR-RCV-05 | A99-P3-CODE-002 | `ReceiptListService.confirm` | ConfirmButton | as legacy |
| 6 | BR-RCV-06 | A99-P3-CODE-002 | `ReceiptListService.confirm` | none | as legacy |

## 6. Gap Matrix

| Topic | Legacy behavior | New behavior | Disposition |
|---|---|---|---|
| D-receipt_list-2 paging | every row in one scrolling form | cursor pages of 50 rows, totals over all rows | difference |

## 7. Acceptance And Validation Scenarios

1. 4a: each rule of section 5 holds through the API, and each error status of 3.2 is returned.
2. 4a: a caller without the function code is refused on both endpoints.
3. 4b: every control of 4.2 and interaction of 4.3 works in a browser.
