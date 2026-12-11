# sql-integrity-testing

Učební projekt o tom, jak ověřit **skutečný stav databáze** po integraci, a ne jen odpověď služby. Praktické pokusy v SQLite (příkazová řádka `sqlite3` 3.54.1 a Python 3.15.2 s modulem `sqlite3`, který hlásil SQLite 3.53.4) s doslovnými výstupy, sabotážemi a rozlišením, co je pozorování a co jen hypotéza.

> **Důležité:** všechna data jsou **simulovaná ručními `INSERT`y**. Repozitář netestuje žádné reálné API ani produkční databázi. Pozorování se týká chování SQLite a mých dotazů, ne nějaké služby.

Stav k 11. 12. 2026, rozpracováno.

## Obsah

* [`notes.md`](notes.md): hlavní výstup. Pozorování, dotazy, tabulky chování a otázky na analytika.
* [`screenshots/`](screenshots/): výstupy z terminálu, na které se `notes.md` odkazuje.
* [`db/`](db/): schémata, ze kterých se tabulky dají vytvořit znovu:
  * `payments.sql`: tabulka `payments` bez `AUTOINCREMENT` a dva řádky `ORD-1001` (simulace dvojího `POST`). Po načtení vypíše `cnt = 2`.
  * `payments_schema.sql`: jen schéma `payments` bez dat a bez dotazu (pro testy v Pythonu, které si data vkládají samy)
  * `payments_autoinc.sql`: tabulka `payments` s `AUTOINCREMENT`. Načítá se **místo** `payments.sql` (oba skripty tabulku `payments` znovu vytvoří).
  * `payments_unique.sql`: tabulka `payments_u` s `UNIQUE` na `order_ref`
  * `schema_fk.sql`: `orders` a `order_items` (cizí klíče a osiřelé záznamy)
* [`checks/`](checks/): kontrolní dotazy a malé ukázky:
  * `payments_no_duplicate.sql`: počet záznamů pro jeden klíč (`ORD-1001`), potřebuje tabulku `payments`
  * `payments_no_duplicate_all.sql`: počet klíčů a počet duplicitních klíčů přes celou tabulku `payments`, vždy jeden řádek
  * `order_items_integrity.sql`, `alt_ai_1.sql`, `alt_ai_2.sql`: potřebují `schema_fk.sql`
  * `null_in_parent_demo.sql`, `join_fanout_demo.sql`: samostatné, pracují s dočasnými tabulkami
* [`tests/`](tests/): `test_payments_no_duplicate_all.py`, pytest test samotného měřidla: strážce sady a pět scénářů (očekávání zapsaná ručně), celkem 6 testů

## Hlavní zjištění

1. **Odpověď vs. stav databáze.** Status `201` říká, co služba tvrdí. Teprve dotaz do databáze ukáže, co se stalo (počet záznamů, hodnoty, stav).
2. **Kontrola „prázdný výsledek = OK“ umí být falešně zelená.** Dotaz s `GROUP BY ... HAVING COUNT(*) > 1` nevrátí nic při 0 záznamech ani při 1. Nerozliší tedy „nic se nezapsalo“ od „je to v pořádku“.
3. **Nejjednodušší spolehlivá kontrola duplicity:** `SELECT COUNT(*) ... WHERE order_ref = '...'` s očekáváním přesně `1`. Je červená při 0 i při 2 a více.
4. **Složitější dotaz není automaticky horší.** Dotaz od AI s `COUNT(DISTINCT ...)` měl druhý sloupec, který je při 0 i při 1 záznamu stejný (`0`), a sám o sobě tedy nestačí. Další dva dotazy od AI (`LEFT JOIN`, CTE) byly ve třech testovaných stavech správné, slabé místo měl můj původní `NOT IN`. Každý zápis má jiné slabé místo, proto každý ověřuji sabotáží.
5. **`UNIQUE` a `INSERT OR IGNORE`.** `UNIQUE` zabrání duplicitě, ale `OR IGNORE` chybu skryje. Počet řádků zůstane `1`, jenže nové hodnoty se tiše zahodí. Test proto musí ověřit i hodnoty, a očekávané hodnoty určuje specifikace.
6. **Prostředí může zkreslit výsledek.** `PRAGMA foreign_keys` je po každém spuštění `0`. Bez názvu souboru se otevře databáze v paměti. Po spuštění ze špatné složky jsem pracoval s jiným `test.db`. První kontrola je proto `.databases`.
7. **`NOT IN` s `NULL` v rodičovském sloupci** nenajde osiřelé řádky (falešně zelený), `NOT EXISTS` a `LEFT JOIN ... IS NULL` je najdou. V mém schématu k tomu nedojde (`orders.id` je primární klíč), kontrola by ale na schématu záviset neměla.
8. **Druhé spojení nevidí neuloženou transakci** (`0`, po `COMMIT` `1`) a zápis z něj při cizí otevřené transakci skončil `database is locked`. Test, který se dotáže hned po volání API, může vidět starý stav, a proto potřebuje polling s limitem, ne pevnou pauzu.
9. **`LEFT JOIN` zdvojuje řádky, když rodičovský klíč není unikátní.** Na dočasných tabulkách: `COUNT(*)` bez `JOIN` `1`, s `JOIN` `2`, po druhé položce `2` a `4` (zdvojení se násobí). `COUNT(DISTINCT)` nad unikátním `id` položky zdvojení obejde, nad opakující se hodnotou skutečnou duplicitu schová. V mém schématu to nehrozí (spojuje se přes primární klíč).
10. **Test reprodukovatelnosti odhalil chybu v mém repozitáři.** Skript `payments_autoinc.sql` vytvářel jinou tabulku (`payments_u`), než popisovalo README. Z prázdné databáze se proto dá znovu postavit jen to, co skripty skutečně vytvoří.
11. **Test v kódu: měřidlo a soudce jsou dvě různé věci.** SQL soubor z `checks/` měří, Python porovnává s očekáváním **ze zadání**, ne z databáze ani ze vstupu (`len(...)` by u ztraceného zápisu vyšlo `0` a test by byl falešně zelený). Kontrola jednoho klíče nevidí duplicity jiných objednávek. Kontrola přes celou tabulku vrací dvě čísla (počet klíčů a počet duplicitních klíčů), protože duplicity samy neodhalí ztracený zápis. Bez `COALESCE` vrátila na prázdné tabulce `NULL`, v Pythonu `None`.
12. **Test měřidla má jiné očekávání než kontrola dat.** Kontrola dat je červená, když najde vadu. Test měřidla je zelený, když vadu najde. Duplicitní scénáře jsou jediné, které prokážou, že měřidlo funguje: při sabotáži `pocet > 5` zčervenaly právě ony, zatímco tři scénáře bez duplicity zůstaly zelené.
13. **Test měřidla potřebuje hlídače.** Prázdný seznam scénářů skončil jako `skipped` s exit code `0` (zelený běh bez jediného `assert`) a `fetchone()` tiše zahodil všechny řádky kromě prvního. Oba případy jsem odhalil sabotáží, opravil a ověřil.
14. **Hláška testu musí odpovídat tomu, co kód hlídá.** Strážce hlásil „různé tvary vady“, ale kontroloval jen počet duplicitních scénářů. Rozpor jsem našel čtením kódu, opravil text hlášky a ověřil sabotáží (strážce s jediným duplicitním scénářem vypsal novou hlášku).
15. **`with sqlite3.connect()` spojení neuzavře.** Po refaktoringu s `with` vypsal `-W error::ResourceWarning` pět varování `unclosed database` (Python 3.15.2). Běh přitom zůstal zelený a varování nezabrání průchodu. Spojení zavírám explicitně v `try/finally`.

