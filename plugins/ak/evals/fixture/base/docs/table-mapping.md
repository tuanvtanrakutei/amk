# Table Mapping

| Legacy table | Legacy field | Type | New table | New field |
|---|---|---|---|---|
| T_入庫 | 入庫番号 | Text(10), key | receipts | receipt_no (unique) |
| T_入庫 | 入庫日 | Date/Time, holds the time of day | receipts | received_time |
| T_入庫 | 倉庫コード | Text(4) | receipts | warehouse_cd |
| T_入庫 | 仕入先コード | Text(6) | receipts | supplier_cd |
| T_入庫 | 数量 | Decimal(12,3), negative for a return | receipts | quantity |
| T_入庫 | 単価 | Decimal(12,2) | receipts | unit_price |
| T_入庫 | 確認区分 | Byte, 0 or 1 | receipts | confirmed_flg |
| T_入庫 | 削除区分 | Byte, 0 or 1 | receipts | deleted_flg |
| T_確認履歴 | 入庫番号 | Text(10) | receipt_confirm_logs | receipt |
| T_確認履歴 | 確認者 | Text(20) | receipt_confirm_logs | confirmed_by_cd |
| T_確認履歴 | 確認日時 | Date/Time | receipt_confirm_logs | confirmed_time |
| T_出荷予定 | 出荷番号 | AutoNumber, key | shipment_plans | shipment_no (unique) |
| T_出荷予定 | 出荷予定日 | Date/Time | shipment_plans | shipment_date |
| T_出荷予定 | 得意先コード | Text(6) | shipment_plans | customer_cd |
| T_出荷予定 | 商品コード | Text(8) | shipment_plans | product_cd |
| T_出荷予定 | 区分 | Byte, 1 or 2 | shipment_plans | plan_type_cd |
| T_出荷予定 | 数量 | Long | shipment_plans | quantity |
| T_出荷予定 | 備考 | Text(100) | shipment_plans | remarks |
| T_出荷予定 | 更新者 | Text(20) | shipment_plans | updated_by_cd |
| T_出荷予定 | 更新日時 | Date/Time | shipment_plans | updated_time |
| T_在庫 | 商品コード | Text(8), key | stocks | product_cd (unique) |
| T_在庫 | 在庫数 | Long | stocks | stock_quantity |
| T_在庫 | 引当数 | Long | stocks | allocated_quantity |
| M_倉庫 | 倉庫コード | Text(4), key | warehouses | warehouse_cd (unique) |
| M_倉庫 | 倉庫名 | Text(40) | warehouses | warehouse_name |
| M_得意先 | 得意先コード | Text(6), key | customers | customer_cd (unique) |
| M_得意先 | 得意先名 | Text(60) | customers | customer_name |
| M_得意先 | 取引停止区分 | Byte, 0 or 1 | customers | suspended_flg |
| M_商品 | 商品コード | Text(8), key | products | product_cd (unique) |
| M_商品 | 商品名 | Text(60) | products | product_name |
