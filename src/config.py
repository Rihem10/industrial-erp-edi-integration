"""
config.py — Central configuration of the EDI integration simulator.

Business role: equivalent of SAP customizing. All paths, partners, statuses
and codes are defined here once, so the other modules never hard-code them.
"""

from pathlib import Path

# ---------------------------------------------------------------------
# Project paths (computed from this file's location, works on any PC)
# ---------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent   # .../industrial-erp-edi-integration
DATABASE_DIR = BASE_DIR / "database"                 # SQL scripts (versioned)
DATA_DIR = BASE_DIR / "data"                         # generated .db files (not versioned)

# Simulated EDI ports (SAP: file port defined in WE21)
MESSAGES_DIR = BASE_DIR / "messages"
OUTBOX_DIR = MESSAGES_DIR / "outbox"     # messages written by the sender
INBOX_DIR = MESSAGES_DIR / "inbox"       # messages waiting for the receiver
ARCHIVE_DIR = MESSAGES_DIR / "archive"   # successfully processed messages (status 53)
ERROR_DIR = MESSAGES_DIR / "error"       # messages in error (status 51 / 56 / 68)
SAMPLES_DIR = MESSAGES_DIR / "samples"   # example messages kept in Git

# ---------------------------------------------------------------------
# The two independent ERP systems
# ---------------------------------------------------------------------
SYSTEMS = {
    "customer": {
        "label": "ERP A - MECATECH Industries (Customer / SAP MM)",
        "db_file": DATA_DIR / "erp_customer.db",
        "schema": DATABASE_DIR / "schema_customer.sql",
        "seed": DATABASE_DIR / "seed_customer.sql",
        "logical_system": "MECCLNT100",   # SAP logical system (BD54)
        "port": "SAPMEC",                 # SAP port (WE21)
        "docnum_prefix": "1",             # DOCNUMs of ERP A start with 1
    },
    "supplier": {
        "label": "ERP B - INDUSPARTS Distribution (Supplier / SAP SD)",
        "db_file": DATA_DIR / "erp_supplier.db",
        "schema": DATABASE_DIR / "schema_supplier.sql",
        "seed": DATABASE_DIR / "seed_supplier.sql",
        "logical_system": "INDCLNT200",
        "port": "SAPIND",
        "docnum_prefix": "2",             # DOCNUMs of ERP B start with 2
    },
}

# ---------------------------------------------------------------------
# Message statuses (inspired by SAP IDoc statuses)
# ---------------------------------------------------------------------
STATUS_TEXTS = {
    "30": "IDoc ready for dispatch",
    "03": "Data passed to port OK",
    "64": "IDoc ready to be transferred to application",
    "53": "Application document posted",
    "51": "Application document not posted (error)",
    "56": "IDoc with errors added (partner unknown)",
    "68": "Error - no further processing",
}
