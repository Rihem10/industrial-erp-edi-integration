# Architecture Technique
## Flux EDI intersociétés ORDERS / ORDRSP — Simulateur d'intégration ERP

| Élément | Valeur |
|---|---|
| Document | Architecture technique |
| Version | 1.1 |
| Date | 18/12/2026 |
| Document lié | [Spécifications fonctionnelles](functional_specifications.md) |

> ⚠️ Simulation pédagogique : les composants ci-dessous reproduisent la **logique** de l'architecture ALE/EDI de SAP, sans aucune installation SAP réelle. Voir la section 9.

---

## 1. Principes d'architecture

| # | Principe | Justification |
|---|---|---|
| P1 | **Deux systèmes indépendants** : une base de données par ERP | Reproduit la réalité de deux systèmes S/4HANA distincts. Aucun système ne lit la base de l'autre. |
| P2 | **Communication uniquement par messages** | Comme en EDI réel, ERP A et ERP B n'échangent que des fichiers XML. |
| P3 | **Traçabilité complète** | Chaque message a un numéro unique (DOCNUM) et un historique de statuts, comme les tables EDIDC et EDIDS. |
| P4 | **Données de paramétrage en base** | Partenaires, correspondances d'articles et stocks sont des données, pas du code (équivalent du customizing et des données de base). |
| P5 | **Tout ou rien** | Un message est entièrement validé avant la création de tout document. |
| P6 | **Zéro dépendance externe** | Bibliothèque standard Python uniquement : installation simple et reproductible. |

---

## 2. Vue d'ensemble

```mermaid
flowchart LR
    subgraph A["ERP A — MECATECH (Client / MM)"]
        A1[customer_erp.py]
        A2[(erp_customer.db)]
        A1 <--> A2
    end

    subgraph EDI["Couche EDI (simulation ALE/EDI)"]
        G[edi_generator.py]
        P[edi_parser.py]
        V[validation.py]
        M[mapping_engine.py]
        E[error_management.py]
        OUT[/messages/outbox/]
        IN[/messages/inbox/]
        ARC[/messages/archive/]
        ERR[/messages/error/]
    end

    subgraph B["ERP B — INDUSPARTS (Fournisseur / SD)"]
        B1[supplier_erp.py]
        B2[(erp_supplier.db)]
        B1 <--> B2
    end

    A1 -- "1. ORDERS" --> G --> OUT --> IN
    IN --> P --> V --> M --> B1
    B1 -- "2. ORDRSP" --> G
    IN -. "ORDRSP" .-> A1
    V -. erreurs .-> E --> ERR
    B1 -. succès .-> ARC
```

---

## 3. Composants

| Fichier | Rôle | Équivalent SAP |
|---|---|---|
| `src/config.py` | Chemins, codes de statut, codes d'erreur, paramètres (délai minimal de 3 jours) | Customizing |
| `src/db.py` | Connexion aux deux bases SQLite, initialisation des schémas | Couche base de données |
| `src/customer_erp.py` | Création du bon de commande, envoi ORDERS, réception ORDRSP, mise à jour des confirmations | ME21N, sortie NEU, `IDOC_INPUT_ORDRSP` |
| `src/supplier_erp.py` | Réception ORDERS, contrôle de disponibilité, commande client, envoi ORDRSP | `IDOC_INPUT_ORDERS`, VA01, ATP, sortie BA00 |
| `src/edi_generator.py` | Construction des XML ORDERS et ORDRSP (segments ORDERS05) | Construction de l'IDoc sortant |
| `src/edi_parser.py` | Lecture d'un XML et conversion en structure Python | Lecture des enregistrements de données (EDID4) |
| `src/validation.py` | Contrôles de structure et règles de gestion (RG-01 à RG-08) | Contrôles du module fonction entrant |
| `src/mapping_engine.py` | Conversion des partenaires, articles, unités et dates | EDPAR, KNMT, conversion d'unités |
| `src/error_management.py` | Numérotation DOCNUM, statuts, historique, détail des erreurs, détection des doublons | EDIDC, EDIDS |
| `src/edi_transport.py` | Transfert outbox → inbox, aiguillage par type de message, **retraitement** | Port, profil partenaire WE20, **BD87** |
| `src/monitor.py` | Tableau de bord HTML : indicateurs, messages, historiques, erreurs, contenu XML | WE02 / WE05 |
| `src/main.py` | Menu interactif (14 options), démonstration, chargement des scénarios | Écran utilisateur (SAP GUI) |
| `tests/test_integration.py` | 20 tests d'intégration automatisés (T1 à T20) + rapport Markdown, lancés aussi par GitHub Actions | Cahier de recette |
| `docs/index.html` | Simulateur web : moteur JavaScript séparé de l'affichage, sans serveur ni dépendance | Démonstration |
| `tests/test_web_engine.js` | Vérifie que le moteur web donne le résultat attendu pour les mêmes 20 scénarios | Cahier de recette |

