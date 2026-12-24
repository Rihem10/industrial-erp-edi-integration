-- =====================================================================
-- ERP B — INDUSPARTS Distribution (Fournisseur)  |  Processus SAP : SD (Ventes)
-- Fichier : database/schema_supplier.sql
-- Base    : data/erp_supplier.db
-- Simulation pédagogique : les noms des tables SAP réelles sont
-- indiqués en commentaire (ex. VBAK) pour la correspondance fonctionnelle.
-- =====================================================================

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- 1. DONNÉES DE BASE
-- ---------------------------------------------------------------------

-- Clients  (SAP : fiche client KNA1 / KNVV)
CREATE TABLE IF NOT EXISTS customers (
    customer_id  TEXT PRIMARY KEY,                        -- n° client (KUNNR)
    name         TEXT NOT NULL,
    city         TEXT,
    blocked      INTEGER NOT NULL DEFAULT 0 CHECK (blocked IN (0, 1))   -- blocage commande
);

-- Articles du fournisseur, avec tarif et stock
-- (SAP : MARA + conditions de prix PR00 + stock MARD, simplifiés)
CREATE TABLE IF NOT EXISTS materials (
    material_code  TEXT PRIMARY KEY,                      -- MATNR
    description    TEXT NOT NULL,
    base_unit      TEXT NOT NULL,
    unit_price     REAL NOT NULL CHECK (unit_price >= 0), -- prix de vente par unité de base
    stock_qty      REAL NOT NULL DEFAULT 0 CHECK (stock_qty >= 0),
    reserved_qty   REAL NOT NULL DEFAULT 0 CHECK (reserved_qty >= 0),
    replenishment_days INTEGER CHECK (replenishment_days IS NULL OR replenishment_days > 0)
                                                          -- days to restock; NULL = no replenishment planned
);

-- Partenaires EDI autorisés  (SAP : profil partenaire, transaction WE20)
CREATE TABLE IF NOT EXISTS edi_partners (
    partner_id            TEXT PRIMARY KEY,               -- système logique émetteur, ex. MECCLNT100
    partner_type          TEXT NOT NULL CHECK (partner_type IN ('LS', 'KU', 'LI')),   -- LS = système logique, KU = client, LI = fournisseur
    customer_id           TEXT REFERENCES customers (customer_id),
    inbound_message_type  TEXT NOT NULL DEFAULT 'ORDERS',
    process_code          TEXT NOT NULL DEFAULT 'ORDE',   -- code de traitement entrant
    active                INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);

-- Conversion des numéros de partenaires externes  (SAP : table EDPAR)
CREATE TABLE IF NOT EXISTS partner_mapping (
    sender_partner   TEXT NOT NULL REFERENCES edi_partners (partner_id),
    external_number  TEXT NOT NULL,                       -- n° reçu dans E1EDKA1
    customer_id      TEXT NOT NULL REFERENCES customers (customer_id),
    PRIMARY KEY (sender_partner, external_number)
);

-- Correspondance articles client → articles fournisseur
-- (SAP : fiche info client-article KNMT, transaction VD51)
CREATE TABLE IF NOT EXISTS material_mapping (
    customer_id        TEXT NOT NULL REFERENCES customers (customer_id),
    customer_material  TEXT NOT NULL,                     -- code article du client
    supplier_material  TEXT NOT NULL REFERENCES materials (material_code),
    customer_unit      TEXT NOT NULL,                     -- unité utilisée par le client
    conversion_factor  REAL NOT NULL DEFAULT 1 CHECK (conversion_factor > 0),   -- 1 unité client = n unités fournisseur
    PRIMARY KEY (customer_id, customer_material)
);

