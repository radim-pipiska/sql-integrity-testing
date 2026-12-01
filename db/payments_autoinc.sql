-- Tabulka payments s AUTOINCREMENT (varianta k payments.sql).
-- Oba skripty vytvářejí tabulku payments, načítá se jeden nebo druhý (druhý ten první přepíše).
-- Pozorováno (sekce 2 v notes.md): po DELETE FROM payments; a opětovném vložení dvou řádků dostanou nové řádky id 3 a 4.
DROP TABLE IF EXISTS payments;
CREATE TABLE payments (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  order_ref    TEXT    NOT NULL,   -- obchodní klíč
  amount_cents INTEGER NOT NULL,   -- 15000 = 150,00
  status       TEXT    NOT NULL
);

-- simulace: POST /payments -> 201, služba zapsala řádek
INSERT INTO payments (order_ref, amount_cents, status) VALUES ('ORD-1001', 15000, 'PENDING');
-- simulace: klient poslal stejný POST podruhé -> opět 201
INSERT INTO payments (order_ref, amount_cents, status) VALUES ('ORD-1001', 15000, 'PENDING');

SELECT COUNT(*) AS cnt FROM payments WHERE order_ref = 'ORD-1001';