## Jak pracuji

* Před každým spuštěním si zapíšu **tip**, co dotaz vrátí.
* Každý test musí umět **selhat**: vyrobím stav (0, 1, 2 a více záznamů) a ověřím, že je červený tam, kde má být.
* Značky v `notes.md`: `[POZOROVÁNO]`, `[VÝKLAD]`, `[HYPOTÉZA]`, `[OVĚŘIT]`, `[OTÁZKA NA ANALYTIKA]`, `/AI`.
* Výstupy AI označuji `/AI` a platí až po ověření spuštěním.
* Hlášky z terminálu kopíruji doslova, nepřepisuji je.

## Jak to vyzkoušet

1. Stáhněte nástroje SQLite (`sqlite-tools`) z [sqlite.org](https://www.sqlite.org/download.html).
2. V terminálu přejděte do složky `db/` a spusťte databázi se souborem: `sqlite3 test.db`.
3. Ověřte, kde jste: `.databases` (musí ukázat cestu k `test.db`).
4. Načtěte schéma podle sekce v `notes.md`: `.read payments.sql` (sekce 3, nebo místo něj `payments_autoinc.sql`), `.read payments_unique.sql` (sekce 4), `.read schema_fk.sql` (sekce 7 až 10). Zkontrolujte `.tables`.
5. Kontrolní dotazy z `checks/` načtete například `.read ../checks/order_items_integrity.sql`. Potřebné schéma je uvedeno výše u každého souboru.
6. Postupujte podle dotazů v `notes.md`.

### Jak spustit testy (Python)

Pracovní skripty ze sekcí 12 a 13 (`scratch_*.py`) v repozitáři nejsou. Čistý test měřidla je ve složce `tests/`:

1. Nainstalujte pytest: `python -m pip install pytest`
2. Spusťte `python -m pytest tests -v` (z kořene repozitáře; test je spustitelný i z jiných složek, viz sekce 15).

Očekávaný výsledek: `6 passed` (strážce a pět scénářů). Sabotáže měřidla (např. změna `pocet > 1` na `pocet > 5` v `checks/payments_no_duplicate_all.sql`) a sabotáže samotného testu (prázdný `SCENARIOS`, žádný duplicitní scénář) jsou popsané v sekcích 14, 16 a 17 v `notes.md`.

## Plánováno

* `UPDATE` a `DELETE` při zapnutých cizích klíčích
* ověření stavu po asynchronním zpracování (polling s limitem, sabotáž řádku, který se nikdy neobjeví)
* `SELECT changes();` (počet smazaných řádků)
* sabotáže: prohozené sloupce měřidla, `COALESCE` v pytestu

## Licence

MIT, viz soubor `LICENSE`. Repozitář neobsahuje SQLite ani jiný cizí software, jen moje skripty a poznámky.
