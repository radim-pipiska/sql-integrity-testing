from pathlib import Path
import sqlite3
import pytest

# kořen repozitáře odvozen od umístění tohoto souboru, ne od aktuální složky
ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "db" / "payments_schema.sql"
CHECK_PATH = ROOT / "checks" / "payments_no_duplicate_all.sql"

INSERT = ("INSERT INTO payments (order_ref, amount_cents, status) "
          "VALUES (?, 15000, 'PENDING')")

SCENARIOS = [
    ("prazdna_tabulka", [], 0, 0),
    ("jedna_objednavka", ["ORD-1001"], 1, 0),
    ("dve_ruzne_objednavky", ["ORD-1001", "ORD-1002"], 2, 0),
    ("duplicita_u_druhe", ["ORD-1001", "ORD-1002", "ORD-1002"], 2, 1),
    ("triplicita_stejne", ["ORD-1001", "ORD-1001", "ORD-1001"], 1, 1),
]


def test_scenarios_strazce():
    assert len(SCENARIOS) > 0, "SCENARIOS nesmí být prázdný seznam"
    duplicitni = [s[0] for s in SCENARIOS if s[3] > 0]
    assert len(duplicitni) >= 2, (
        f"SCENARIOS musí obsahovat alespoň 2 duplicitní scénáře (různé tvary vady), nalezeno: {duplicitni}"
    )


@pytest.mark.parametrize("nazev, orders, ocekavane_klice, ocekavane_duplicity",
                         SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_meridlo(nazev, orders, ocekavane_klice, ocekavane_duplicity):
    # Soubory čteme přes read_text() až uvnitř testu
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    check_sql = CHECK_PATH.read_text(encoding="utf-8")

    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(schema)
        for ref in orders:
            conn.execute(INSERT, (ref,))
        rows = conn.execute(check_sql).fetchall()
    finally:
        conn.close()

    prvni_radek = rows[0] if rows else None
    assert len(rows) == 1, (
        f"Scénář '{nazev}': očekáván právě 1 řádek výsledku, ale měřidlo vrátilo "
        f"{len(rows)} řádků (první řádek: {prvni_radek})"
    )
    klice, duplicity = rows[0]

    assert klice == ocekavane_klice, (
        f"Scénář '{nazev}': očekáváno {ocekavane_klice} klíčů, ale měřidlo vrátilo {klice}"
    )
    assert duplicity == ocekavane_duplicity, (
        f"Scénář '{nazev}': očekáváno {ocekavane_duplicity} duplicit, ale měřidlo vrátilo {duplicity}"
    )
