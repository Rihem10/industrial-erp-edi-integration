-- =====================================================================
-- ERP A — Données de référence initiales (MECATECH Industries)
-- Fichier : database/seed_customer.sql
-- =====================================================================

PRAGMA foreign_keys = ON;

-- Fournisseur INDUSPARTS : notre n° client chez lui = 100210
INSERT INTO suppliers (supplier_id, name, city, our_account_number, edi_partner_id, edi_enabled)
VALUES ('300045', 'INDUSPARTS Distribution', 'Tunis', '100210', 'INDCLNT200', 1);

-- Articles du client (codes MECATECH)
-- MEC-CPT-IND8 : prix attendu 60,000 alors que le fournisseur facture 62,500 → test WRN-PRC-001
-- MEC-JNT-T25  : géré en BOX (1 BOX = 100 PC chez le fournisseur) → test de conversion d'unité
-- MEC-FLT-H10  : nouvel article, sans correspondance chez le fournisseur → tests T4 / T9
INSERT INTO materials (material_code, description, base_unit, purchase_price) VALUES
    ('MEC-RLT-6205', 'Roulement à billes 6205-2RS',        'PC',    4.850),
    ('MEC-VRN-D50',  'Vérin pneumatique Ø50 course 200',   'PC',  185.000),
    ('MEC-CPT-IND8', 'Capteur inductif M8 PNP',            'PC',   60.000),
    ('MEC-MOT-075',  'Moteur asynchrone 0,75 kW',          'PC',  410.000),
    ('MEC-CRR-A40',  'Courroie trapézoïdale A40',          'PC',   18.900),
    ('MEC-JNT-T25',  'Joint torique 25x3 NBR (boîte 100)', 'BOX',  75.000),
    ('MEC-FLT-H10',  'Filtre hydraulique 10 µm',           'PC',   95.000);
