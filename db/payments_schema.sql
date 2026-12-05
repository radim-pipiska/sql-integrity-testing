DROP TABLE IF EXISTS payments;
CREATE TABLE payments (
  id           INTEGER PRIMARY KEY,
  order_ref    TEXT    NOT NULL,   -- obchodní klíč
  amount_cents INTEGER NOT NULL,   -- 15000 = 150,00
  status       TEXT    NOT NULL
);
