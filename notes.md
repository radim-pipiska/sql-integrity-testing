# Poznámky: testování databází (SQLite)

Stav k 22. 12. 2026. Data v tabulkách `payments`, `payments_u`, `orders` a `order_items` jsou **simulovaná ručními `INSERT`y**, žádné reálné API se tu nevolá. `[POZOROVÁNO]` se proto týká chování SQLite a mých dotazů, ne chování nějaké služby. Od sekce 12 se kontroly spouštějí z Pythonu (`sqlite3`).

**Značky:** `[POZOROVÁNO]` = viděl jsem na vlastním výstupu · `[VÝKLAD]` = můj závěr z pozorování · `[HYPOTÉZA]` / `[OVĚŘIT]` = zatím nepodloženo · `[OTÁZKA NA ANALYTIKA]` · `/AI` = výstup AI, platí až po ověření spuštěním

* `[VÝKLAD]` Falešně zelený (můj termín) = test prošel, přestože vada existuje. Podle slovníku ISTQB jde o „false-negative result“, synonymum je „false-pass result“ ([zdroj](https://www.imbus.de/en/glossar/first_letter/F)). Termín „falešně pozitivní“ nepoužívám, je nejednoznačný.

---

## 1. Odpověď API vs. stav v databázi

* **Aserce na odpověď** ověřuje, co služba tvrdí (status `201`, tělo, hlavičky).
* **Test v databázi** ověřuje, co se skutečně stalo (kolik záznamů vzniklo, s jakými hodnotami, v jakém stavu).
* Příklad z Vacation API (týdny 5–6): `[POZOROVÁNO]` API vrátilo `200` pro nerozbalenou proměnnou `{{PersonId}}` a zapsalo záznam pod tento doslovný text. Stav jsem viděl přes API, ne přímo v databázi (k databázi Vacation API nemám přístup).
  * `[OTÁZKA NA ANALYTIKA]` Má API přijmout libovolný text jako `PersonId`?
* Odlišný případ: `202 Accepted` znamená jen „přijato“, konečný stav se ověřuje následně (týdny 5–6).

---

## 2. Chování prostředí (SQLite)

```sql
-- Spuštění z příkazové řádky (cestu k programu upravit podle instalace), vždy ze složky s databází: sqlite3 test.db
.databases        -- první kontrola: ukáže plnou cestu k otevřenému souboru
.headers on
.mode column

SELECT sqlite_version();
.quit
```
* `[POZOROVÁNO]` Verze `3.54.1` (balíček sqlite-tools-win-x64-3540100).

### Trvalost dat a správný soubor
* `[POZOROVÁNO]` Data v `test.db` po `.quit` a novém spuštění zůstala (řádky s `id` 3 a 4).
* `[POZOROVÁNO]` `sqlite3.exe` spuštěný z jiné složky než ze složky repozitáře pracoval s jinou kopií `test.db`. Po zkopírování souboru do složky repozitáře odpovídal jeho obsah očekávanému stavu.
* `[HYPOTÉZA]` Dojem, že data zmizela, mohl vzniknout i omylem provedeným `DROP` (příkaz vyvolaný šipkou z historie). Neověřeno.
* `[POZOROVÁNO]` `.databases` ukáže plnou cestu otevřeného souboru (`...\db\test.db`). Používat jako první kontrolu po spuštění.

```text
Connected to a transient in-memory database.
Use ".open FILENAME" to reopen on a persistent database.
```
* `[POZOROVÁNO]` Při spuštění `sqlite3.exe` bez názvu souboru se otevřela dočasná databáze v paměti (`memory->`). `.databases` vypsal `main: "" r/w` a `.tables` nevrátilo žádné tabulky (ani dříve vytvořenou `payments`).
* `[VÝKLAD]` Podle hlášky SQLite jde o dočasnou databázi. Zapisování do ní a ukončení relace jsem nezkoušel, takže „data zaniknou“ je zatím jen výklad hlášky. Testovací prostředí má cílit na souborovou DB a po startu to ověřit přes `.databases`.

### Cizí klíče ([`foreign_keys`](screenshots/Foreign_Key_switch_valid_only_for_the_current_connection.png))
```sql
PRAGMA foreign_keys;       -- výchozí stav 0
PRAGMA foreign_keys = ON;
PRAGMA foreign_keys;       -- po zapnutí 1
```
* `[POZOROVÁNO]` Výchozí hodnota `0`, po `= ON` hodnota `1`, po `.quit` a novém spuštění zase `0`.
* `[POZOROVÁNO]` Po restartu byl výpis v jiném formátu (rámečková tabulka, výchozí režim qbox), protože jsem nenastavil `.mode column`. Nastavení výpisu tedy také platí jen pro jedno spojení.
* `[POZOROVÁNO]` V `payments` žádný cizí klíč není. Sabotáž s cizím klíčem je v sekci 7.
* `[VÝKLAD]` Při `foreign_keys = 0` databáze osiřelý záznam přijala (sekce 7). Test, který se na cizí klíč spoléhá jako na ochranu, proto musí ověřit, že je kontrola na daném spojení zapnutá.

### Opakované `id` po smazání vs. `AUTOINCREMENT`
* `[POZOROVÁNO]` Tabulka s `id INTEGER PRIMARY KEY` (bez `AUTOINCREMENT`): po `DELETE FROM payments;` dostaly nově vložené řádky znovu `id` `1` a `2`.
* `[POZOROVÁNO]` Tabulka znovu vytvořená s `id INTEGER PRIMARY KEY AUTOINCREMENT`: vložené dva řádky (`id` 1, 2), `DELETE FROM payments;`, opětovné vložení dvou řádků. `SELECT * FROM payments;` ukázal `id` `3` a `4`.
* `[POZOROVÁNO]` Tabulka `payments` byla pro druhý pokus znovu vytvořena (`DROP` + `CREATE`), takže v databázi už není v původní podobě bez `AUTOINCREMENT`.
* Schéma `db/payments.sql` bez `AUTOINCREMENT` a s ním `db/payments_autoinc.sql`. S `UNIQUE` je ve schématu `db/payments_unique.sql`.
* `[VÝKLAD]` V pozorovaném případě se `id` s `AUTOINCREMENT` nezopakovala. Test, který po úklidu hledá záznam podle `id`, může u tabulky bez `AUTOINCREMENT` narazit na jiný, nově vytvořený řádek se stejným `id`.

---

## 3. Kontrola duplicity: čtyři dotazy a jejich chování

Dva styly SQL kontroly:
1. **„Spočítej“:** `SELECT COUNT(*) ...` a porovnat s očekáváním.
2. **„Najdi porušení“:** dotaz vrací řádky, které nemají existovat; prázdný výsledek = OK.

### [Dotaz 1:](screenshots/Duplicate_Check_with_COUNT.png) `COUNT(*)` (závěrečné řešení)
```sql
SELECT COUNT(*) AS cnt
FROM payments
WHERE order_ref = 'ORD-1001';
```
* Aserce: `cnt = 1`. Z pozorovaných hodnot 0 / 1 / 2 / 3 je červená při 0 (ztracený zápis) i při 2 a 3 (duplicita).
* Filtr `WHERE` je nutný: bez něj by dotaz počítal řádky všech objednávek.
* Alternativy aserce `cnt >= 1`, `cnt <> 0` (zelené při 2) a `cnt < 2` (zelená při 0) neumí zachytit obě chyby.
* `[POZOROVÁNO]` Přes `.read ../checks/payments_no_duplicate.sql` vrátil dotaz při 0, 1, 2 a 3 řádcích pro `ORD-1001` hodnoty `0`, `1`, `2`, `3`. Stav `2` vznikl načtením `db/payments.sql`, který vloží dva řádky `ORD-1001` (simulace dvojího `POST`).

### [Dotaz 2:](screenshots/Duplicate_Check_with_WHERE.png) „najdi porušení“
```sql
SELECT order_ref, COUNT(*) AS cnt
FROM payments
WHERE order_ref = 'ORD-1001'
GROUP BY order_ref
HAVING COUNT(*) > 1;
```
* `[POZOROVÁNO]` Při 0 i 1 záznamu **žádný řádek**, při 2 záznamech řádek `ORD-1001 / 2`. Bez `WHERE` stejné chování.
* `[VÝKLAD]` Prázdný výsledek nerozliší „nic se nezapsalo“ od „je to v pořádku“. `GROUP BY` na prázdné množině nevytvoří žádnou skupinu, `HAVING` to nezmění.

### [Dotaz 3:](screenshots/Duplicate_Check_HAVING_COUNT.png) varianta s `HAVING`
```sql
SELECT order_ref, COUNT(*) AS cnt
FROM payments
GROUP BY order_ref
HAVING COUNT(*) <> 0 OR COUNT(*) > 1;
```
* `[POZOROVÁNO]` 0 záznamů: žádný řádek. 1 záznam: `ORD-1001 / 1`. 2 záznamy: `ORD-1001 / 2`.
* `[VÝKLAD]` Rozliší 0 od 1, ale výsledek se musí interpretovat, takže to není přímý pass/fail. Část `OR COUNT(*) > 1` je zbytečná.

### [Dotaz 4:](screenshots/Duplicate_Check_with_DISTINCT.png) `DISTINCT` `/AI`
```sql
SELECT
    COUNT(*) AS celkem_radku,
    COUNT(*) - COUNT(DISTINCT order_ref) AS pocet_duplicit
FROM payments
WHERE order_ref = 'ORD-1001';
```
* `[POZOROVÁNO]` 0 záznamů: `0 / 0`. 1 záznam: `1 / 0`. 2 záznamy: `2 / 1`. 3 záznamy: `3 / 2` (řádek z tabulky od AI se při spuštění potvrdil).
* `[VÝKLAD]` S filtrem `WHERE` je `COUNT(DISTINCT order_ref)` vždy 0 nebo 1, takže `pocet_duplicit` je při 0 i při 1 záznamu stejně `0`. Kdyby test hlídal jen tento sloupec, byl by při ztraceném zápisu falešně zelený. Zachraňuje ho první sloupec.

### Přehled (stavy tabulky pro `ORD-1001`)

| Stav | Dotaz 1 `COUNT(*)` | Dotaz 2 `HAVING > 1` | Dotaz 3 `HAVING <> 0 OR > 1` | Dotaz 4 `/AI` (celkem / duplicity) |
| :--- | :--- | :--- | :--- | :--- |
| 0 záznamů | řádek s hodnotou `0` | žádný řádek | žádný řádek | `0 / 0` |
| 1 záznam (očekáváno) | `1` | žádný řádek | `ORD-1001 / 1` | `1 / 0` |
| 2 záznamy (duplicita) | `2` | `ORD-1001 / 2` | `ORD-1001 / 2` | `2 / 1` |
| 3 záznamy | `3` | neověřeno | neověřeno | `3 / 2` |

**Lekce:** nejlepší test je ten nejjednodušší, který umí selhat. Dotaz od AI byl složitější, než bylo potřeba, a jeho druhý sloupec sám o sobě nestačí.

---

## 4. Omezení `UNIQUE` a tiché potlačení chyby (`OR IGNORE`)

```sql
DROP TABLE IF EXISTS payments_u;
CREATE TABLE payments_u (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  order_ref    TEXT    NOT NULL UNIQUE,
  amount_cents INTEGER NOT NULL,
  status       TEXT    NOT NULL
);

INSERT INTO payments_u (order_ref, amount_cents, status) VALUES ('ORD-1001', 15000, 'PENDING');
INSERT INTO payments_u (order_ref, amount_cents, status) VALUES ('ORD-1001', 15000, 'PENDING');

INSERT OR IGNORE INTO payments_u (order_ref, amount_cents, status) VALUES ('ORD-1001', 99900, 'PAID');
SELECT * FROM payments_u;
```

* `[POZOROVÁNO]` Druhý běžný `INSERT` se stejným `order_ref` selhal chybou (viz sekce 6) a `SELECT * FROM payments_u;` ukázal pouze 1 řádek (`1 | ORD-1001 | 15000 | PENDING`).
* `[POZOROVÁNO]` `INSERT OR IGNORE` se stejným `order_ref` nevypsal žádnou chybu. Po variantě s hodnotami `99900` a `PAID` ukázal `SELECT * FROM payments_u;` dál původní řádek beze změny (`1 | ORD-1001 | 15000 | PENDING`). Nové hodnoty se nezapsaly a původní řádek nepřepsaly.
* `[POZOROVÁNO]` Tabulka `payments` nemá `UNIQUE` na `order_ref` a databáze dva řádky se stejným klíčem přijala (na rozdíl od `payments_u`).
* `[VÝKLAD]` `OR IGNORE` je nástroj vývojáře: zbavuje chyb. Pro testera se hlasitý signál (chyba z databáze) změnil na tichý.
* `[HYPOTÉZA]` Po použití `OR IGNORE` v aplikaci už test nepozná z chyby, že se druhý zápis nepovedl, a navenek to může vypadat jako úspěch. Závisí na implementaci API.
* `[VÝKLAD]` Aserce `cnt = 1` by na `payments_u` po konfliktním zápisu prošla (v tabulce je 1 řádek), ale nezachytí, že hodnoty zůstaly původní. Test musí kontrolovat i `amount_cents` a `status`. Jaké hodnoty má očekávat, určuje specifikace, ne pozorované chování databáze.
* `[POZOROVÁNO]` `SELECT COUNT(*) AS cnt FROM payments_u WHERE order_ref = 'ORD-1001';` po konfliktním zápisu vrátil `1`. Aserce `cnt = 1` tedy prošla, přestože se nové hodnoty (`99900`, `PAID`) zahodily.

---

## 5. Otázky na analytika

* `[OTÁZKA NA ANALYTIKA]` Je `order_ref` obchodní klíč, který musí být unikátní?
* `[OTÁZKA NA ANALYTIKA]` Má opakované stejné `POST` vytvořit jeden záznam (idempotence), nebo vrátit chybu? Očekávání `cnt = 1` je zatím moje domněnka.
* `[OTÁZKA NA ANALYTIKA]` Co se má stát, když přijde druhý požadavek se stejným klíčem, ale jinou částkou nebo stavem: odmítnout, přepsat záznam, nebo vrátit původní? Podle toho test očekává buď původní, nebo nové hodnoty.
* `[OTÁZKA NA ANALYTIKA]` Má databáze `UNIQUE` na `order_ref`, nebo duplicitu hlídá jen aplikace?
* `[OTÁZKA NA ANALYTIKA]` Je rodičovský klíč, přes který se spojují tabulky (v simulaci `orders.id`), v reálné databázi unikátní (primární klíč nebo `UNIQUE`)? Dotazy s `JOIN` (AI 1, AI 2) jsou na tom závislé.

---

## 6. Chybové hlášky (SQLite)

* Hláška pro [`HAVING COUNT(*) => 1;`](screenshots/HAVING_COUNT_Syntax_Error.png):
```text
Parse error near line 22: near ">": syntax error
   = 'ORD-1001' GROUP BY order_ref HAVING COUNT(*) => 1;
                                      error here ---^
```
* Hláška při porušení unikátního klíče v `payments_u` (zkopírováno z výstupu):
```text
Error near line 14: UNIQUE constraint failed: payments_u.order_ref
```

---

## 7. Cizí klíče (`FOREIGN KEY`) a osiřelé záznamy

Schéma (`db/schema_fk.sql`): tabulka `order_items` odkazuje na `orders(id)`.

```sql
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;

CREATE TABLE orders (
  id        INTEGER PRIMARY KEY,
  order_ref TEXT NOT NULL UNIQUE
);

CREATE TABLE order_items (
  id       INTEGER PRIMARY KEY,
  order_id INTEGER NOT NULL REFERENCES orders(id),
  sku      TEXT NOT NULL
);

INSERT INTO orders (id, order_ref) VALUES (1, 'ORD-1001');
```

### Dotaz na hledání osiřelých záznamů („najdi porušení“)
```sql
SELECT i.id, i.order_id
FROM order_items i
LEFT JOIN orders o ON o.id = i.order_id
WHERE o.id IS NULL;
```

### Postup v jedné relaci ([pozorované výsledky](screenshots/Foreign_keys_and_orphaned_records.png))

| Krok | `foreign_keys` | Příkaz | Pozorovaný výsledek |
| :--- | :--- | :--- | :--- |
| 1 | `0` | `PRAGMA foreign_keys;` | `0` |
| 2 | `0` | `INSERT INTO order_items (order_id, sku) VALUES (999, 'SKU-1');` | bez chyby; `SELECT * FROM order_items;` ukázal `1 \| 999 \| SKU-1` |
| 3 | `0` | dotaz na osiřelé záznamy | `1 \| 999` |
| 4 | `1` (po `= ON`) | `INSERT INTO order_items (order_id, sku) VALUES (998, 'SKU-2');` | chyba `FOREIGN KEY constraint failed` |
| 5 | `1` | `SELECT * FROM order_items;` | stále jen `1 \| 999 \| SKU-1` (998 se neuložil, 999 nezmizel) |
| 6 | `1` | `PRAGMA foreign_key_check;` | `order_items \| 1 \| orders \| 0` |
| – | `1` | dotaz na osiřelé záznamy po zapnutí | nespuštěno (v kroku 5 jen `SELECT *`, osiřelý řádek ukázal až PRAGMA foreign_key_check v kroku 6) |
| 7 | nová relace (`foreign_keys` nevypsáno, dříve vždy `0`; stejný pokus s vypsaným `foreign_keys = 0` viz sekce 8) | `PRAGMA foreign_key_check;` s osiřelým řádkem | `order_items \| 1 \| orders \| 0` |
| 8 | stejná | po `DELETE FROM order_items WHERE order_id = 999;` | žádné řádky (ve výchozím režimu `qbox` jen hlavička) |
| 9 | stejná | po `DELETE FROM order_items;`, `SELECT COUNT(*) FROM order_items;` | kontrola bez řádků, `COUNT(*) = 0` |

### Doslovné hlášky (SQLite)
```text
Error near line 11: FOREIGN KEY constraint failed
```
```text
Parse error near line 13: near "foreign_key_check": syntax error
  foreign_key_check;
  ^--- error here
```
* `[POZOROVÁNO]` Druhá hláška vznikla zadáním `foreign_key_check;` bez slova `PRAGMA`. Správně je `PRAGMA foreign_key_check;`.

### Poznatky
* `[POZOROVÁNO]` Definice `REFERENCES orders(id)` sama osiřelý záznam nezabrání: při `foreign_keys = 0` databáze `INSERT` s `order_id = 999` přijala (kroky 2 a 3).
* `[POZOROVÁNO]` Po zapnutí `foreign_keys = ON` selhal nový `INSERT` s neexistujícím `order_id` a dříve vložený osiřelý řádek zůstal (kroky 4 a 5). Zapnutí kontroly tedy starý osiřelý řádek neopravilo ani nesmazalo.
* `[POZOROVÁNO]` `PRAGMA foreign_key_check;` vrátil sloupce `table`, `rowid`, `parent`, `fkid` a řádek `order_items | 1 | orders | 0`.
* `[VÝKLAD]` Zapnutá kontrola chrání nové `INSERT`y (kroky 4 a 5). K `DELETE` rodiče a `UPDATE` potomka viz další odrážka.
* `[POZOROVÁNO]` 22. 12. 2026, `foreign_keys = ON`, nová relace v paměti, schéma z `db/schema_fk.sql`, jedna položka s `order_id = 1`: `DELETE FROM orders WHERE id = 1;` skončil chybou `FOREIGN KEY constraint failed` a `SELECT COUNT(*) FROM orders;` vrátil `1`. `UPDATE order_items SET order_id = 999 WHERE id = 1;` skončil stejnou chybou a `order_id` zůstalo `1`. Tipy předem seděly. `[VÝKLAD]` Úklid testovacích dat musí mazat nejdřív položky a až potom objednávku. Pořadí mazání v testu jsem nezkoušel.
* `[VÝKLAD]` Prázdný výsledek dotazu na osiřelé záznamy i `PRAGMA foreign_key_check;` by byl falešně zelený, kdyby se do tabulek nezapsalo nic. Stejná slabina jako u kontroly duplicit (sekce 3). Kontrolu je třeba doplnit o očekávaný počet řádků (např. `SELECT COUNT(*) FROM order_items WHERE order_id = 1;`).
* `[HYPOTÉZA]` Použití `PRAGMA foreign_key_check;` jako auditního kroku po migraci nebo dávkovém importu (kdy bývá kontrola dočasně vypnutá). Nepozorováno, zatím jen obecná úvaha.
* `[POZOROVÁNO]` `PRAGMA foreign_key_check;` osiřelý řádek našel i bez zapnutého `foreign_keys = ON`.
* `[POZOROVÁNO]` Výsledek kontroly se mění podle aktuálních dat, neukládá se.
* `[VÝKLAD]` Kontrola nad prázdnou tabulkou je prázdná, stejně jako nad tisíci platnými řádky. Aby test něco dokazoval, musí ověřit i očekávaný počet řádků.
* `[POZOROVÁNO]` SQLite 3.54.1, jedna relace, dotaz `SELECT 1 AS a WHERE 1 = 0;`: výchozí režim (`.mode` vypsal `qbox ...`) vypsal rámeček jen s hlavičkou `a`, `.mode column` s `.headers on` nevypsal nic a `.mode box` také nic. Tip předem byl jen částečně správný. `[VÝKLAD]` Dřívější formulace „rámečkový režim“ spojovala dva různé režimy, při čtení prázdného výsledku proto uvádím název režimu. Pořadí příkazů (`.headers on` před `.mode box`) jsem neměnil, o příčině rozdílu nic netvrdím.

---

## 8. [Jedna kontrola:](screenshots/Single_Check_Item_Count_and_Orphaned_Records.png) počet položek a osiřelé záznamy

Kontrola vždy vrátí jeden řádek se dvěma čísly. Očekávání (`1` položka, `0` osiřelých) pochází ze vstupu testu: v simulaci vkládám jednu položku pro objednávku 1.

```sql
SELECT
  (SELECT COUNT(*) FROM order_items WHERE order_id = 1) AS order_1_items,
  (SELECT COUNT(*) FROM order_items WHERE order_id NOT IN (SELECT id FROM orders)) AS orphaned_items;
```

| Stav `order_items` | Pozorovaný výsledek | Pass/fail při očekávání `1` a `0` |
| :--- | :--- | :--- |
| prázdná | `0 \| 0` | FAIL (chybí položka) |
| 1 platná položka (`order_id = 1`) | `1 \| 0` | PASS |
| 1 osiřelá položka (`order_id = 999`) | `0 \| 1` | FAIL |

* `[POZOROVÁNO]` `foreign_keys` bylo před pokusem `0`.
* `[POZOROVÁNO]` `SELECT COUNT(*) FROM pragma_foreign_key_check;` se dá zavolat. První spuštění vrátilo `0` bez vypsaného stavu tabulky, takže samotná nula nic nedokazuje. Detekce s osiřelým řádkem je v odrážce níže.
* `[VÝKLAD]` Dotaz s agregací bez `GROUP BY` vrací vždy jeden řádek, takže se „nic“ liší od „v pořádku“.
* `[POZOROVÁNO]` `SELECT typeof(999 NOT IN (1, NULL));` vrátilo `null`: výraz se vyhodnotí jako „neznámo“, ne jako pravda.
* `[POZOROVÁNO]` S osiřelým řádkem `20 | 999 | SKU-ORPHAN` a `foreign_keys = 0` vrátil `SELECT COUNT(*) FROM pragma_foreign_key_check;` hodnotu `1` a `LEFT JOIN` dotaz řádek `20 | 999`.
* `[POZOROVÁNO]` Na dočasných tabulkách (`parents` s hodnotami `1` a `NULL`, `children` s `1` a `999`) našly osiřelý řádek `999` dotazy s `LEFT JOIN` (`1`) i `NOT EXISTS` (`1`), `NOT IN` ne (`0`). Při `NULL` v rodičovském sloupci je `NOT IN` falešně zelený. V `db/schema_fk.sql` k tomu nedojde, protože `orders.id` je `INTEGER PRIMARY KEY`.

---

## 9. Tři alternativní dotazy: `NOT EXISTS`, `/AI` 1, `/AI` 2

Cíl: zjistit, jestli stejná kontrola (počet položek objednávky 1 a počet osiřelých) dává ve stejných stavech stejná čísla, když ji zapíšu čtyřmi způsoby.

Prostředí: SQLite 3.54.1, schéma `db/schema_fk.sql`, v `orders` jen `id = 1`, `foreign_keys = 0` (výchozí, vypsáno jen u AI 1). Soubory: `checks/order_items_integrity.sql` (`NOT EXISTS`), `checks/alt_ai_1.sql` (AI 1), `checks/alt_ai_2.sql` (AI 2). AI 1 jsem spustil vložením textu do terminálu, `NOT EXISTS` a AI 2 přes `.read`.

Stavy: prázdná `order_items`; 1 platná položka (`order_id = 1`); 1 osiřelá položka (`order_id = 999`).

| Stav | `NOT IN` (původní) | `NOT EXISTS` | AI 1 | AI 2 |
| :--- | :--- | :--- | :--- | :--- |
| prázdná | `0 / 0` | `0 / 0` | `0 / 0` | `0 / 0` |
| 1 platná | `1 / 0` | `1 / 0` | `1 / 0` | `1 / 0` |
| 1 osiřelá | `0 / 1` | `0 / 1` | `0 / 1` | `0 / 1` |

(Formát `order_1_items / orphaned_items`.)

* `[POZOROVÁNO]` Všechny čtyři zápisy daly ve všech třech stavech stejná čísla. Moje tipy před spuštěním byly stejné.
* `[POZOROVÁNO]` Oba dotazy od AI byly v těchto třech stavech správné. Teze „AI dotaz bude horší“ se tímto pokusem nepotvrdila.
* `[VÝKLAD]` Past `NOT IN` s `NULL` (sekce 8) se zde neprojevila, protože `orders.id` je `INTEGER PRIMARY KEY` a `NULL` mít nemůže. Shoda ve třech stavech nedokazuje, že jsou dotazy rovnocenné ve všech případech.
* `[VÝKLAD]` Před každým `JOIN` si ověřím, kolik řádků druhé tabulky může odpovídat jednomu řádku první. Při spojení od položky k rodiči přes unikátní klíč se počet řádků nemění, při spojení od rodiče k položkám se řádek rodiče opakuje pro každou položku.

### [`NOT EXISTS`](screenshots/Order_items_integrity_sql.png)

```sql
SELECT
  (SELECT COUNT(*) FROM order_items WHERE order_id = 1) AS order_1_items,
  (SELECT COUNT(*)
     FROM order_items i
    WHERE NOT EXISTS (SELECT 1 FROM orders o WHERE o.id = i.order_id)) AS orphaned_items;
```
* `[POZOROVÁNO]` Na prázdné tabulce vrátil `0 / 0`.
* `[POZOROVÁNO]` Dotaz stejného tvaru s `NOT EXISTS` našel osiřelý řádek i při `NULL` v rodičovském sloupci, `NOT IN` ne (sekce 8, dočasné tabulky: `NOT EXISTS` = 1, `NOT IN` = 0).
* `[HYPOTÉZA]` Dva poddotazy znamenají dva průchody `order_items`. Výkon jsem neměřil, na malých datech to nemá význam (`EXPLAIN QUERY PLAN` jsem nepoužil).

### [AI 1](screenshots/Single_Check_Item_Count_and_Orphaned_Records_AI_SQL_1.png) (`LEFT JOIN` + podmíněné součty) `/AI`

```sql
SELECT
  COALESCE(SUM(CASE WHEN oi.order_id = 1 THEN 1 ELSE 0 END), 0) AS order_1_items,
  COALESCE(SUM(CASE WHEN o.id IS NULL THEN 1 ELSE 0 END), 0) AS orphaned_items
FROM order_items oi
LEFT JOIN orders o ON oi.order_id = o.id;
```
* `[POZOROVÁNO]` Na prázdné tabulce vrátil `0 / 0`.
* `[POZOROVÁNO]` Bez `COALESCE` vrátil dotaz na prázdné `order_items` `NULL | NULL` (v `.mode column` prázdné buňky) a `SELECT typeof(SUM(order_id)) FROM order_items;` vrátilo `null`. `COUNT(*)` na prázdné množině vrací `0`, `SUM` ne.
* `[VÝKLAD]` `COALESCE` je v tomto dotazu potřeba: bez něj by kontrola v prázdném stavu nevrátila čísla.
* `[POZOROVÁNO]` Na dočasných tabulkách bez `PRIMARY KEY` a `UNIQUE` (`parents2` s hodnotami `1`, `1`; `children2` s hodnotou `1`) vrátil prostý `COUNT(*)` bez `JOIN` `1`, `LEFT JOIN` s `COUNT(*)` `2` a `SUM(CASE ...)` nad `LEFT JOIN` (tvar jako v AI 1) také `2`. Moje tipy před spuštěním byly `1`, `1?`, `1`.
* `[POZOROVÁNO]` Zdvojení nastalo proto, že rodičovský klíč nebyl unikátní.
* `[VÝKLAD]` V `db/schema_fk.sql` k tomu dojít nemůže: spojuje se přes `orders.id`, což je `INTEGER PRIMARY KEY`, takže každá položka má nejvýše jednoho rodiče. `UNIQUE` na `order_ref` s tím nesouvisí, protože se přes `order_ref` nespojuje.

### [AI 2](screenshots/Single_Check_Item_Count_and_Orphaned_Records_AI_SQL_2.png) (CTE + podmíněné součty) `/AI`

```sql
WITH item_integrity_flags AS (
  SELECT
    oi.id AS item_id,
    oi.order_id,
    CASE 
      WHEN oi.order_id = 1 THEN 1 
      ELSE 0 
    END AS is_target_order,
    CASE 
      WHEN o.id IS NULL THEN 1 
      ELSE 0 
    END AS is_orphaned
  FROM order_items oi
  LEFT JOIN orders o 
    ON oi.order_id = o.id
),
aggregated_metrics AS (
  SELECT
    SUM(is_target_order) AS raw_order_1_count,
    SUM(is_orphaned) AS raw_orphaned_count
  FROM item_integrity_flags
)
SELECT
  COALESCE(raw_order_1_count, 0) AS order_1_items,
  COALESCE(raw_orphaned_count, 0) AS orphaned_items
FROM aggregated_metrics;
```
* `[POZOROVÁNO]` Přes `.read` vrátil ve třech stavech `0 / 0`, `1 / 0`, `0 / 1`.
* `[VÝKLAD]` Dělá stejnou práci jako AI 1, jen v delším zápisu. Pro tuto úlohu nic nepřidává. Výkonnostní rozdíl jsem neměřil.
* `[VÝKLAD]` AI 2 používá stejný `LEFT JOIN` jako AI 1, proto je pravděpodobně na unikátnosti rodičovského klíče závislá stejně. Přímo jsem ji na tomto případu nezkoušel.

### Rada od AI: `COUNT(DISTINCT ...)` při `JOIN`

* `[POZOROVÁNO]` Na dočasných tabulkách `parents2` (hodnoty `1`, `1`) a `children3` (`id`, `pk`): při 1 položce `plain` = 1, `joined` = 2, `dist_pk` = 1, `dist_id` = 1. Po vložení druhé položky se stejným `pk`: `plain` = 2, `joined` = 4, `dist_pk` = 1, `dist_id` = 2. Skript: `checks/join_fanout_demo.sql`.
* `[VÝKLAD]` Zdvojení se násobí (2 položky × 2 rodiče = 4). `COUNT(DISTINCT c.id)` dává správný počet položek, protože `id` je unikátní identifikátor počítaného řádku. `COUNT(DISTINCT c.pk)` počet skryje, protože `pk` je právě opakující se hodnota.
* `[VÝKLAD]` `COUNT(DISTINCT id)` jen obchází zdvojení způsobené `JOIN`em. Jednodušší je počet položek počítat bez `JOIN` a osiřelé hledat samostatně.
* Tip předem jsem k tomuto pokusu nezapsal.

### Závěr

Pro tuto úlohu jsou všechny čtyři zápisy ve třech testovaných stavech rovnocenné. Liší se tím, na čem závisejí: `NOT IN` na tom, že rodičovský sloupec nemá `NULL` (ověřeno), `LEFT JOIN` (AI 1, AI 2) na unikátním rodičovském klíči (ověřeno u AI 1 tvaru). `NOT EXISTS` se při `NULL` v rodiči neukázal jako slabý a prostý `COUNT(*)` bez `JOIN` se při neunikátním rodiči nezdvojil. V `db/schema_fk.sql` se žádná z těchto slabin neprojeví. Žádnou „doporučenou“ variantu neurčuji.

---

## 10. Transakce (`BEGIN`, `COMMIT`, `ROLLBACK`) a druhé spojení

### [Jedno spojení](screenshots/BEGIN_COMMIT_ROLLBACK.png)

```sql
DELETE FROM order_items;

BEGIN;
INSERT INTO order_items (id, order_id, sku) VALUES (30, 1, 'SKU-TX');
SELECT COUNT(*) AS cnt FROM order_items WHERE order_id = 1;
ROLLBACK;
SELECT COUNT(*) AS cnt FROM order_items WHERE order_id = 1;

BEGIN;
INSERT INTO order_items (id, order_id, sku) VALUES (31, 1, 'SKU-TX2');
COMMIT;
SELECT COUNT(*) AS cnt FROM order_items WHERE order_id = 1;
```

* `[POZOROVÁNO]` Uvnitř transakce `cnt = 1`, po `ROLLBACK` `cnt = 0`, po `COMMIT` `cnt = 1` a stejný výsledek `1` po `.quit` a novém spuštění.
* `[POZOROVÁNO]` Prompt byl mezi `BEGIN` a `COMMIT`/`ROLLBACK` žlutý, jinak zelený. `[VÝKLAD]` Pravděpodobně označuje otevřenou transakci, v dokumentaci jsem to neověřoval.

### Dvě spojení (dvě okna terminálu nad stejným `test.db`)

| Krok | Okno | Příkaz | Pozorovaný výsledek |
| :--- | :--- | :--- | :--- |
| 1 | [1](screenshots/Window_1_COMMIT_ROLLBACK.png) | `DELETE FROM order_items;` `BEGIN;` `INSERT INTO order_items (id, order_id, sku) VALUES (40, 1, 'SKU-W1');` | bez chyby, transakce zůstala otevřená |
| 2 | [2](screenshots/Window_2_COMMIT_ROLLBACK.png) | `SELECT COUNT(*) AS cnt FROM order_items WHERE order_id = 1;` | `0` |
| 3 | 2 | `INSERT INTO order_items (id, order_id, sku) VALUES (41, 1, 'SKU-W2');` | `Error near line 5: database is locked` |
| 4 | 1 | `COMMIT;` | bez chyby |
| 5 | 2 | `SELECT COUNT(*) AS cnt FROM order_items WHERE order_id = 1;` | `1` |
| 6 | 1 | `ROLLBACK;` | `Error near line 8: cannot rollback - no transaction is active` |

Moje tipy před spuštěním: krok 2 `1`, krok 3 chyba „záznam už existuje“, krok 5 `1`, krok 6 chyba. Skutečnost se lišila v krocích 2 a 3 (hodnota `0`, jiná chyba).

```text
Error near line 5: database is locked
```
```text
Error near line 8: cannot rollback - no transaction is active
```

* `[POZOROVÁNO]` Druhé spojení neuvidělo neuložený řádek (`0`), po `COMMIT` ho uvidělo (`1`).
* `[POZOROVÁNO]` Zápis z druhého spojení, zatímco první mělo otevřenou transakci s vloženým řádkem, skončil chybou `database is locked`.
* `[POZOROVÁNO]` `ROLLBACK` po `COMMIT` skončil chybou. Potvrzená data se tímto příkazem vrátit nedají.
* `[VÝKLAD]` `ROLLBACK` vrátí jen to, co proběhlo v téže transakci téhož spojení. Data, která potvrdila testovaná aplikace přes své vlastní spojení, tak neuklidím.
* `[VÝKLAD]` Test, který se hned po volání API dotáže databáze z jiného spojení, může vidět starý stav, pokud aplikace ještě nepotvrdila transakci. Souvisí to s ověřováním stavu po asynchronním zpracování (polling s limitem od analytika, týdny 5–6).
* `[HYPOTÉZA]` Zámek při zápisu ze druhého spojení je chování SQLite v tomto nastavení. Jiné databáze (např. se zámky na úrovni řádků) se mohou chovat jinak. Nezkoušeno.
* `[POZOROVÁNO]` `changes()` na tabulce `t` se třemi řádky: po `DELETE` dvou řádků `2`, po dalším `SELECT changes();` stále `2`, po `DELETE` bez shody `0`, `COUNT(*)` pak `1`. Tipy předem seděly. `[VÝKLAD]` `changes()` hlásí poslední `INSERT`/`UPDATE`/`DELETE` v daném spojení, čtu ho tedy hned po mazání. Python ekvivalent jsem nezkoušel.
* `[OTÁZKA NA ANALYTIKA]` Jak dlouho trvá transakce aplikace a kdy se zapsaná data považují za potvrzená?

---

## 11. Test reprodukovatelnosti (30. 11. 2026)

Postup: smazaný `db/test.db`, nový prázdný `test.db` (`.databases` ukázal cestu k souboru), načtení skriptů ze složky `db/` a spuštění všech souborů z `checks/` přes `.read`.

* `[POZOROVÁNO]` `.read payments.sql` vypsal `2` (skript vkládá dva řádky `ORD-1001` a na konci spouští `COUNT(*)`).
* `[POZOROVÁNO]` `.tables` po načtení `payments.sql`, `payments_unique.sql` a `schema_fk.sql` vypsal `order_items`, `orders`, `payments`, `payments_u`. Tip byl stejný.

| Soubor v `checks/` | Očekáváno podle stavu a hlavičky skriptu | Pozorováno |
| :--- | :--- | :--- |
| `alt_ai_1.sql` | `0 / 0` (prázdná `order_items`) | `0 / 0` |
| `alt_ai_2.sql` | `0 / 0` | `0 / 0` |
| `order_items_integrity.sql` | `0 / 0` | `0 / 0` |
| `null_in_parent_demo.sql` | `not_in` 0, `left_join` 1, `not_exists` 1 | `0`, `1`, `1` |
| `join_fanout_demo.sql` | `plain` 1, `joined` 2, `dist_pk` 1, `dist_id` 1; potom 2, 4, 1, 2 | `1 / 2 / 1 / 1` a `2 / 4 / 1 / 2` |
| `payments_no_duplicate.sql` | `2` (po `payments.sql`) | `2` |

* `[POZOROVÁNO]` Test odhalil nesoulad: `db/payments_autoinc.sql` vytvářel tabulku `payments_u` (s `UNIQUE` a `AUTOINCREMENT`), ale README a `notes.md` ho popisovaly jako tabulku `payments` s `AUTOINCREMENT`. Experiment s `AUTOINCREMENT` (sekce 2) se tedy z repozitáře nedal zopakovat. Skript jsem přepsal na tabulku `payments` s `AUTOINCREMENT`.
* `[POZOROVÁNO]` `payments.sql` a `payments_autoinc.sql` vytvářejí tutéž tabulku `payments`, načítá se jen jeden z nich.
* `[VÝKLAD]` Test reprodukovatelnosti má smysl i u učebního repozitáře: chyba v popisu skriptu zůstala skrytá, dokud jsem databázi nepostavil znovu.
* `[POZOROVÁNO]` Tipy před spuštěním k souborům v `checks/` se shodovaly s výsledky: tři kontroly `0 / 0`, `null_in_parent_demo.sql` `0`, `1`, `1`, `join_fanout_demo.sql` `1 / 2 / 1 / 1` a `2 / 4 / 1 / 2`, `payments_no_duplicate.sql` `2`.
* `[POZOROVÁNO]` Po opravě `payments_autoinc.sql` v čerstvé databázi: `.read payments_autoinc.sql` vypsal `2`, `.tables` jen `payments`, `SELECT * FROM payments;` ukázal `id` 1 a 2, po `DELETE FROM payments;` a dvou `INSERT`ech `id` 3 a 4.

---

## 12. Test jako kód nad databází (Python, `sqlite3`), 2.–4. 12. 2026

### Prostředí
- `[POZOROVÁNO]` Python 3.15.2, pip 26.2.2, domácí PC, VS Code + GitHub Desktop.
- `[POZOROVÁNO]` `sqlite3` v Pythonu hlásí SQLite 3.53.4, CLI hlásilo 3.54.1 (dvě různé verze).
- `[HYPOTÉZA]` Chování `PRAGMA` a zámků se může mezi verzemi lišit, neověřeno.

### Kostra testu (scratch_duplicate.py, necommitováno)
Příprava stavu (`:memory:`, `CREATE TABLE`) → vložení N řádků → dotaz `COUNT(*)` → porovnání s očekáváním ze zadání (`EXPECTED = 1`), parametrizace `inserted` = 0, 1, 2, 3.

### Běh 1: správný dotaz
- Tip předem (původní zápis): „1 skončí PASS“. Úplnější formulace (jen `inserted=1` PASS, ostatní FAIL) je doplněna dodatečně.
- `[POZOROVÁNO]`
```text
vloženo=0 očekáváno=1 skutečně=0 -> FAIL
vloženo=1 očekáváno=1 skutečně=1 -> PASS
vloženo=2 očekáváno=1 skutečně=2 -> FAIL
vloženo=3 očekáváno=1 skutečně=3 -> FAIL
```
- `[VÝKLAD]` Test umí selhat při ztrátě (0) i při duplicitě (2, 3).

### Běh 2: sabotáž pomůcky (`count_by_key` vždy vrací 1)
- Tip předem: 1, 1, 1, 1 (shodoval se s výsledkem).
- `[POZOROVÁNO]`
```text
vloženo=0 očekáváno=1 skutečně=1 -> PASS
vloženo=1 očekáváno=1 skutečně=1 -> PASS
vloženo=2 očekáváno=1 skutečně=1 -> PASS
vloženo=3 očekáváno=1 skutečně=1 -> PASS
```
- `[VÝKLAD]` Výsledek testu závisí nejen na datech v databázi a finálním porovnání, ale i na správnosti samotného kontrolního dotazu a pomocného kódu. Pokud je testovací dotaz napsaný špatně (například vrací napevno 1), test je falešně zelený (PASS). Tuto chybu odhalily až negativní scénáře (0, 2, 3), u kterých předem vím, že mají skončit FAIL. Kdybych testoval jen `inserted=1`, sabotáž bych nepoznal.

### Kolegův test (expected z databáze)
- `[VÝKLAD]` `expected` i `actual` ze stejného dotazu → test neselže pro žádné `inserted`, neověřuje nic (falešně zelený). Očekávání musí pocházet ze vstupu nebo specifikace.
- `[OTÁZKA NA ANALYTIKA]` Je `EXPECTED = 1` správně i pro opakované `POST`? (navazuje na `order_ref`, sekce 5)

### `execute` vs. `executescript` (scratch_load.py, necommitováno)
- Tip A předem: „cnt 2“. Skript nic takového nevypíše (chyběl `print`) a tip nepředpověděl chybu, která přišla.
- `[POZOROVÁNO]` `conn.execute(sql)` nad celým `db/payments.sql`:
```text
sqlite3.ProgrammingError: You can only execute one statement at a time.
```
- Tip B předem: 2.
- `[POZOROVÁNO]` `conn.executescript(sql)` + `SELECT COUNT(*) FROM payments`:
```text
2
hotovo
```
- `[VÝKLAD]` `execute` odmítl celý skript s více příkazy (nespustil první a nezahodil zbytek). `executescript` proběhl a `payments.sql` vložil dva řádky.
- Nezjištěno: zda se to chová stejně v jiných verzích Pythonu (mám jen 3.15.2).
- `[POZOROVÁNO]` `payments.sql` obsahuje schéma, dva `INSERT`y i kontrolní `SELECT`, takže po jeho načtení jsou v tabulce vždy 2 řádky a případ `inserted=0` nejde vyrobit. Proto vzniklo samostatné schéma `db/payments_schema.sql` (viz níže).

### Měřidlo ze souboru (scratch_run.py, necommitováno)
Schéma jako string v kódu, `INSERT` v cyklu, měření dotazem načteným z `checks/payments_no_duplicate.sql`, porovnání s `EXPECTED = 1`.

**Chyby při psaní (kopírováno z terminálu):**
- `[POZOROVÁNO]` `NameError: name 'count_by_key' is not defined`. Funkce existovala jen v jiném souboru.
- `[POZOROVÁNO]` `UnboundLocalError: cannot access local variable 'actual' where it is not associated with a value`.
- `[VÝKLAD]` Příčina: `actual = ...` a `conn.close()` byly odsazené uvnitř smyčky `for`. Pro `inserted=0` smyčka neběží a `actual` nevznikne. Pravidlo: `INSERT` patří do smyčky, měření ne.

**Běh 3: správný dotaz z `checks/`**
- Tip předem: 4 řádky, PASS jen `inserted=1`.
- `[POZOROVÁNO]`
```text
vloženo=0 očekáváno=1 skutečně=0 -> FAIL
vloženo=1 očekáváno=1 skutečně=1 -> PASS
vloženo=2 očekáváno=1 skutečně=2 -> FAIL
vloženo=3 očekáváno=1 skutečně=3 -> FAIL
```

**Běh 4: sabotáž vstupu (`INSERT` s `'ORD-1002'`, měřidlo hledá `'ORD-1001'`)**
- Tip předem: 0 FAIL, 1 FAIL, 2 FAIL, 3 FAIL. Původní tip před kvízem byl „stejný výstup“, opravil jsem ho po úvaze nad `checks/`.
- `[POZOROVÁNO]`
```text
vloženo=0 očekáváno=1 skutečně=0 -> FAIL
vloženo=1 očekáváno=1 skutečně=0 -> FAIL
vloženo=2 očekáváno=1 skutečně=0 -> FAIL
vloženo=3 očekáváno=1 skutečně=0 -> FAIL
```
- `[VÝKLAD]` Všechny čtyři případy jsou červené, i `inserted=1`. Případy 2 a 3 jsou červené ze špatného důvodu: `skutečně=0` vypadá jako ztracený zápis, ale příčinou je překlep v testu. Červený test bez štítku může být regrese, nebo chyba testu, z výstupu se to nepozná.
- `[POZOROVÁNO]` Po návratu na `'ORD-1001'` se vrátil výstup jako u běhu 3 (4 řádky, PASS jen `inserted=1`).

### Běh 5: sabotáž souboru v `checks/` (`'ORD-1001'` → `'ORD-9999'`), 4. 12. 2026
- Cíl: dokázat, že test používá obsah souboru `checks/payments_no_duplicate.sql`.
- Tip předem: 0 FAIL, 1 FAIL, 2 FAIL, 3 FAIL.
- `[POZOROVÁNO]`
```text
vloženo=0 očekáváno=1 skutečně=0 -> FAIL
vloženo=1 očekáváno=1 skutečně=0 -> FAIL
vloženo=2 očekáváno=1 skutečně=0 -> FAIL
vloženo=3 očekáváno=1 skutečně=0 -> FAIL
```
- `[POZOROVÁNO]` Po vrácení souboru: `git diff checks/payments_no_duplicate.sql` bez výstupu (soubor je jako původní). Výstup `scratch_run.py` po návratu odpovídá běhu 3.
- `[VÝKLAD]` Změna obsahu souboru změnila výsledek, takže skript dotaz ze souboru opravdu používá. Přejmenování souboru by dokázalo jen to, že se čte, ne že se výsledek použije.

### Schéma do souboru
- `[POZOROVÁNO]` `db/payments_schema.sql` (241 B, 4. 12. 2026) obsahuje jen `DROP TABLE IF EXISTS` a `CREATE TABLE payments`, bez dat a bez `SELECT`. `payments.sql` zůstal beze změny.
- `[POZOROVÁNO]` `git status`: soubor je *Untracked* (`.gitignore` ho neignoruje, obsahuje jen `*.db` a `scratch_*.py`), mezi změnami není žádný `scratch_*.py`.

### Běh 6: dvě objednávky (scratch_two.py, necommitováno)
- Vstup: `ORD-1001` ×1, `ORD-1002` ×2. Schéma načteno ze souboru `db/payments_schema.sql`. Měřidlo hledá jen `'ORD-1001'`.
- Tip předem: stav `ORD-1001, 1` a `ORD-1002, 2`, k tomu verdikty `ORD-1001 PASS` a `ORD-1002 FAIL`. Tip tak míchal stav tabulky s verdiktem. Skript vypíše jeden verdikt za měřidlo, ne za každou objednávku.
- `[POZOROVÁNO]`
```text
stav tabulky: [('ORD-1001', 1), ('ORD-1002', 2)]
očekáváno=1 skutečně=1 -> PASS
```
- `[VÝKLAD]` Měřidlo je zelené, přestože `ORD-1002` je v tabulce dvakrát. Tvrzení „test hlídá duplicity“ proto neplatí obecně. Přesnější je „test hlídá počet záznamů pro jeden zadaný klíč“.

### Úvahy k dalšímu kroku
- `[VÝKLAD]` Zelený test znamená jen to, že prošla konkrétní kontrola, ne že je databáze v pořádku.
- Hypotéza o agregačním měřidle (druhé číslo kvůli prázdné tabulce) je vyzkoušena v sekci 13.

### Otevřené
- Čistý test měřidla vznikl v sekci 14 (`tests/test_payments_no_duplicate_all.py`).

### Plánováno
- Parametrizace klíče (`:order_ref`) v `checks/payments_no_duplicate.sql`, v Pythonu přes slovník parametrů (nezkoušeno).

---

## 13. Měřidlo přes celou tabulku (`checks/payments_no_duplicate_all.sql`), 5. 12. 2026

Měřidlo vrací vždy jeden řádek se dvěma čísly: `pocet_klicu` (kolik různých `order_ref` je v tabulce) a `pocet_duplicit` (kolik z nich je víc než jednou). `COALESCE` kolem `SUM` hlídá prázdnou tabulku (sekce 8). Soudce je v Pythonu (`scratch_all.py`, necommitováno): porovná `pocet_klicu` s očekáváním **zapsaným ručně ze zadání** a `pocet_duplicit` s `0`.

### Běh 7a: první verze soudce (špatné očekávání)
- Tip předem (čtyři stavy, osm čísel): `0/0`, `1/0`, `2/1`, `1/1`.
- `[POZOROVÁNO]` Všech osm čísel sedělo (měřidlo, tedy SQL, bylo správně).
- `[POZOROVÁNO]` Soudce počítal `ocekavane_klice = len(orders)`, tedy počet vložených **řádků**. Případ 3 vyšel `klíče očekáváno=3, skutečně=2` a případ 4 `očekáváno=3, skutečně=1`, oba FAIL.
- `[VÝKLAD]` Očekávání má být počet **objednávek** ze zadání (2 a 1), takže oba případy byly červené podruhé ze špatného důvodu. Příčina: zadání bylo nejednoznačné („počet objednávek, které jsi vložil“ šlo vyložit i jako počet řádků). Zadání od mentora i od AI se kontroluje stejně jako kód.
- `[VÝKLAD]` Očekávání spočítané z `len(orders)` by u ztraceného zápisu (vloženo 0) vyšlo `0` a test by byl falešně zelený.

### Běh 7b: soudce s ručně zapsaným očekáváním, pět případů ([výstup](screenshots/Run7b_scratch_all.png))
- Případy: `(název, vložené objednávky, ocekavane_klice)`, nově pátý `("ztracený zápis", [], 1)`. Verdikt je rozdělený na dvě podmínky (klíče, duplicity).
- Můj tip před spuštěním:

| Případ | Klíče | Duplicity |
| --- | --- | --- |
| prázdná | OK | OK |
| ORD-1001 x1 | OK | OK |
| ORD-1001 x1 + ORD-1002 x2 | OK | FAIL |
| ORD-1001 x3 | OK | FAIL |
| ztracený zápis | FAIL | OK |

- `[POZOROVÁNO]`
```text
Případ: prázdná | stav tabulky: []
  -> klíče: očekáváno=0, skutečně=0 [OK] | duplicity: očekáváno=0, skutečně=0 [OK]
Případ: ORD-1001 x1 | stav tabulky: [('ORD-1001', 1)]
  -> klíče: očekáváno=1, skutečně=1 [OK] | duplicity: očekáváno=0, skutečně=0 [OK]
Případ: ORD-1001 x1 + ORD-1002 x2 | stav tabulky: [('ORD-1001', 1), ('ORD-1002', 2)]
  -> klíče: očekáváno=2, skutečně=2 [OK] | duplicity: očekáváno=0, skutečně=1 [FAIL]
Případ: ORD-1001 x3 | stav tabulky: [('ORD-1001', 3)]
  -> klíče: očekáváno=1, skutečně=1 [OK] | duplicity: očekáváno=0, skutečně=1 [FAIL]
Případ: ztracený zápis | stav tabulky: []
  -> klíče: očekáváno=1, skutečně=0 [FAIL] | duplicity: očekáváno=0, skutečně=0 [OK]
```
- `[POZOROVÁNO]` Výstup odpovídá mému tipu ve všech pěti případech.

`/AI` Vyhodnocení po běhu (tabulka vznikla s pomocí AI **po** spuštění, není to tip předem):

| Případ | Reálně vloženo | `ocekavane_klice` | Klíče | Duplicity | Co selže |
| :--- | :--- | :---: | :---: | :---: | :--- |
| 1. prázdná | `[]` (0 klíčů, 0 duplicit) | `0` | OK (`0 == 0`) | OK (`0 == 0`) | nic |
| 2. `ORD-1001 x1` | `["ORD-1001"]` (1 klíč, 0 duplicit) | `1` | OK (`1 == 1`) | OK (`0 == 0`) | nic |
| 3. `ORD-1001 x1 + ORD-1002 x2` | `["ORD-1001", "ORD-1002", "ORD-1002"]` (2 klíče, 1 duplicita) | `2` | OK (`2 == 2`) | FAIL (`1 != 0`) | duplicity |
| 4. `ORD-1001 x3` | `["ORD-1001", "ORD-1001", "ORD-1001"]` (1 klíč, 1 duplicita) | `1` | OK (`1 == 1`) | FAIL (`1 != 0`) | duplicity |
| 5. ztracený zápis | `[]` (0 klíčů, 0 duplicit) | `1` | FAIL (`0 != 1`) | OK (`0 == 0`) | klíče |

- `[VÝKLAD]` Každá chyba zčervená na své podmínce: duplicita na `duplicity`, ztracený zápis na `klíče`. Sám by žádný ze dvou sloupců nestačil (`pocet_duplicit` je u ztraceného zápisu `0`, jako v sekci 3, dotaz 4).
- `[VÝKLAD]` FAIL u případů 3 a 4 je očekávaný: simulujeme vadu a kontrola ji má najít.

### Běh 7c: sabotáž, odstranění `COALESCE` ([výstup](screenshots/Run7c_sabotage.png))
- Můj tip před sabotáží: změní se prázdná tabulka (případy 1 a 5), `SUM` vrátí `NULL`, v Pythonu `None`, a podmínka `None == 0` selže.
- `[POZOROVÁNO]` U případů 1 a 5 `duplicity: očekáváno=0, skutečně=None [FAIL]`, ostatní řádky beze změny.
- `[VÝKLAD]` Případ 5 byl červený už kvůli klíčům, takže `COALESCE` jednoznačně prokazuje jen případ 1 (`prázdná`, který byl předtím zelený).
- `[VÝKLAD]` Soudce ve tvaru `not duplicity` by `None` přijal jako úspěch. Ověřeno jen na úrovni Pythonu: `print(None == 0, not None, 0 == 0, not 0)` vypsalo `False True True True`. Sabotáž samotného soudce v testu jsem neprovedl. Přísné `==` chybějící `COALESCE` odhalilo (sekce 14).
- `[POZOROVÁNO]` Po sabotáži jsem soubor vrátil. `git diff` to u této sabotáže **nedokazuje**, protože soubor byl v té chvíli untracked. Důkazem je jen obsah souboru odeslaný ke kontrole. Od commitu platí `git diff` jako kontrola vrácení.

### Co je `/AI`
- `/AI` Tabulka vyhodnocení v běhu 7b vznikla s pomocí AI po spuštění. Můj tip před spuštěním je tabulka výše.
- `/AI` Skript `scratch_all.py` (úprava po mé opravě zadání) vznikl s pomocí AI. Ověřeno: spuštěním pěti případů proti očekávání zapsanému ručně a sabotáží `COALESCE` (běh 7c). Případ „ztracený zápis“ hlídá, že očekávání nevzniklo z `len(orders)`.

### Limity měřidla
- `[VÝKLAD]` `pocet_duplicit` počítá klíče s víc než jedním výskytem, ne přebytečné řádky (`ORD-1001` ×3 dává `1`, ne `2`).
- `[OTÁZKA NA ANALYTIKA]` Jsou duplicitní klíče vždy chyba, nebo se pro některé typy plateb opakování `order_ref` povoluje?

---

## 14. Test měřidla v pytestu (`tests/test_payments_no_duplicate_all.py`), 5. 12. 2026

Cíl: stejné měřidlo jako v sekci 13, ale testované samo. Test vloží známý stav, spustí `checks/payments_no_duplicate_all.sql` a porovná obě čísla s očekáváním **zapsaným ručně**. Zelená zde znamená „měřidlo vidí, co má“, ne „v databázi nejsou duplicity“. Proto je u duplicitních scénářů očekávání `pocet_duplicit = 1` (v `scratch_all.py` bylo `0` a FAIL znamenal nalezenou vadu).

### Prostředí
- `[POZOROVÁNO]` `python -m pytest --version` před instalací:
```text
C:\Users\radim\AppData\Local\Programs\Python\Python315\python.exe: No module named pytest
```
- `[POZOROVÁNO]` Po `python -m pip install pytest` a `python -m pytest --version`: `pytest 9.2.0` ([výstup](screenshots/Pytest_module_install.png)). V hlavičce běhu: Python 3.15.2, pytest-9.2.0, pluggy-1.7.0.
- Spouští se `python -m pytest tests -v` z kořene repozitáře. Od sekce 15 běží test i z jiných složek, mění se jen cesta k testům (viz běh 9c).

### Scénáře (očekávání zapsaná ručně ze zadání)

| Scénář | Data v tabulce | pocet_klicu | pocet_duplicit |
| --- | --- | --- | --- |
| prazdna_tabulka | nic | 0 | 0 |
| jedna_objednavka | ORD-1001 x1 | 1 | 0 |
| dve_ruzne_objednavky | ORD-1001 x1, ORD-1002 x1 | 2 | 0 |
| duplicita_u_druhe | ORD-1001 x1, ORD-1002 x2 | 2 | 1 |
| triplicita_stejne | ORD-1001 x3 | 1 | 1 |

### Běh 8a: správné měřidlo
- Tip předem: 5× PASSED, souhrn `5 passed`.
- `[POZOROVÁNO]` ([výstup](screenshots/Run8a_pytest_green.png))
```text
collected 5 items
tests/test_payments_no_duplicate_all.py::test_meridlo[prazdna_tabulka] PASSED
tests/test_payments_no_duplicate_all.py::test_meridlo[jedna_objednavka] PASSED
tests/test_payments_no_duplicate_all.py::test_meridlo[dve_ruzne_objednavky] PASSED
tests/test_payments_no_duplicate_all.py::test_meridlo[duplicita_u_druhe] PASSED
tests/test_payments_no_duplicate_all.py::test_meridlo[triplicita_stejne] PASSED
5 passed in 0.16s
```

### Běh 8b: sabotáž měřidla (`pocet > 1` → `pocet > 5`)
- Tip předem: zčervenají jen `duplicita_u_druhe` a `triplicita_stejne`, první tři zůstanou zelené.
- `[POZOROVÁNO]` ([výstup](screenshots/Run8b_pytest_sabotage.png))
```text
FAILED tests/test_payments_no_duplicate_all.py::test_meridlo[duplicita_u_druhe] - AssertionError: Scénář 'duplicita_u_druhe': očekáváno 1 duplicit, ale měřidlo vrátilo 0
FAILED tests/test_payments_no_duplicate_all.py::test_meridlo[triplicita_stejne] - AssertionError: Scénář 'triplicita_stejne': očekáváno 1 duplicit, ale měřidlo vrátilo 0
2 failed, 3 passed in 0.17s
```
- `[POZOROVÁNO]` Selhal vždy až druhý `assert` (duplicity). První (klíče) prošel, protože `pocet_klicu` na podmínce `pocet > 5` nezávisí. Hláška proto ukazuje přesně, kterou část měřidla sabotáž rozbila.
- `[VÝKLAD]` Tři ze tří zelených scénářů sabotáž nepoznají. Test s jen scénáři 1 až 3 by zůstal zelený i s rozbitým měřidlem. Duplicitní scénáře jsou jediné, co dokazuje, že měřidlo duplicity vidí.
- `[POZOROVÁNO]` po vrácení souboru: výstup git diff checks/payments_no_duplicate_all.sql (prázdný) a python -m pytest tests -v (5 passed)

### Co sabotáž neprokáže
- `[VÝKLAD]` Sabotáž dokazuje, že test umí selhat. Neříká, odkud se vzala očekávaná čísla. To se ověřuje čtením kódu: v `SCENARIOS` musí být čísla zapsaná ručně, ne `len(...)` ani `set(...)` nad `orders`.
- `[POZOROVÁNO]` 21. 12. 2026: `git diff` ukázal jedinou změnu v `checks/payments_no_duplicate_all.sql`. `python -m pytest tests -v`: `1 failed, 5 passed`, červený jen `test_meridlo[prazdna_tabulka]`, hláška `očekáváno 0 duplicit, ale měřidlo vrátilo None`. Po `git checkout --` `6 passed`. `[VÝKLAD]` `COALESCE` je v měřidle potřeba, bez něj prázdná tabulka vrátí `NULL`.

### Běh 8c: sabotáž, odstranění `COALESCE` (21. 12. 2026)
- Tip předem: `1 failed, 5 passed`, červený jen `prazdna_tabulka`.
- `[POZOROVÁNO]` Jediná změna v SQL byla v řádku `COALESCE(SUM(...), 0)` → `SUM(...)` (ve výpisu `git diff` byly navíc rozdělané úpravy `notes.md`). `python -m pytest tests -v`: `1 failed, 5 passed`, červený jen `test_meridlo[prazdna_tabulka]`, hláška `očekáváno 0 duplicit, ale měřidlo vrátilo None`. Po `git checkout --` `6 passed`. `[VÝKLAD]` `COALESCE` je v měřidle potřeba, bez něj prázdná tabulka vrátí `NULL`.

### Co je `/AI`
- `/AI` Kostra testu (import, `parametrize`, struktura `test_meridlo`) vznikla v konverzaci s AI. Scénáře a očekávaná čísla jsem napsal sám před spuštěním a ověřil sabotáží (běh 8b).

---

## 15. Cesty v testu odvozené od umístění souboru, 6. 12. 2026

Cíl: test v `tests/test_payments_no_duplicate_all.py` má běžet z libovolné složky, ne jen z kořene repozitáře.

### Běh 9a: původní stav, `python -m pytest tests -v` ze složky `tests/`
- Tip předem (z poznámek, do vlákna vložen až dodatečně): spadne na chybu, že nenalezl SCHEMA a CHECK.
- `[POZOROVÁNO]`
```text
collected 0 items
ERROR: file or directory not found: tests
```
- `[VÝKLAD]` Příkaz s `tests` hledal podsložku `tests/tests`, která neexistuje. Pytest skončil dřív, než se soubor načetl, takže tip `FileNotFoundError` tímto během ověřen nebyl. Příčinou bylo nešťastné zadání mentora.

### Běh 9b: správný příkaz ze složky `tests/`
- Tip předem: test se spustí, ale nenajde cestu ke schématu.
- `[POZOROVÁNO]`
```text
collected 0 items / 1 error
FileNotFoundError: [Errno 2] No such file or directory: 'db/payments_schema.sql'
```
- `[VÝKLAD]` Soubor se četl na úrovni modulu (`open(...)` při importu), proto selhal sběr, ne jeden scénář. Cesta byla relativní k aktuální složce.

### Oprava
- Kořen odvozen z umístění souboru: `ROOT = Path(__file__).resolve().parents[1]`, cesty skládány operátorem `/`, obsah čten přes `.read_text(encoding="utf-8")` uvnitř testu (soubor se zavře sám).
- `[VÝKLAD]` Čtení uvnitř testu znamená, že se oba soubory čtou při každém scénáři znovu. Pro pět scénářů nevadí.

### Běh 9c: po opravě, tři složky
- Tip předem: nezapsán.
- `[POZOROVÁNO]`

| Složka | Příkaz | Výsledek |
| --- | --- | --- |
| `tests/` | `python -m pytest -v` | 5 passed in 0.10s |
| kořen | `python -m pytest tests -v` | 5 passed in 0.07s |
| `GitHub` (nadřazená) | `python -m pytest sql-integrity-testing/tests -v` | 5 passed in 0.08s |

### Běh 9d: sabotáž, přejmenování `db/payments_schema.sql`
- Tip předem (z poznámek, do vlákna vložen až dodatečně): test spadne na chybu, že nenalezne `payments_schema.sql`. Řádek a souhrn jsem netipoval.
- `[POZOROVÁNO]`
```text
collected 5 items
FAILED ×5  (test_meridlo[...] - FileNotFoundError: [Errno 2] No such file or directory: '...\\sql-integrity-testing\\db\\payments_schema.sql')
5 failed in 0.32s
```
- `[VÝKLAD]` Pět červených řádků má jednu příčinu (chybějící soubor), ne pět vad. Chyba infrastruktury a vada měřidla se z počtu `FAILED` nerozliší, jen z hlášky.
- `[POZOROVÁNO]` Po vrácení souboru: `5 passed in 0.06s`; `git status` bez smazaného či nového souboru v `db/`.

### Co je `/AI`
- `/AI` Zadání úlohy a nápovědy k `pathlib` vznikly v konverzaci s AI. Odvození `parents[1]` jsem napsal sám a ověřil spuštěním ze tří složek.

---

## 16. Hlídače v testu měřidla (`tests/test_payments_no_duplicate_all.py`), 7.–8. 12. 2026

Cíl: najít, kdy test měřidla zůstane zelený, i když nic neověřil, a přidat hlídače, které takový stav zčervenají.

### Slabiny před opravou (sabotáže A, B, C)

**A: `SCENARIOS = []`**
- Tip předem: první verze „exit code 5“ (chybný), druhá verze `collected 1 item`, `1 skipped`, exit code 0.
- `[POZOROVÁNO]` `test_meridlo[NOTSET] SKIPPED (got empty parameter set ...)`, `1 skipped in 0.22s`, `echo $LASTEXITCODE` = `0`.
- `[VÝKLAD]` Prázdný `SCENARIOS` dá zelený příkaz bez jediného `assert`. V CI by to prošlo, jedinou stopou je slovo `skipped`.

**B: měřidlo vrací víc řádků (`SELECT order_ref, COUNT(*) FROM payments GROUP BY order_ref`)**
- Tip předem: 1× `TypeError` na prázdné tabulce a 4× `AssertionError` (`'ORD-1001' == 1`).
- `[POZOROVÁNO]` `5 failed in 0.29s`, přesně takto rozdělené.
- `[POZOROVÁNO]` V této konfiguraci SQLite bez `ORDER BY` vrátil jako první řádek vždy `ORD-1001`. Pořadí SQL nezaručuje.

**C: měřidlo vrací dvě čísla ve víc řádcích (`SELECT 1, COUNT(*) - 1 FROM payments GROUP BY order_ref`)**
- Tip předem: projde jen `jedna_objednavka`.
- `[POZOROVÁNO]` `4 failed, 1 passed in 0.18s`, prošla právě `jedna_objednavka`. `triplicita_stejne` spadla až na druhém assertu (`2 == 1`).
- `[VÝKLAD]` Falešně zelený v malém: `fetchone()` čte jen první řádek, takže jedna chybná struktura výsledku prošla. Ostatní scénáře ji odhalily jen shodou čísel, ne tím, že by test hlídal počet řádků.

### Opravy kódu
- `[OPRAVA 1]` Strážce `test_scenarios_strazce`: ověří `len(SCENARIOS) > 0` a že aspoň 2 scénáře mají očekávanou duplicitu (`s[3] > 0`).
- `[VÝKLAD]` Strážce hlídá počet scénářů s duplicitou, ne jejich tvar. Původní hláška slibovala „různé tvary vady“, kód to nehlídal. Hlášku jsem 8. 12. upravil, aby odpovídala podmínce.
- `[POZOROVÁNO]` Nový text hlášky se potvrdil při sabotáži A4 (viz níže): `SCENARIOS musí obsahovat alespoň 2 duplicitní scénáře, nalezeno: ['duplicita_u_druhe']`.
- `[OPRAVA 2]` `fetchone()` nahrazeno `fetchall()` a `assert len(rows) == 1` před rozbalením. Hláška uvádí název scénáře, počet řádků a první řádek.
- `[POZOROVÁNO]` Soubor se čte uvnitř `try`/`finally`, spojení se zavře i po výjimce.

### Sabotáže po opravě
Tipy předem se ve všech čtyřech případech shodovaly s výsledkem, včetně toho, který scénář padá na kterém assertu.

| Sabotáž | Souhrn | Exit code | Co se stalo |
| --- | --- | --- | --- |
| A2: `SCENARIOS = []` | `1 failed, 1 skipped in 0.24s` | 1 | strážce spadl, parametrizovaný test zůstal `SKIPPED` ([výstup](screenshots/Sabotage_A2.png), opakováno po přejmenování funkce, první běh 7. 12.: `0.17s`) |
| A3: jen 3 čisté scénáře | `1 failed, 3 passed in 0.15s` | 1 | strážce prošel první podmínkou, spadl na `len(duplicitni) >= 2` (`nalezeno: []`), běh se starým textem hlášky |
| B2: měřidlo vrací víc řádků | `5 failed, 1 passed in 0.21s` | 1 | `prazdna_tabulka`: 0 řádků (už ne `TypeError`), scénáře se 2 klíči: 2 řádky, scénáře s 1 klíčem: `'ORD-1001' == 1` |
| C2: `SELECT 1, COUNT(*) - 1 ...` | `4 failed, 2 passed in 0.19s` | 1 | prošel strážce a `jedna_objednavka` (výsledek `(1, 0)` je pro ni správný), ostatní padají na počtu řádků nebo na `2 == 1` |

- `[POZOROVÁNO]` Po sabotážích: `git diff checks/payments_no_duplicate_all.sql` prázdný (po C2), `git diff` prázdný (po A3). U B2 jsem `git diff` samostatně nespustil, důkazem je prázdný diff po C2 a zelený běh.
- `[POZOROVÁNO]` `git log --oneline -- tests/test_payments_no_duplicate_all.py` ukazuje commit `2aab3ca` („Přidání hlídače“).
- `[VÝKLAD]` Prázdný `git diff` po A3 návrat dokazuje: strážce v běhu A3 běžel, takže ho soubor obsahoval. Po návratu byl diff prázdný, takže ho obsahoval i index (commitnutá verze). Čas commitu z logu nepoznám a nepotřebuji ho.
- `[POZOROVÁNO]` Zelený běh po úklidu a přejmenování funkce: `6 passed in 0.06s`, `echo $LASTEXITCODE` = `0` ([výstup](screenshots/Run16_green_final.png)).
- `[VÝKLAD]` Hlášky nyní rozlišují tři příčiny: 0 řádků, víc řádků, špatné hodnoty. Před opravou to bylo `TypeError` nebo nic.
- `[POZOROVÁNO]` Sabotáž A4 (v `SCENARIOS` smazán `triplicita_stejne`, zbyl jediný duplicitní scénář), 9. 12.: `1 failed, 4 passed in 0.41s`, exit code `1`. Strážce spadl s novou hláškou `SCENARIOS musí obsahovat alespoň 2 duplicitní scénáře, nalezeno: ['duplicita_u_druhe']`. Tip předem seděl na výsledek i hlášku, jen jsem špatně napsal počet (psal jsem „5 testů `test_meridlo`“, ve skutečnosti 4 scénáře a strážce). [výstup](screenshots/Sabotage_A4.png)
- `[POZOROVÁNO]` Sabotáž D (`pocet > 5` v `checks/payments_no_duplicate_all.sql`), 9. 12.: `2 failed, 4 passed in 0.20s`, exit code `1`. Strážce prošel, spadly `duplicita_u_druhe` a `triplicita_stejne` na `očekáváno 1 duplicit, ale měřidlo vrátilo 0`. Tip předem seděl.
- `[POZOROVÁNO]` Po obou sabotážích `git checkout -- <soubor>` a prázdný `git diff`.
- `[POZOROVÁNO]` Zelený běh po návratu (`6 passed`, exit code `0`) po těchto dvou sabotážích.

### Kvíz: strážce a stejný tvar vady (tip, neověřeno během)
- `[VÝKLAD]` Scénáře `ORD-1001` ×3 a `ORD-1002` ×3 bez `duplicita_u_druhe` by strážcem prošly, protože hlídá jen počet.
- `[HYPOTÉZA]` Bez smíšeného scénáře (čistý klíč vedle duplicitního) by test nemusel odhalit chybu, která se projeví jen při více klíčích s různými počty.
- Nápad (nezkoušeno): změnit měřidlo tak, aby selhalo jen na smíšeném scénáři, např. počítat duplicity jen pro `ORD-1001`.

### Závěrečné principy
- `[VÝKLAD]` Zelený test znamená jen to, že nic nespadlo. Projde i prázdný `SKIPPED`, čtení jen prvního řádku nebo sada bez negativních scénářů.
- `[VÝKLAD]` Sabotáž dokazuje, že test umí selhat. Neříká, že jsou očekávání správně, to se ověřuje čtením kódu a zdrojem v zadání.
- `[VÝKLAD]` Hlídače je třeba sabotovat samostatně: každá jeho podmínka musí mít vlastní pokus, který ji zčervená (A2 a A3).
- `[VÝKLAD]` Text hlášky se ověřuje proti kódu podmínky. Hláška „různé tvary vady“ slibovala víc, než kód hlídal.

### Co je `/AI`
- Samotný kód vznikl s pomocí AI a upravil jsem ho podle sabotáží.
- `try`/`finally` a proměnná `prvni_radek` jsou můj nápad. Návrh obou oprav (strážce, `fetchall` s kontrolou počtu řádků) je můj, ověřený sabotážemi A2 až C2.
- `/AI` Self-review a kontrola souladu hlášky s kódem vznikly v konverzaci s AI. Odpovědi v tabulce jsem ověřil čtením kódu.

### Self-review: osm bodů checklistu (8. 12. 2026)
Na řádky neodkazuji, po každé úpravě se rozejdou. Odkazuji na funkce a asserty.

| # | Bod checklistu | Stav | Zdůvodnění a důkaz |
|---|---|---|---|
| 1 | Umí test selhat (sabotáž)? | ano | Strážce (A2, A3, A4), `len(rows) == 1` (B2, C2) a hodnoty klíče a duplicity (B2, C2, D) zčervenaly, exit code 1. Hranici strážce (jediný duplicitní scénář) ověřila sabotáž A4. |
| 2 | Pochází očekávání ze vstupu nebo specifikace, ne z pozorovaného výstupu? | ano | Čísla v `SCENARIOS` jsou zapsaná ručně, ne počítaná z `orders` ani z dotazu (ověřeno čtením kódu, žádné `len()` ani `set()`). Zdrojem je definice měřidla ze sekce 13, ne specifikace API (`[OTÁZKA NA ANALYTIKA]` ze sekce 13). |
| 3 | Není „prázdný výsledek“ považován za úspěch? | ano | Strážce nepustí prázdný `SCENARIOS`, `len(rows) == 1` zachytí 0 řádků, `COALESCE` v měřidle řeší prázdnou tabulku. Ověřeno A2, B2 a (u `COALESCE`) během 7c. |
| 4 | Je ošetřen `NULL`, `JOIN` a zdvojení řádků? | částečně | `NULL`: `COALESCE` je v měřidle, jeho sabotáž v pytestu proběhla 21. 12. (sekce 14: červený `prazdna_tabulka`). `order_ref` je `NOT NULL`, `NULL` klíč test nezkouší. `JOIN` měřidlo nemá, zdvojení řádků se týká jen kontrol ze sekce 9. |
| 5 | Není tam tichá zkratka (`OR IGNORE`, pevný `sleep`)? | ano | Žádné `OR IGNORE`, `sleep` ani spolknutá výjimka. Spojení se zavírá ve `finally`. |
| 6 | Maže se jen vlastní testovací data? | netýká se | Každý scénář běží v oddělené `:memory:` databázi, nic se nemaže. |
| 7 | Je vypsaný stav před spuštěním? | ne | Při úspěchu pytest vypíše jen ID scénáře. Vstupy (`nazev`, `orders`) a první řádek se zobrazí až při selhání. |
| 8 | Jsou to kopie, ne přepisy (cesty, názvy, aliasy)? | částečně | Cesty vychází z `ROOT` (ověřeno ze tří složek, běh 9c), dotaz není přepsán do Pythonu. Sloupce se čtou pozičně (`klice, duplicity = rows[0]`), takže aliasy `pocet_klicu` a `pocet_duplicit` test nehlídá. `[HYPOTÉZA]` prohozené sloupce by test odhalil jen tam, kde se hodnoty liší. |

---

## 17. Refaktoring: čtení SQL souborů jednou (`@pytest.fixture(scope="module")`), 10.–11. 12. 2026

Cíl: `db/payments_schema.sql` a `checks/payments_no_duplicate_all.sql` se čtou jednou za modul, ne při každém scénáři. Fixture se nevyhodnocuje při importu, takže chybějící soubor už nezablokuje sběr (rozdíl proti běhu 9b).

### Co se změnilo
- Záměr: fixture `sql_soubory()` vrací `schema, check_sql`, `test_meridlo` ji dostane jako parametr a rozbalí.
- `/AI` První verze refaktoringu (commit `35b1bf0`, pushnutý) vznikla s pomocí AI a obsahovala pět nezadaných změn: `with sqlite3.connect()` místo `try/finally` s `close()`, chybějící `prvni_radek` v hlášce, hranice strážce `>= 3`, jiná vstupní data v `INSERT` (explicitní `id`, `10000`, `'paid'`), přejmenování `ROOT` na `BASE_DIR` bez komentáře.
- `[POZOROVÁNO]` Změny odhalila kontrola `git diff` při review. Chybu se zavíráním spojení potvrdil běh 17a.
- Oprava vrácena v dalším commitu (pushnutý na `origin/main`).
- `[POZOROVÁNO]` Úplný rozdíl proti verzi před refaktoringem (`git diff 1df3824 -- tests/test_payments_no_duplicate_all.py`):
  - Tip předem: v diffu bude jen fixture, nový parametr a rozbalení. **Tip se nepotvrdil** — diff obsahuje i kosmetické rozdíly, které vznikly při úpravě s AI (tip jsem psal bez znalosti přesného znění commitu `1df3824`):
    - `.parent.parent` místo `.parents[1]` a jiný komentář u `ROOT`,
    - smazaná modulová konstanta `INSERT` a rozepsání dotazu přímo v těle testu,
    - `ref` přejmenováno na `order_ref`, `klice` na `pocet_klicu` a `duplicity` na `pocet_duplicit`,
    - jiný text hlášky u strážce (`nesmí být prázdné`) i u `len(rows) == 1`,
    - jiné zalomení `@pytest.mark.parametrize` (`"nazev,orders,..."` bez mezer).
  - Chování se nezměnilo (`try/finally` + `conn.close()`, `prvni_radek`, hranice `> 0`, vstupní data `15000` / `'PENDING'` sedí).

### Běh 17a: `python -W error::ResourceWarning -m pytest tests -v` na verzi z `35b1bf0`
- Tip předem: všechny testy zelené. Varování jsem nepředpověděl.
- `[POZOROVÁNO]` `6 passed in 0.07s`, po souhrnu pět varování `PytestUnraisableExceptionWarning ... ResourceWarning: unclosed database in <sqlite3.Connection ...>`. Exit code nezachycen.
- `[VÝKLAD]` `with sqlite3.connect(...)` spojení neuzavřelo. Pět různých objektů spojení odpovídá pěti scénářům.
- `[POZOROVÁNO]` Neuzavřený soubor s `-W error::pytest.PytestUnraisableExceptionWarning` zčervenal (17h), neuzavřené sqlite spojení ne (17g). Viz níže.

### Běh 17b: po opravě (`try/finally` + `conn.close()`)
- Tip předem: nezapsán.
- `[POZOROVÁNO]` `6 passed in 0.06s`, `echo $LASTEXITCODE` = `0`, žádné varování.

### Běh 17c: přejmenování `db/payments_schema.sql`
- Tip předem: `1 passed, 5 errors`, kód 1, `ERROR at setup of test_meridlo[...]`, `FileNotFoundError` na řádku se `SCHEMA_PATH.read_text` ve fixture.
- `[POZOROVÁNO]` Přesně tak (`collected 6 items`, řádek 21 ve fixture). Soubor vrácen, `git status` bez změny v `db/`.
- `[VÝKLAD]` Chyba nastala při setupu, ne při sběru. Je to ale stále jedna příčina v pěti červených řádcích (viz běh 9d).
- `[HYPOTÉZA]` Pytest u `scope="module"` ukládá výjimku ze setupu a opakuje ji pro další scénáře. Z výpisu se nepozná, zda se soubor četl jednou, nebo pětkrát.

### Běh 17d: `pocet > 5` v `checks/payments_no_duplicate_all.sql`
- Tip předem: `4 passed, 2 failed`, kód 1, `očekáváno 1 duplicit, ale měřidlo vrátilo 0` u obou duplicitních scénářů. `prvni_radek` se nevypíše, protože dotaz vrací jeden řádek.
- `[POZOROVÁNO]` Přesně tak, řádek 70. Po `git checkout --` zelený běh `6 passed`, kód 0.

### Běh 17e: `SCENARIOS = []`
- `[POZOROVÁNO]` Na první verzi refaktoringu (hranice `>= 3`): `1 failed, 1 skipped`, kód 1. Tip seděl.
- `[POZOROVÁNO]` Na aktuální verzi (`> 0`): tip se potvrdil — `collected 2 items`, `1 failed, 1 skipped`, kód `1`, `AssertionError: SCENARIOS nesmí být prázdné, nalezeno: 0`. Po vrácení čistý `git diff` a zelený běh `6 passed`, kód `0`.

### Běh 17f: `--setup-show`
- Tip předem: `SETUP M sql_soubory` jednou, před prvním testem v modulu.
- `[POZOROVÁNO]` `SETUP M sql_soubory` jednou, těsně před `test_meridlo[prazdna_tabulka]`, `TEARDOWN M` jednou po posledním scénáři. Strážce běžel před ním a fixture nepoužil. Tip seděl, kromě formulace „před prvním testem“ (správně: před prvním testem, který fixture používá).
- `[VÝKLAD]` Soubory se čtou jednou za modul. Z výpisu `SETUP` je to vidět, čtení z disku jsem přímo neměřil.

### Běh 17g: neuzavřené sqlite spojení
- Tip předem: běh zčervená, kód 1. **Tip se nepotvrdil.**
- `[POZOROVÁNO]` Příkaz `python -m pytest tests -W error::pytest.PytestUnraisableExceptionWarning`, `6 passed`, kód 0, bez varování. Soubor s `pass` místo `conn.close()` jsem při pokusu nezdokumentoval (`git diff` chybí).
- `[POZOROVÁNO]` Opakování s jednou změnou a `git diff` (`- conn.close()` -> `+ pass`):
  - `python -W error::ResourceWarning -m pytest tests -v`: `6 passed`, kód 0, na konci 5× `PytestUnraisableExceptionWarning` (obalující `ResourceWarning: unclosed database` při `gc.collect()`).
  - `python -m pytest tests -W error::pytest.PytestUnraisableExceptionWarning`: `6 passed`, kód 0, bez varování.
  - Po vrácení `conn.close()` byl `git diff` prázdný.
- `[POZOROVÁNO]` Varování `unclosed database` přišlo jen v běhu, kde byl `ResourceWarning` zapnutý na úrovni interpretru (`python -W error::ResourceWarning`). Samotné `-W error::pytest.PytestUnraisableExceptionWarning` za `tests` nic nezachytilo.
- `[VÝKLAD]` Rozpor 17a vs. 17g tedy vysvětluje rozdíl ve filtrech `-W`. Je to shoda s tím, co o výchozím ignorování `ResourceWarning` říká dokumentace Pythonu (z dokumentace, ne z mého logu).
- `[POZOROVÁNO]` Ani s `python -W error::ResourceWarning` běh nezčervenal (kód 0, varování až po souhrnu). Brána pro sqlite spojení tedy nefunguje, jen upozorní.

### Běh 17h: neuzavřený soubor
- `[POZOROVÁNO]` Do testu jsem dočasně přidal `open(SCHEMA_PATH, encoding="utf-8")`. Podle tracebacku (řádek 34) na úrovni modulu, ne ve strážci. Příkaz `python -m pytest tests -W error::ResourceWarning -W error::pytest.PytestUnraisableExceptionWarning`: `5 passed, 1 error`, kód 1, `ERROR at setup of test_scenarios_strazce`, `PytestUnraisableExceptionWarning ... finalizing file`.
- `[VÝKLAD]` Únik vznikl při importu, pytest ho vyhodnotil až při setupu prvního testu.
- `[POZOROVÁNO]` Po vrácení `6 passed`, kód 0.
- `[POZOROVÁNO]` 21. 12. 2026: `git diff -- tests/test_payments_no_duplicate_all.py` je prázdný, `git grep -F "open("` nic nenašel, `read_text` dvakrát (pozitivní kontrola). Stav těsně po tehdejším vrácení nezjistím.
- `[VÝKLAD]` Brána umí selhat na neuzavřeném souboru. Na neuzavřeném sqlite spojení to v mém pokusu neprokázala, takže na ni jako na jedinou pojistku nespoléhám. Spojení zavírám explicitně v `try/finally`.

### Otevřené a závěry
- Hranice strážce `len(SCENARIOS) > 0`: první podmínka je vedle `len(duplicitni) >= 2` redundantní, protože prázdný seznam by spadl i na druhé. Nechávám ji kvůli přesnější hlášce („prázdné“ vs. „nalezeno: []“).
- `[VÝKLAD]` Self-review z 8. 12. se po kontrole `git diff 1df3824` považuje za platné pro logiku (hlídače, počet řádků včetně `prvni_radek`, `try/finally`, očekávání ze scénářů) a pokrývá i oddělené čtení souborů (chybějící soubor je `ERROR` v setupu, běh 17c).

---

## 18. Kontrola odkazů na screenshoty (`check_links.py`), 14. 12. 2026

Skript `check_links.py` v kořeni projde `notes.md` a `README.md`, najde odkazy ve tvaru `(screenshots/...)` a hlásí ty, jejichž soubor neexistuje (včetně rozdílu ve velikosti písmen). Exit code `1` při mrtvém odkazu, `0` když jsou všechny platné. `/AI` Kód vznikl s pomocí AI.

### Pokus: velikost písmen
- Tip předem: 1 mrtvý odkaz, exit code `1`. Windows soubor najde (`path.exists()` je `True`), ale porovnání názvu s obsahem složky je přesné.
- Sabotáž: `screenshots/Run8a_pytest_green.png` → `_tmp_case.png` → `run8a_pytest_green.png` (dvoukrokově, protože změna jen velikosti písmen).
- `[POZOROVÁNO]` ([výstup](screenshots/Check_of_links_to_screenshots.png))

```text
notes.md: nalezeno 22 odkazů
README.md: nalezeno 0 odkazů
Celkem odkazů: 22 | Mrtvých odkazů: 1
  - notes.md:662 -> screenshots/Run8a_pytest_green.png
echo $LASTEXITCODE
1
```

- `[POZOROVÁNO]` Po vrácení názvu: `0` mrtvých odkazů, exit code `0`, `git status` ukazuje jen změnu `check_links.py`.
- `[POZOROVÁNO]` Po přidání odkazu na nový screenshot v této sekci: `23` odkazů, `0` mrtvých.
- `[VÝKLAD]` Skript chytí rozdíl ve velikosti písmen, který by na Windows prošel, ale na GitHubu by odkaz nefungoval. Na GitHubu jsem to nezkoušel.
- `[VÝKLAD]` Skript hledá jen odkazy ve tvaru `(screenshots/...)`. Odkazy na jiné složky, na `./screenshots/...` nebo na samotnou složku `screenshots/` nekontroluje (README má 0 nalezených odkazů).

### Nezjištěno
- Zda Git ukázal přejmenování jen ve velikosti písmen během sabotáže (`git status` jsem spustil až po návratu).
