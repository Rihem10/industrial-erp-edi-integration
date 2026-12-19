# Flux EDI intersociétés ORDERS / ORDRSP — Simulateur d'intégration ERP

> Simulation pédagogique d'un flux EDI **Procure-to-Pay ↔ Order-to-Cash** entre deux systèmes ERP indépendants, inspirée de l'architecture **SAP S/4HANA ALE/EDI** (IDocs ORDERS05 / ORDRSP, logique MM et SD).

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-2_bases-003B57?logo=sqlite&logoColor=white)
![Tests](https://img.shields.io/badge/tests-12%2F12_passed-1f9d55)
![Dependencies](https://img.shields.io/badge/dependencies-none-lightgrey)

> ⚠️ **Projet pédagogique.** Aucun système SAP n'est installé ni configuré. Les messages XML reproduisent la **structure et la logique** du type de base ORDERS05, sans être validés contre un schéma SAP officiel. La correspondance entre le simulateur et un vrai SAP est détaillée dans [`documentation/sap_vs_simulation.md`](documentation/sap_vs_simulation.md).

![Moniteur EDI](documentation/images/monitor.png)
**▶ [Voir le moniteur EDI interactif en ligne](https://rihem10.github.io/industrial-erp-edi-integration/)** : cliquez sur « Details » sous un message pour voir son historique, ses erreurs et son contenu XML.


---

## 1. Le cas métier

**MECATECH Industries** (Sousse) achète des composants industriels à son fournisseur **INDUSPARTS Distribution** (Tunis). Aujourd'hui, la commande part par e-mail, est ressaisie chez le fournisseur et la confirmation revient par téléphone.

Le projet automatise ce flux :

```mermaid
sequenceDiagram
    participant A as ERP A · MECATECH (MM)
    participant EDI as Couche EDI
    participant B as ERP B · INDUSPARTS (SD)
    A->>A: Bon de commande 4500000001 (≈ ME21N)
    A->>EDI: ORDERS (statuts 30 → 03)
    EDI->>B: Réception (statut 64)
    B->>B: Validation · mapping · contrôle de stock (ATP)
    B->>B: Commande client 1000001 (≈ VA01) → statut 53
    B->>EDI: ORDRSP : quantités et dates confirmées
    EDI->>A: Réception (statut 64)
    A->>A: Confirmations par poste (≈ EKES) → statut 53
```

## 2. Fonctionnalités

| Domaine | Fonctionnalités | Équivalent SAP |
|---|---|---|
| ERP A (MM) | Création, envoi et suivi des bons de commande ; réception des confirmations ; avertissement d'écart de prix | ME21N, ME23N, sortie NEU, EKES |
| Messages | XML inspirés d'ORDERS05 : `EDI_DC40`, `E1EDK01`, `E1EDK14`, `E1EDK03`, `E1EDKA1`, `E1EDK02`, `E1EDP01`, `E1EDP20`, `E1EDP19` | ORDERS / ORDRSP |
| Mapping | Partenaires, articles client → fournisseur, unités (BOX → PC), dates | WE20, EDPAR, KNMT (VD51) |
| ERP B (SD) | Validation, contrôle de disponibilité avec réservation, commande client, confirmation totale / partielle / rejet | `IDOC_INPUT_ORDERS`, VA01, ATP, BA00 |
| Supervision | Statuts 30 / 03 / 64 / 53 / 51 / 56 / 68, historique, détail des erreurs, doublons, **retraitement** | WE02, EDIDS, BD87 |
| Qualité | 12 tests d'intégration automatisés + rapport, moniteur HTML | Cahier de recette |

## 3. Démarrage rapide

Prérequis : **Python 3.10 ou plus récent**. Aucune bibliothèque externe.

```bash
git clone https://github.com/Rihem10/industrial-erp-edi-integration.git
cd industrial-erp-edi-integration

python src/main.py scenarios          # charge 7 scénarios métier et ouvre le moniteur HTML
python src/main.py demo               # flux complet d'un bon de commande, étape par étape
python src/main.py                    # menu interactif (13 options)
python tests/test_integration.py      # 12 tests + reports/test_report.md
```

Le guide complet est dans [`documentation/user_guide.md`](documentation/user_guide.md).

## 4. Scénarios testés

| # | Scénario | Résultat attendu |
|---|---|---|
| T1 | Confirmation totale | Bon de commande `CONFIRMED` |
| T2 | Confirmation partielle (8 commandés, stock 5) | 5 confirmés, `PARTIALLY_CONFIRMED` |
| T3 | Rejet (stock 0) | Quantité confirmée 0, `REJECTED` |
| T4 | Article sans correspondance | Statut 51 · ERR-MAT-001 · aucune commande client |
| T5 | Émetteur inconnu | Statut 56 · ERR-PRT-001 |
| T6 | Quantité 0 injectée dans le XML | Statut 51 · ERR-QTY-001 |
| T7 | Date de livraison absente | Statut 51 · ERR-DAT-001 |
| T8 | Message reçu deux fois | Statut 68 · une seule commande client |
| T9 | Erreur → correspondance créée → retraitement | 51 → 53, même DOCNUM |
| T10 | Conversion d'unité | 3 BOX = 300 PC, confirmé en 3 BOX |
| T11 | Écart de prix | Statut 53 + avertissement WRN-PRC-001 |
| T12 | Retraitement interdit (53 ou 68) | Refus |

Résultat : **12 / 12** — voir [`reports/test_report.md`](reports/test_report.md) et le [plan de test](documentation/test_plan.md).

## 5. Architecture

Deux bases SQLite **séparées**, une par ERP : comme deux vrais systèmes, ERP A et ERP B ne communiquent **que** par messages.

```
industrial-erp-edi-integration/
├── database/        schémas SQL des deux ERP + données de référence
├── documentation/   spécifications, architecture, processus, mapping, tests, guide
├── messages/        ports simulés : outbox · inbox · archive · error · samples
├── reports/         rapport de test (+ moniteur HTML généré)
├── src/             12 modules Python (bibliothèque standard uniquement)
└── tests/           tests d'intégration
```

| Module | Rôle |
|---|---|
| `customer_erp.py` | ERP A : bons de commande, envoi ORDERS, réception ORDRSP |
| `supplier_erp.py` | ERP B : réception ORDERS, contrôle de stock, commande client, envoi ORDRSP |
| `edi_generator.py` / `edi_parser.py` | Écriture et lecture des messages ORDERS05 |
| `validation.py` / `mapping_engine.py` | Contrôles des règles de gestion et conversions |
| `edi_transport.py` | Transport, aiguillage par type de message, retraitement (≈ BD87) |
| `error_management.py` | DOCNUM, statuts, erreurs, doublons |
| `monitor.py` | Moniteur HTML (≈ WE02) |

Détails : [`documentation/architecture.md`](documentation/architecture.md).

## 6. Exemple de message (extrait de l'ORDERS)

```xml
<ORDERS05>
  <IDOC BEGIN="1">
    <EDI_DC40 SEGMENT="1">
      <DOCNUM>1000000000000001</DOCNUM>
      <IDOCTYP>ORDERS05</IDOCTYP>
      <MESTYP>ORDERS</MESTYP>
      <SNDPRN>MECCLNT100</SNDPRN>
      <RCVPRN>INDCLNT200</RCVPRN>
    </EDI_DC40>
    <E1EDKA1 SEGMENT="1"><PARVW>AG</PARVW><PARTN>100210</PARTN></E1EDKA1>
    <E1EDK02 SEGMENT="1"><QUALF>001</QUALF><BELNR>4500000001</BELNR></E1EDK02>
    <E1EDP01 SEGMENT="1">
      <POSEX>000010</POSEX><MENGE>100</MENGE><MENEE>PC</MENEE>
      <E1EDP20 SEGMENT="1"><WMENG>100</WMENG><EDATU>20270102</EDATU></E1EDP20>
      <E1EDP19 SEGMENT="1"><QUALF>001</QUALF><IDTNR>MEC-RLT-6205</IDTNR></E1EDP19>
    </E1EDP01>
  </IDOC>
</ORDERS05>
```

Messages complets : [`ORDERS05_sample.xml`](messages/samples/ORDERS05_sample.xml) · [`ORDRSP_sample.xml`](messages/samples/ORDRSP_sample.xml).

## 7. Documentation

| Document | Contenu |
|---|---|
| [Spécifications fonctionnelles](documentation/functional_specifications.md) | Contexte, AS-IS / TO-BE, données de référence, 16 règles de gestion, statuts, codes d'erreur |
| [Architecture](documentation/architecture.md) | Composants, modèle de données, cycle de vie des messages, choix techniques |
| [Flux de processus](documentation/process_flow.md) | Diagrammes de séquence, logigrammes, RACI |
| [Mapping EDI](documentation/edi_mapping.xlsx) | Champ par champ : source, cible, règle, référence SAP ([version CSV](documentation/edi_mapping.csv)) |
| [Plan de test](documentation/test_plan.md) | Stratégie, cas de test, traçabilité règles ↔ tests |
| [Guide utilisateur](documentation/user_guide.md) | Installation, menu, procédure de support |
| [SAP réel ↔ simulation](documentation/sap_vs_simulation.md) | Ce qui est simulé et ce qu'exigerait un vrai SAP S/4HANA |

## 8. Limites et évolutions

Hors périmètre : modification de commande (ORDCHG), avis d'expédition (DESADV), facture (INVOIC), ATP complet, validation XSD, sécurité du transport (AS2, SFTP). Ces évolutions sont décrites dans l'architecture.

---

**Auteur :** Rihem Ben Othmen — élève ingénieur en génie industriel, ENIB · Projet portfolio préparé pour le sujet de PFE *« Conception et mise en œuvre d'un flux EDI intersociétés par IDocs ORDERS / ORDRSP entre deux systèmes SAP S/4HANA »*.
