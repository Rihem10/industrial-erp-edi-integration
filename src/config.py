"""
config.py — Central configuration of the EDI integration simulator.

Business role: equivalent of SAP customizing. All paths, statuses and
codes are defined here once, so the other modules never hard-code them.
"""

from pathlib import Path

# ---------------------------------------------------------------------
# Project paths (computed from this file's location, works on any PC)
# ---------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent   # .../industrial-erp-edi-integration
DATABASE_DIR = BASE_DIR / "database"                 # SQL scripts (versioned)
DATA_DIR = BASE_DIR / "data"                         # generated .db files (not versioned)

# ---------------------------------------------------------------------
# The two independent ERP systems
# Each system has its own database, schema script and seed script.
# ---------------------------------------------------------------------
SYSTEMS = {
    "customer": {
        "label": "ERP A - MECATECH Industries (Customer / SAP MM)",
        "db_file": DATA_DIR / "erp_customer.db",
        "schema": DATABASE_DIR / "schema_customer.sql",
        "seed": DATABASE_DIR / "seed_customer.sql",
    },
    "supplier": {
        "label": "ERP B - INDUSPARTS Distribution (Supplier / SAP SD)",
        "db_file": DATA_DIR / "erp_supplier.db",
        "schema": DATABASE_DIR / "schema_supplier.sql",
        "seed": DATABASE_DIR / "seed_supplier.sql",
    },
}
