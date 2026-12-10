from pathlib import Path
import sqlite3
import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = BASE_DIR / "db" / "payments_schema.sql"
CHECK_PATH = BASE_DIR / "checks" / "payments_no_duplicate_all.sql"

SCENARIOS = [
    ("prazdna_tabulka", [], 0, 0),
    ("jedna_objednavka", ["ORD-1001"], 1, 0),
    ("dve_ruzne_objednavky", ["ORD-1001", "ORD-1002"], 2, 0),
    ("duplicita_u_druhe", ["ORD-1001", "ORD-1002", "ORD-1002"], 2, 1),
    ("triplicita_stejne", ["ORD-1001", "ORD-1001", "ORD-1001"], 1, 1),
]


@pytest.fixture(scope="module")
def sql_soubory():
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    check_sql = CHECK_PATH.read_text(encoding="utf-8")
    return schema, check_sql


def test_scenarios_strazce():
    assert len(SCENARIOS) >= 3, (
        f"SCENARIOS musí obsahovat alespoň 3 scénáře, nalezeno: {len(SCENARIOS)}"
    )
    duplicitni = [s[0] for s in SCENARIOS if s[3] > 0]
    assert len(duplicitni) >= 2, (
        f"SCENARIOS musí obsahovat alespoň 2 duplicitní scénáře, nalezeno: {duplicitni}"
    )


@pytest.mark.parametrize(
    "nazev,orders,ocekavane_klice,ocekavane_duplicity",
    SCENARIOS,
    ids=[s[0] for s in SCENARIOS],
)
def test_meridlo(sql_soubory, nazev, orders, ocekavane_klice, ocekavane_duplicity):
    schema, check_sql = sql_soubory

    with sqlite3.connect(":memory:") as conn:
        conn.executescript(schema)

        for idx, order_ref in enumerate(orders, start=1):
            conn.execute(
                """
                INSERT INTO payments (id, order_ref, amount_cents, status)
                VALUES (?, ?, ?, ?)
                """,
                (idx, order_ref, 10000, "paid"),
            )

        rows = conn.execute(check_sql).fetchall()

    assert len(rows) == 1, f"Scénář '{nazev}': očekáván 1 řádek, ale vráceno {len(rows)}"
    pocet_klicu, pocet_duplicit = rows[0]

    assert pocet_klicu == ocekavane_klice, (
        f"Scénář '{nazev}': očekáváno {ocekavane_klice} klíčů, ale měřidlo vrátilo {pocet_klicu}"
    )
    assert pocet_duplicit == ocekavane_duplicity, (
        f"Scénář '{nazev}': očekáváno {ocekavane_duplicity} duplicit, ale měřidlo vrátilo {pocet_duplicit}"
    )