---

## 4. Arborescence du dépôt

```
industrial-erp-edi-integration/
├── README.md
├── requirements.txt              # aucune dépendance externe
├── .gitignore                    # exclut *.db, __pycache__, messages générés
├── documentation/
│   ├── functional_specifications.md
│   ├── architecture.md
│   ├── process_flow.md
│   ├── edi_mapping.csv / .xlsx
│   ├── images/monitor.png
│   ├── sap_vs_simulation.md
│   ├── test_plan.md
│   └── user_guide.md
├── database/
│   ├── schema_customer.sql
│   ├── schema_supplier.sql
│   ├── seed_customer.sql
│   └── seed_supplier.sql
├── .github/workflows/tests.yml    # tests automatiques à chaque push (GitHub Actions)
├── data/                         # bases générées (non versionnées)
├── messages/
│   ├── samples/                  # ORDERS05_sample.xml, ORDRSP_sample.xml (versionnés)
│   ├── outbox/  inbox/           # ports simulés
│   └── archive/ error/
├── reports/                      # test_report.md (versionné) + monitor.html (généré)
├── src/                          # 12 modules Python
├── docs/index.html               # simulateur web autonome, publié par GitHub Pages
└── tests/                        # test_integration.py (Python), test_web_engine.js (web)
```

---

## 5. Architecture des données

### 5.1 ERP A — `erp_customer.db`

| Table | Contenu | Équivalent SAP |
|---|---|---|
| `suppliers` | Fournisseurs, numéro de compte chez le fournisseur, partenaire EDI | LFA1 (données générales) et LFM1 (achats), champ LFM1-EIKTO |
| `materials` | Articles du client | MARA |
| `purchase_orders` | En-têtes des bons de commande | EKKO |
| `purchase_order_items` | Postes des bons de commande | EKPO |
| `po_confirmations` | Confirmations reçues par poste | EKES |
| `edi_messages` | En-tête de chaque message envoyé ou reçu | EDIDC |
| `message_status_log` | Historique des statuts | EDIDS |
| `integration_errors` | Détail des erreurs (code, segment, champ) | Textes des statuts EDIDS |

```mermaid
erDiagram
    suppliers ||--o{ purchase_orders : "reçoit"
    purchase_orders ||--|{ purchase_order_items : "contient"
    materials ||--o{ purchase_order_items : "commandé dans"
    purchase_order_items ||--o{ po_confirmations : "confirmé par"
    purchase_orders ||--o{ edi_messages : "référencé par"
    edi_messages ||--|{ message_status_log : "historique"
    edi_messages ||--o{ integration_errors : "erreurs"
```

### 5.2 ERP B — `erp_supplier.db`

| Table | Contenu | Équivalent SAP |
|---|---|---|
| `customers` | Clients | KNA1 |
| `edi_partners` | Partenaires EDI autorisés | Profil partenaire WE20 |
| `partner_mapping` | Numéro externe → client interne | EDPAR |
| `materials` | Articles du fournisseur, prix, stock | MARA + conditions de prix + stock |
| `material_mapping` | Article client → article fournisseur, conversion d'unité | KNMT (VD51) |
| `sales_orders` | En-têtes des commandes client | VBAK |
| `sales_order_items` | Postes : quantités commandées, confirmées et en reliquat (2 échéances au plus) | VBAP + échéances VBEP |
| `edi_messages` / `message_status_log` / `integration_errors` | Même rôle que dans ERP A | EDIDC / EDIDS |

```mermaid
erDiagram
    customers ||--o{ partner_mapping : "identifié par"
    customers ||--o{ material_mapping : "possède"
    materials ||--o{ material_mapping : "correspond à"
    customers ||--o{ sales_orders : "passe"
    sales_orders ||--|{ sales_order_items : "contient"
    materials ||--o{ sales_order_items : "vendu dans"
    edi_messages ||--o| sales_orders : "crée"
    edi_messages ||--|{ message_status_log : "historique"
    edi_messages ||--o{ integration_errors : "erreurs"
```

### 5.3 Numérotation des messages et détection des doublons

Comme dans SAP, **chaque système attribue son propre DOCNUM** à un message :

| Champ | Rôle |
|---|---|
| `docnum` | Numéro local du message dans le système qui le stocke (préfixe 1 dans ERP A, 2 dans ERP B) |
| `external_docnum` | Pour un message entrant : DOCNUM attribué par l'émetteur |

Un message entrant est un **doublon** si le couple (`sender_partner`, `external_docnum`) a déjà été reçu. Le doublon est quand même enregistré, au statut 68, pour garder la trace de la tentative.

> Les scripts SQL complets se trouvent dans le dossier `database/`.

