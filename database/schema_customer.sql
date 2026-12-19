-- =====================================================================
-- ERP A — MECATECH Industries (Client)  |  Processus SAP : MM (Achats)
-- Fichier : database/schema_customer.sql
-- Base    : data/erp_customer.db
-- Simulation pédagogique : les noms des tables SAP réelles sont
-- indiqués en commentaire (ex. EKKO) pour la correspondance fonctionnelle.
-- =====================================================================

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------------
-- 1. DONNÉES DE BASE
-- ---------------------------------------------------------------------

-- Fournisseurs  (SAP : fiche fournisseur LFA1 / LFM1)
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id         TEXT PRIMARY KEY,                 -- n° fournisseur (LIFNR)
    name                TEXT NOT NULL,
    city                TEXT,
    our_account_number  TEXT NOT NULL,                    -- notre n° client chez lui (EIKTO)
    edi_partner_id      TEXT NOT NULL UNIQUE,             -- système logique EDI du fournisseur
    edi_enabled         INTEGER NOT NULL DEFAULT 1 CHECK (edi_enabled IN (0, 1))
);

-- Articles du client  (SAP : fiche article MARA + prix d'achat)
CREATE TABLE IF NOT EXISTS materials (
    material_code   TEXT PRIMARY KEY,                     -- n° article (MATNR)
    description     TEXT NOT NULL,
    base_unit       TEXT NOT NULL,                        -- unité de base (MEINS)
    purchase_price  REAL NOT NULL CHECK (purchase_price >= 0)   -- prix d'achat attendu, par unité de base
);

-- ---------------------------------------------------------------------
-- 2. MONITORING EDI  (SAP : EDIDC / EDIDS)
-- ---------------------------------------------------------------------

-- En-tête de chaque message  (SAP : enregistrement de contrôle EDIDC)
CREATE TABLE IF NOT EXISTS edi_messages (
    docnum            TEXT PRIMARY KEY,                   -- n° local du message (DOCNUM)
    external_docnum   TEXT,                               -- n° attribué par l'émetteur (messages entrants)
    direction         TEXT NOT NULL CHECK (direction IN ('OUTBOUND', 'INBOUND')),
    message_type      TEXT NOT NULL CHECK (message_type IN ('ORDERS', 'ORDRSP')),   -- MESTYP
    idoc_type         TEXT NOT NULL DEFAULT 'ORDERS05',                             -- IDOCTYP
    sender_partner    TEXT NOT NULL,                      -- SNDPRN
    receiver_partner  TEXT NOT NULL,                      -- RCVPRN
    reference_number  TEXT,                               -- n° du bon de commande concerné
    file_name         TEXT,
    current_status    TEXT NOT NULL CHECK (current_status IN ('30', '03', '64', '53', '51', '56', '68')),
    retry_count       INTEGER NOT NULL DEFAULT 0 CHECK (retry_count >= 0),
    created_at        TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at        TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Détection des doublons : recherche rapide par émetteur + n° externe
-- (index non unique : un doublon est quand même enregistré, au statut 68)
CREATE INDEX IF NOT EXISTS idx_edi_messages_external
    ON edi_messages (sender_partner, external_docnum);

-- Historique des statuts  (SAP : enregistrements de statut EDIDS)
CREATE TABLE IF NOT EXISTS message_status_log (
    log_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    docnum       TEXT NOT NULL REFERENCES edi_messages (docnum) ON DELETE CASCADE,
    status       TEXT NOT NULL,
    status_text  TEXT NOT NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Détail des erreurs (code, segment, champ fautif)
CREATE TABLE IF NOT EXISTS integration_errors (
    error_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    docnum       TEXT NOT NULL REFERENCES edi_messages (docnum) ON DELETE CASCADE,
    error_code   TEXT NOT NULL,                           -- ex. ERR-PO-001, WRN-PRC-001
    segment      TEXT,                                    -- ex. E1EDK02
    field_name   TEXT,
    field_value  TEXT,
    description  TEXT NOT NULL,
    resolved     INTEGER NOT NULL DEFAULT 0 CHECK (resolved IN (0, 1)),
    created_at   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ---------------------------------------------------------------------
-- 3. DOCUMENTS D'ACHAT
-- ---------------------------------------------------------------------

-- En-tête du bon de commande  (SAP : EKKO, transaction ME21N)
CREATE TABLE IF NOT EXISTS purchase_orders (
    po_number    TEXT PRIMARY KEY,                        -- EBELN, ex. 4500000001
    supplier_id  TEXT NOT NULL REFERENCES suppliers (supplier_id),
    order_date   TEXT NOT NULL,                           -- AAAA-MM-JJ
    currency     TEXT NOT NULL DEFAULT 'TND',
    status       TEXT NOT NULL DEFAULT 'CREATED'
                 CHECK (status IN ('CREATED', 'SENT', 'CONFIRMED',
                                   'PARTIALLY_CONFIRMED', 'REJECTED', 'ERROR')),
    created_at   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Postes du bon de commande  (SAP : EKPO + échéance EKET)
CREATE TABLE IF NOT EXISTS purchase_order_items (
    po_number       TEXT NOT NULL REFERENCES purchase_orders (po_number) ON DELETE CASCADE,
    item_no         INTEGER NOT NULL CHECK (item_no > 0),            -- EBELP : 10, 20, 30...
    material_code   TEXT NOT NULL REFERENCES materials (material_code),
    quantity        REAL NOT NULL CHECK (quantity > 0),              -- comme ME21N : pas de quantité nulle
    unit            TEXT NOT NULL,
    net_price       REAL NOT NULL CHECK (net_price >= 0),            -- prix par unité de commande
    requested_date  TEXT NOT NULL,                                   -- date de livraison souhaitée
    status          TEXT NOT NULL DEFAULT 'OPEN'
                    CHECK (status IN ('OPEN', 'CONFIRMED', 'PARTIALLY_CONFIRMED', 'REJECTED')),
    PRIMARY KEY (po_number, item_no)
);

-- Confirmations fournisseur par poste  (SAP : EKES, onglet « Confirmations » de ME22N)
CREATE TABLE IF NOT EXISTS po_confirmations (
    confirmation_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    po_number           TEXT NOT NULL,
    item_no             INTEGER NOT NULL,
    confirmed_qty       REAL NOT NULL CHECK (confirmed_qty >= 0),    -- 0 = poste rejeté
    confirmed_date      TEXT,                                        -- NULL si rejeté
    confirmed_price     REAL CHECK (confirmed_price IS NULL OR confirmed_price >= 0),
    supplier_so_number  TEXT,                                        -- n° de commande client chez le fournisseur
    source_docnum       TEXT NOT NULL REFERENCES edi_messages (docnum),
    created_at          TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (po_number, item_no)
        REFERENCES purchase_order_items (po_number, item_no) ON DELETE CASCADE
);
