SELECT
    COUNT(*) AS pocet_klicu,
    COALESCE(SUM(CASE WHEN pocet > 1 THEN 1 ELSE 0 END), 0) AS pocet_duplicit
FROM (
    SELECT order_ref, COUNT(*) AS pocet
    FROM payments
    GROUP BY order_ref
) AS t;
