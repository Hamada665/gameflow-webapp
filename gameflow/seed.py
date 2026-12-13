"""Create the schema and load the 511 records exported from GAMEFLOW.accdb.

The JSON file data/access_export.json was produced from the Access database
of step 8. Access stores currency values multiplied by 10 000, so they are
converted back to euros here.
"""
import json
from decimal import Decimal
from pathlib import Path

from werkzeug.security import generate_password_hash

from .db import connect, run_sql_file

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "access_export.json"

# Insertion order respects referential integrity: parents before children
TABLE_ORDER = [
    "CATEGORIE", "PLATEFORME", "CLIENT", "FOURNISSEUR", "ENTREPOT",
    "PRODUIT", "COMPATIBLE", "COMMANDE", "LIGNE_COMMANDE", "LIVRAISON",
    "APPROVISIONNEMENT", "LIGNE_APPROVISIONNEMENT", "STOCK", "MOUVEMENT_STOCK",
]
MONEY_COLUMNS = {"prixVente", "prixVenteUnitaire", "prixAchatUnitaire"}
DATE_PREFIX = "date"
SERIAL_KEYS = {
    "CLIENT": "idClient", "CATEGORIE": "idCategorie", "PLATEFORME": "idPlateforme",
    "PRODUIT": "idProduit", "FOURNISSEUR": "idFournisseur",
    "APPROVISIONNEMENT": "idApprovisionnement", "COMMANDE": "idCommande",
    "LIVRAISON": "idLivraison", "ENTREPOT": "idEntrepot", "STOCK": "idStock",
    "MOUVEMENT_STOCK": "idMouvement",
}


def _convert(column, value):
    if value is None:
        return None
    if column in MONEY_COLUMNS:
        return (Decimal(value) / Decimal(10000)).quantize(Decimal("0.01"))
    if column.startswith(DATE_PREFIX) and isinstance(value, str):
        return value[:10]  # "2026-08-03 00:00:00" -> "2026-08-03"
    return value


def create_schema(conn):
    run_sql_file(conn, "schema.sql")
    run_sql_file(conn, "app_schema.sql")


def is_seeded(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS n FROM PRODUIT")
        return cur.fetchone()["n"] > 0


def load_data(conn):
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    total = 0
    with conn.cursor() as cur:
        for table in TABLE_ORDER:
            rows = data[table]
            columns = list(rows[0].keys())
            placeholders = ", ".join(["%s"] * len(columns))
            sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
            cur.executemany(sql, [[_convert(c, r[c]) for c in columns] for r in rows])
            total += len(rows)
        # Keep the SERIAL counters after the imported ids (like Access NuméroAuto)
        for table, key in SERIAL_KEYS.items():
            cur.execute(
                f"SELECT setval(pg_get_serial_sequence('{table.lower()}', '{key.lower()}'), "
                f"(SELECT MAX({key}) FROM {table}))"
            )
    conn.commit()
    return total


def create_user(conn, login, display_name, password, role):
    with conn.cursor() as cur:
        cur.execute(
            """INSERT INTO APP_UTILISATEUR (login, nomAffiche, motDePasse, role)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (login) DO UPDATE
               SET nomAffiche = EXCLUDED.nomAffiche,
                   motDePasse = EXCLUDED.motDePasse,
                   role = EXCLUDED.role""",
            (login, display_name, generate_password_hash(password), role),
        )
    conn.commit()


def drop_all(conn):
    """Remove every table (used by the test suite and the reset command)."""
    with conn.cursor() as cur:
        cur.execute(
            "DROP TABLE IF EXISTS APP_IMAGE_PRODUIT, APP_UTILISATEUR, MOUVEMENT_STOCK, STOCK, "
            "LIGNE_APPROVISIONNEMENT, APPROVISIONNEMENT, LIVRAISON, LIGNE_COMMANDE, COMMANDE, "
            "COMPATIBLE, PRODUIT, ENTREPOT, FOURNISSEUR, CLIENT, PLATEFORME, CATEGORIE CASCADE"
        )
    conn.commit()


def init_database(url, admin_password=None, demo_password=None, reset=False):
    """Create tables, load the dataset once and create the default accounts."""
    conn = connect(url)
    try:
        if reset:
            drop_all(conn)
        create_schema(conn)
        loaded = 0
        if not is_seeded(conn):
            loaded = load_data(conn)
        if admin_password:
            create_user(conn, "admin", "Administrateur", admin_password, "admin")
        if demo_password:
            create_user(conn, "demo", "Compte démo", demo_password, "lecteur")
        return loaded
    finally:
        conn.close()