-- ---------------------------------------------------------------------
-- 2. MONITORING EDI  (SAP : EDIDC / EDIDS) — même structure que ERP A
-- ---------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS edi_messages (
    docnum            TEXT PRIMARY KEY,
    external_docnum   TEXT,
    direction         TEXT NOT NULL CHECK (direction IN ('OUTBOUND', 'INBOUND')),
    message_type      TEXT NOT NULL CHECK (message_type IN ('ORDERS', 'ORDRSP')),
    idoc_type         TEXT NOT NULL DEFAULT 'ORDERS05',
    sender_partner    TEXT NOT NULL,
    receiver_partner  TEXT NOT NULL,
    reference_number  TEXT,                               -- n° du bon de commande du client
    file_name         TEXT,
    current_status    TEXT NOT NULL CHECK (current_status IN ('30', '03', '64', '53', '51', '56', '68')),
    retry_count       INTEGER NOT NULL DEFAULT 0 CHECK (retry_count >= 0),
    created_at        TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at        TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_edi_messages_external
    ON edi_messages (sender_partner, external_docnum);

CREATE TABLE IF NOT EXISTS message_status_log (
    log_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    docnum       TEXT NOT NULL REFERENCES edi_messages (docnum) ON DELETE CASCADE,
    status       TEXT NOT NULL,
    status_text  TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS integration_errors (
    error_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    docnum       TEXT NOT NULL REFERENCES edi_messages (docnum) ON DELETE CASCADE,
    error_code   TEXT NOT NULL,
    segment      TEXT,
    field_name   TEXT,
    field_value  TEXT,
    description  TEXT NOT NULL,
    resolved     INTEGER NOT NULL DEFAULT 0 CHECK (resolved IN (0, 1)),
    created_at   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ---------------------------------------------------------------------
-- 3. DOCUMENTS DE VENTE
-- ---------------------------------------------------------------------

-- En-tête de la commande client  (SAP : VBAK, transaction VA01)
CREATE TABLE IF NOT EXISTS sales_orders (
    so_number           TEXT PRIMARY KEY,                 -- VBELN, ex. 1000001
    customer_id         TEXT NOT NULL REFERENCES customers (customer_id),
    customer_po_number  TEXT NOT NULL,                    -- référence client (BSTKD)
    order_date          TEXT NOT NULL,
    currency            TEXT NOT NULL DEFAULT 'TND',
    status              TEXT NOT NULL
                        CHECK (status IN ('CONFIRMED', 'PARTIALLY_CONFIRMED', 'REJECTED')),
    source_docnum       TEXT NOT NULL REFERENCES edi_messages (docnum),   -- ORDERS à l'origine
    created_at          TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Postes de la commande client  (SAP : VBAP + échéances VBEP, ici 2 échéances au plus)
CREATE TABLE IF NOT EXISTS sales_order_items (
    so_number          TEXT NOT NULL REFERENCES sales_orders (so_number) ON DELETE CASCADE,
    item_no            INTEGER NOT NULL CHECK (item_no > 0),   -- POSNR
    customer_item_no   INTEGER NOT NULL,                       -- n° de poste du client (POSEX)
    material_code      TEXT NOT NULL REFERENCES materials (material_code),
    customer_material  TEXT NOT NULL,
    ordered_qty        REAL NOT NULL CHECK (ordered_qty > 0),  -- en unité fournisseur
    confirmed_qty      REAL NOT NULL DEFAULT 0 CHECK (confirmed_qty >= 0),
    unit               TEXT NOT NULL,
    net_price          REAL NOT NULL CHECK (net_price >= 0),
    requested_date     TEXT NOT NULL,
    confirmed_date     TEXT,                                   -- NULL si rejeté
    backorder_qty      REAL NOT NULL DEFAULT 0 CHECK (backorder_qty >= 0),   -- 2nd schedule line (reliquat)
    backorder_date     TEXT,                                   -- date of the 2nd schedule line
    status             TEXT NOT NULL
                       CHECK (status IN ('CONFIRMED', 'PARTIALLY_CONFIRMED', 'REJECTED')),
    PRIMARY KEY (so_number, item_no),
    CHECK (confirmed_qty + backorder_qty <= ordered_qty)
);