---

## 6. Format des messages

### 6.1 Structure commune (type de base ORDERS05)

```
IDOC
├── EDI_DC40      Enregistrement de contrôle (DOCNUM, MESTYP, IDOCTYP, émetteur, destinataire)
├── E1EDK01       En-tête : devise, numéro de document
├── E1EDK14       Organisation (organisation commerciale)
├── E1EDK03       Dates d'en-tête (qualifiant 002 = date de livraison souhaitée)
├── E1EDKA1       Partenaires (AG = donneur d'ordre, LF = fournisseur)
├── E1EDK02       Références (qualifiant 001 = numéro du bon de commande client)
└── E1EDP01       Poste (n), répétable
    ├── E1EDP19   Article (001 = code client, 002 = code fournisseur)
    └── E1EDP20   Échéance : quantité, date
```

### 6.2 Différences ORDERS / ORDRSP

| Élément | ORDERS (A → B) | ORDRSP (B → A) |
|---|---|---|
| `MESTYP` | ORDERS | ORDRSP |
| `IDOCTYP` | ORDERS05 | ORDERS05 (même type de base) |
| `E1EDK02` | 001 = numéro du bon de commande | 001 = bon de commande + référence de la commande client |
| `E1EDP20` | Quantité et date **demandées** | Quantité et date **confirmées** |
| Prix | Prix du bon de commande | Prix confirmé (tarif du fournisseur) |

Des exemples XML complets seront produits au **Jour 3**.

---

## 7. Cycle de vie d'un message

```mermaid
stateDiagram-v2
    [*] --> S30: génération (sortant)
    S30 --> S03: dépôt dans outbox
    S03 --> S64: réception dans inbox
    S64 --> S53: contrôles OK, document créé
    S64 --> S51: erreur de données
    S64 --> S56: partenaire inconnu
    S64 --> S68: doublon
    S51 --> S53: retraitement après correction
    S56 --> S53: retraitement après création du partenaire
    S53 --> [*]
    S68 --> [*]
```

| Statut | Libellé | Fichier déplacé vers |
|---|---|---|
| 30 | Prêt à l'envoi | — |
| 03 | Transmis au port | `outbox/` |
| 64 | Reçu, prêt à être traité | `inbox/` |
| 53 | Traité avec succès | `archive/` |
| 51 / 56 | Erreur retraitable | `error/` |
| 68 | Erreur définitive (doublon) | `error/` |

---

## 8. Choix technologiques

| Besoin | Choix | Alternative écartée | Raison |
|---|---|---|---|
| Langage | Python 3.14 | Java, ABAP | Rapide à apprendre, lisible, bibliothèque standard riche |
| Base de données | SQLite (`sqlite3`) | MySQL | Aucun serveur à installer, un fichier par ERP |
| XML | `xml.etree.ElementTree` | lxml | Inclus dans Python ; lxml n'apporterait que la validation XSD, sans schéma SAP disponible |
| Transport | Répertoires locaux | API REST, SFTP | Reproduit un port fichier SAP, sans infrastructure |
| Tests | `unittest` | pytest | Inclus dans Python |
| Supervision | Rapport HTML généré | Power BI, application web | Lisible dans n'importe quel navigateur, sans dépendance |
| Interface | Menu en ligne de commande | Application web | Le poste est fonctionnel : l'effort va au processus, pas à l'interface |
| Versionnage | Git + GitHub | — | Standard professionnel, portfolio public |

---

## 9. Limites et équivalent dans un environnement SAP réel

| Dans le simulateur | Dans un projet SAP S/4HANA réel |
|---|---|
| Fichiers XML dans des dossiers | IDocs transmis par port tRFC/fichier (WE21) ou via un middleware (SAP Integration Suite, PI/PO) |
| Table `edi_partners` | Profils partenaires WE20 (types LS/LI/KU, codes de traitement ORDE/ORDR) |
| Relation fixe A ↔ B | Modèle de distribution BD64, systèmes logiques BD54 |
| Message envoyé par une fonction | Détermination de message (NEU/BA00, média 6) via les conditions de sortie |
| Contrôle de stock simple | ATP complet (stock, entrées planifiées, délais de réapprovisionnement) |
| Validation personnalisée | Contrôles standard de `IDOC_INPUT_ORDERS`, exits et BAdI éventuels |
| Rapport HTML | WE02, WE05, BD87, SAP Application Interface Framework (AIF) |

---

## 10. Évolutions possibles

| Évolution | Message SAP |
|---|---|
| Modification et annulation de commande | ORDCHG |
| Avis d'expédition | DESADV |
| Facture fournisseur | INVOIC |
| Confirmation partielle avec seconde échéance | ORDRSP à plusieurs E1EDP20 |
| Tableau de bord des indicateurs EDI | Export CSV → Power BI |
