import sqlite3
import pytest

SCHEMA = open("db/payments_schema.sql", encoding="utf-8").read()
CHECK_SQL = open("checks/payments_no_duplicate_all.sql", encoding="utf-8").read()
INSERT = ("INSERT INTO payments (order_ref, amount_cents, status) "
          "VALUES (?, 15000, 'PENDING')")

# (název scénáře, vložené order_ref, očekávaný pocet_klicu, očekávaný pocet_duplicit)
SCENARIOS = [
    ("prazdna_tabulka", [], 0, 0),
    ("jedna_objednavka", ["ORD-1001"], 1, 0),
    ("dve_ruzne_objednavky", ["ORD-1001", "ORD-1002"], 2, 0),
    ("duplicita_u_druhe", ["ORD-1001", "ORD-1002", "ORD-1002"], 2, 1),
    ("triplicita_stejne", ["ORD-1001", "ORD-1001", "ORD-1001"], 1, 1),
]


@pytest.mark.parametrize("nazev, orders, ocekavane_klice, ocekavane_duplicity",
                         SCENARIOS, ids=[s[0] for s in SCENARIOS])
def test_meridlo(nazev, orders, ocekavane_klice, ocekavane_duplicity):
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    for ref in orders:
        conn.execute(INSERT, (ref,))
    klice, duplicity = conn.execute(CHECK_SQL).fetchone()
    conn.close()

    assert klice == ocekavane_klice, (
        f"Scénář '{nazev}': očekáváno {ocekavane_klice} klíčů, ale měřidlo vrátilo {klice}"
    )
    assert duplicity == ocekavane_duplicity, (
        f"Scénář '{nazev}': očekáváno {ocekavane_duplicity} duplicit, ale měřidlo vrátilo {duplicity}"
    )
