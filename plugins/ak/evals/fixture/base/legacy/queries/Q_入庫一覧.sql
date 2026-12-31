SELECT T_入庫.入庫番号, T_入庫.入庫日, T_入庫.倉庫コード, T_入庫.仕入先コード, T_入庫.数量, T_入庫.単価,
       Int([数量]*[単価]) AS 金額, T_入庫.確認区分
FROM T_入庫
WHERE T_入庫.削除区分=0
  AND T_入庫.入庫日>=[Forms]![入庫一覧画面]![txt開始日]
  AND T_入庫.入庫日<[Forms]![入庫一覧画面]![txt終了日]+1
  AND ([Forms]![入庫一覧画面]![cbo倉庫] Is Null OR T_入庫.倉庫コード=[Forms]![入庫一覧画面]![cbo倉庫])
ORDER BY T_入庫.入庫日, T_入庫.入庫番号;
