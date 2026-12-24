-- =====================================================================
-- ERP B — Données de référence initiales (INDUSPARTS Distribution)
-- Fichier : database/seed_supplier.sql
-- =====================================================================

PRAGMA foreign_keys = ON;

-- Client MECATECH
INSERT INTO customers (customer_id, name, city, blocked)
VALUES ('100210', 'MECATECH Industries', 'Sousse', 0);

-- Profil partenaire EDI (≈ WE20) : MECATECH envoie des ORDERS, code de traitement ORDE
-- Type LS (système logique) : cohérent avec SNDPRT / SNDPRN des messages et avec un échange direct SAP -> SAP
INSERT INTO edi_partners (partner_id, partner_type, customer_id, inbound_message_type, process_code, active)
VALUES ('MECCLNT100', 'LS', '100210', 'ORDERS', 'ORDE', 1);

-- Conversion partenaire (≈ EDPAR) : le n° 100210 reçu de MECCLNT100 = client 100210
INSERT INTO partner_mapping (sender_partner, external_number, customer_id)
VALUES ('MECCLNT100', '100210', '100210');

-- Articles du fournisseur, tarif et stock
-- Stocks volontaires :
--   IND-MTR-075   = 5, réapprovisionné en 21 jours -> reliquat confirmé à une 2e date (2 échéances)
--   IND-CYL-50200 = 40, pas de réapprovisionnement -> au-delà de 40 : confirmation partielle
--   IND-BLT-A40   = 0, pas de réapprovisionnement  -> rejet
INSERT INTO materials (material_code, description, base_unit, unit_price, stock_qty, reserved_qty, replenishment_days) VALUES
    ('IND-BRG-6205',  'Deep groove ball bearing 6205-2RS', 'PC',   4.850,  500, 0, NULL),
    ('IND-CYL-50200', 'Pneumatic cylinder D50 x 200',      'PC', 185.000,   40, 0, NULL),
    ('IND-SNS-M8PNP', 'Inductive sensor M8 PNP',           'PC',  62.500,  120, 0, NULL),
    ('IND-MTR-075',   'Induction motor 0.75 kW',           'PC', 410.000,    5, 0, 21),
    ('IND-BLT-A40',   'V-belt A40',                        'PC',  18.900,    0, 0, NULL),
    ('IND-SEL-O25',   'O-ring 25x3 NBR',                   'PC',   0.750, 2000, 0, NULL),
    ('IND-FLT-H10',   'Hydraulic filter 10 micron',        'PC',  95.000,   60, 0, NULL);

-- Correspondance articles client → fournisseur (≈ KNMT / VD51)
-- Volontairement ABSENTE : MEC-FLT-H10 → IND-FLT-H10 (créée pendant le test T9)
INSERT INTO material_mapping (customer_id, customer_material, supplier_material, customer_unit, conversion_factor) VALUES
    ('100210', 'MEC-RLT-6205', 'IND-BRG-6205',  'PC',    1),
    ('100210', 'MEC-VRN-D50',  'IND-CYL-50200', 'PC',    1),
    ('100210', 'MEC-CPT-IND8', 'IND-SNS-M8PNP', 'PC',    1),
    ('100210', 'MEC-MOT-075',  'IND-MTR-075',   'PC',    1),
    ('100210', 'MEC-CRR-A40',  'IND-BLT-A40',   'PC',    1),
    ('100210', 'MEC-JNT-T25',  'IND-SEL-O25',   'BOX', 100);
