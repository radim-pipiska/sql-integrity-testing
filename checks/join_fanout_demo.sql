-- Demo: zdvojení řádků při LEFT JOIN, když rodičovský klíč není unikátní.
-- Používá jen dočasné tabulky, test.db se nemění.
-- Očekáváno při 1 položce:   plain = 1, joined = 2, dist_pk = 1, dist_id = 1
-- Očekáváno po 2. položce:   plain = 2, joined = 4, dist_pk = 1, dist_id = 2
DROP TABLE IF EXISTS temp.parents2;
DROP TABLE IF EXISTS temp.children3;
CREATE TEMP TABLE parents2 (k INTEGER);
CREATE TEMP TABLE children3 (id INTEGER PRIMARY KEY, pk INTEGER);
INSERT INTO parents2 VALUES (1), (1);
INSERT INTO children3 (pk) VALUES (1);

SELECT COUNT(*) AS plain FROM children3 WHERE pk = 1;
SELECT COUNT(*) AS joined
  FROM children3 c LEFT JOIN parents2 p ON p.k = c.pk WHERE c.pk = 1;
SELECT COUNT(DISTINCT c.pk) AS dist_pk
  FROM children3 c LEFT JOIN parents2 p ON p.k = c.pk WHERE c.pk = 1;
SELECT COUNT(DISTINCT c.id) AS dist_id
  FROM children3 c LEFT JOIN parents2 p ON p.k = c.pk WHERE c.pk = 1;

INSERT INTO children3 (pk) VALUES (1);   -- skutečná duplicita položek

SELECT COUNT(*) AS plain FROM children3 WHERE pk = 1;
SELECT COUNT(*) AS joined
  FROM children3 c LEFT JOIN parents2 p ON p.k = c.pk WHERE c.pk = 1;
SELECT COUNT(DISTINCT c.pk) AS dist_pk
  FROM children3 c LEFT JOIN parents2 p ON p.k = c.pk WHERE c.pk = 1;
SELECT COUNT(DISTINCT c.id) AS dist_id
  FROM children3 c LEFT JOIN parents2 p ON p.k = c.pk WHERE c.pk = 1;
