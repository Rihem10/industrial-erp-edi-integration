# SAP réel ↔ simulation

| Élément | Valeur |
|---|---|
| Document | Ce qui est simulé, ce qui exigerait un vrai SAP S/4HANA |
| Version | 1.0 |
| Date | 19/12/2026 |

> Ce projet **ne configure aucun système SAP**. Il reproduit la **logique métier et la logique d'intégration** d'un flux ALE/EDI ORDERS / ORDRSP, pour démontrer la compréhension des processus, des données et des contrôles. Ce document sépare clairement ce qui est démontré de ce qui reste à faire dans un vrai SAP.

---

## 1. Correspondance objet par objet

| Domaine | Dans un vrai SAP S/4HANA | Dans le simulateur | Fidélité |
|---|---|---|---|
| Systèmes | Deux systèmes (ou deux mandants) S/4HANA | Deux bases SQLite séparées | Logique respectée |
| Systèmes logiques | BD54 (ex. `MECCLNT100`, `INDCLNT200`) | `config.py` → `logical_system` | Logique respectée |
| Port | WE21 (tRFC ou fichier), destination RFC SM59 | Dossiers `messages/outbox` et `inbox` | Simplifié |
| Profil partenaire | WE20 : type LI/KU, message, type de base, code de traitement | Table `edi_partners` (ERP B), champ `edi_partner_id` (ERP A) | Simplifié |
| Modèle de distribution | BD64 (ALE) | Non simulé : relation fixe A ↔ B | Absent |
| Déclenchement de l'ORDERS | Détermination des messages : type NEU, média 6, enregistrement de condition (MN04) | Appel de `send_purchase_order()` | Simplifié |
| Type de message / type de base | ORDERS et ORDRSP / ORDERS05 | Balises `MESTYP` / `IDOCTYP` | Logique respectée |
| Structure IDoc | Enregistrement de contrôle EDIDC, données EDID4, statuts EDIDS | XML `EDI_DC40` + segments, tables `edi_messages` / `message_status_log` | Logique respectée |
| Segments | Définition WE31 / WE30, nombreux champs | Sous-ensemble de segments et de champs utiles | Partiel |
| Traitement entrant ORDERS | Code de traitement ORDE → `IDOC_INPUT_ORDERS` | `supplier_erp.process_inbound_orders()` | Logique respectée |
| Conversion des partenaires | EDPAR (VOE4) | Table `partner_mapping` | Logique respectée |
| Domaine commercial | EDSDC (VOE2) | Segment `E1EDK14` informatif, non utilisé | Absent |
| Correspondance d'articles | Fiche info client-article KNMT (VD51) | Table `material_mapping` | Logique respectée |
| Conversion d'unités | Unités ISO dans l'IDoc, conversion par la fiche article | Facteur de conversion dans `material_mapping` | Simplifié |
| Disponibilité | ATP : stock, entrées planifiées, délais, règles de contrôle | Stock − réservé, délai minimal de 3 jours | Simplifié |
| Commande client | VA01 : VBAK, VBAP, VBEP, détermination de prix, partenaires | Tables `sales_orders` / `sales_order_items` | Simplifié |
| Confirmation | Message BA00, média 6 → ORDRSP | `send_ordrsp()` | Logique respectée |
| Traitement entrant ORDRSP | Code de traitement ORDR → `IDOC_INPUT_ORDRSP` | `customer_erp.process_inbound_ordrsp()` | Logique respectée |
| Confirmations fournisseur | EKES, clé de contrôle de confirmation, onglet Confirmations de ME22N | Table `po_confirmations` | Logique respectée |
| Supervision | WE02 / WE05, éventuellement SAP AIF | `monitor.py` (HTML) et option 6 du menu | Logique respectée |
| Retraitement | BD87 | `edi_transport.reprocess_message()` | Logique respectée |
| Test d'un IDoc | WE19 (outil de test) | Tests qui modifient le XML avant transport | Équivalent pédagogique |
| Doublons | Pas de contrôle générique par défaut ; selon le cas : contrôle du n° de commande client en SD, ou contrôle par le middleware | Contrôle émetteur + DOCNUM externe (RG-02) | Choix de conception |

## 2. Ce qu'il faudrait paramétrer dans un vrai projet

| # | Activité | Transaction(s) | Système |
|---|---|---|---|
| 1 | Définir et affecter les systèmes logiques | BD54, SCC4 | A et B |
| 2 | Créer la destination RFC et le port | SM59, WE21 | A et B |
| 3 | Profil partenaire sortant ORDERS (fournisseur, type LI, message NEU) | WE20 | A |
| 4 | Enregistrement de condition du message NEU, média EDI | MN04 / NACE | A |
| 5 | Profil partenaire entrant ORDERS (client, type KU, code ORDE) | WE20 | B |
| 6 | Conversion des partenaires et domaine commercial | VOE4 (EDPAR), VOE2 (EDSDC) | B |
| 7 | Fiches info client-article | VD51 | B |
| 8 | Profil partenaire sortant ORDRSP (client, message BA00) + condition | WE20, VV11 | B |
| 9 | Profil partenaire entrant ORDRSP (fournisseur, code ORDR) | WE20 | A |
| 10 | Clé de contrôle de confirmation sur la fiche info-achat ou le bon de commande | ME12 / ME22N | A |
| 11 | Tests d'intégration | WE19, WE02, BD87 | A et B |

## 3. Ce que le projet démontre, et ce qu'il ne démontre pas

| ✅ Démontré | ❌ Non démontré (exige un vrai SAP) |
|---|---|
| Compréhension des processus P2P et O2C, et de leur articulation | Navigation et paramétrage dans SAP GUI / Fiori |
| Logique ORDERS / ORDRSP, rôle de chaque segment utilisé | Validation des IDocs contre le schéma SAP |
| Règles de mapping : partenaires, articles, unités, dates, prix | Détermination des messages par les conditions |
| Cycle de vie des statuts IDoc et gestion des erreurs | Programmation ABAP (exits, BAdI) |
| Stratégie de test : cas nominaux et cas d'erreur, retraitement | Performances, volumes, sécurité des échanges |
| Rédaction de spécifications, d'un mapping et d'un plan de test | Transport des paramétrages (SE09 / STMS) |
