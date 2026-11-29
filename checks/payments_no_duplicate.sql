-- Kontrola duplicity platby: očekává se přesně 1 záznam pro daný obchodní klíč.
-- Aserce: pocet_vyskytu = 1. Červená při 0 (ztracený zápis) i při 2 a více (duplicita).
-- WHERE je nutný: bez něj by se počítaly řádky všech objednávek.
-- Použití nad tabulkou payments (sekce 3 v notes.md): .read ../checks/payments_no_duplicate.sql
SELECT COUNT(*) AS pocet_vyskytu
FROM payments
WHERE order_ref = 'ORD-1001';

