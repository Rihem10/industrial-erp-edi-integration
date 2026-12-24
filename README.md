# Flux EDI intersociétés ORDERS / ORDRSP — Simulateur d'intégration ERP

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
[![tests](https://github.com/Rihem10/industrial-erp-edi-integration/actions/workflows/tests.yml/badge.svg)](https://github.com/Rihem10/industrial-erp-edi-integration/actions/workflows/tests.yml)
![Dependencies](https://img.shields.io/badge/dependencies-none-lightgrey)
![Type](https://img.shields.io/badge/projet-p%C3%A9dagogique-orange)

**Le problème.** Une entreprise industrielle (MECATECH) envoie ses bons de commande par e-mail à son fournisseur (INDUSPARTS), qui les ressaisit ; les confirmations reviennent par téléphone et ne sont jamais enregistrées chez le client.

**Le résultat.** Un simulateur qui automatise ce flux entre deux ERP indépendants, sur le modèle SAP S/4HANA ALE/EDI : bon de commande (logique MM) → message **ORDERS** → commande client et contrôle du stock (logique SD) → confirmation **ORDRSP** → mise à jour du bon de commande, avec gestion des erreurs, retraitement et supervision.

**▶ [Essayer le simulateur en ligne](https://rihem10.github.io/industrial-erp-edi-integration/)** : créez des bons de commande, provoquez des erreurs, corrigez et retraitez. Tout repart à zéro à chaque visite.

![Suivi du flux dans le simulateur web](documentation/images/suivi_flux.png)

> ⚠️ **Simulation pédagogique.** Aucun système SAP n'est installé ni configuré. Les messages XML reprennent les noms de segments et de champs d'ORDERS05, sans validation contre le schéma SAP officiel. Ce qui est simulé et ce qu'exigerait un vrai SAP : [`sap_vs_simulation.md`](documentation/sap_vs_simulation.md).

### Simulateur + 3 études de cas SAP

| Partie | Ce qu'elle montre |
|---|---|
| **Simulateur** (ce dépôt) | La logique complète du flux : messages ORDERS05, mapping, contrôle de stock, confirmations, erreurs, retraitement, 20 tests automatisés |
| **[Étude de cas 1 – Paramétrage ALE/EDI](etudes-de-cas/01_dossier_parametrage_ale_edi.md)** | Ce qu'il faudrait paramétrer dans SAP S/4HANA : systèmes logiques, ports, sorties NEU / BA00, profils partenaires WE20, codes ORDE / ORDR, correspondances, script de recette |
| **[Étude de cas 2 – Runbook des incidents IDoc](etudes-de-cas/02_runbook_incidents_idoc.md)** | Comment le support diagnostique, corrige et retraite 11 incidents types (statuts 02, 30, 56, 51, 64, doublons…) |
| **[Étude de cas 3 – ABAP](etudes-de-cas/abap/README.md)** | Rapport ALV de supervision des IDocs en erreur et classe de règles de contrôle avec tests ABAP Unit (code illustratif, non exécuté) |

Correspondance avec les activités d'un sujet « flux EDI ORDERS / ORDRSP » : [`etudes-de-cas/README.md`](etudes-de-cas/README.md).

## Objectifs

- Montrer comment un bon de commande du système A devient une commande client dans le système B, sans ressaisie.
- Suivre une donnée à travers trois niveaux : donnée SAP, segment IDoc, écriture XML.
- Détecter les erreurs avant de créer un document, puis les corriger et relancer le flux.
- Documenter le tout comme sur un projet : spécification, mapping, plan de test, guide.

## Démonstration en 5 minutes

| Étape | Dans le simulateur web | Ce que l'on montre |
|---|---|---|
| 1 | **Accueil**, démo « Flux normal » | La chaîne complète et les statuts |
| 2 | **Suivi du flux** | Chaque document, puis demandé contre confirmé |
| 3 | **Mapping**, exemple « Conversion d'unité » | 3 BOX chez A deviennent 300 PC chez B |
| 4 | **Accueil**, démo « Erreur et retraitement » | Une erreur 51, sa cause, sa correction |
| 5 | **Tests**, « Exécuter les tests » | 20 résultats obtenus comparés aux résultats attendus |

## Réalisé, simulé, possible avec un vrai SAP

| Réalisé | Simulé | Possible avec un vrai SAP |
|---|---|---|
| Deux applications Python séparées, une base chacune | Les deux systèmes SAP et les deux sociétés | Créer le bon de commande dans ME21N |
| Messages XML structurés sur ORDERS05 | Transport par dossiers ou en mémoire, sans tRFC | Paramétrer ports et profils partenaires (WE21, WE20) |
| Contrôles, mapping, commande client, confirmation | Sorties NEU et BA00, profils partenaires | Valider les segments (WE60) et tester (WE19) |
| Statuts, retraitement, renvoi corrigé | Disponibilité (stock moins réservé, plus un délai) | Suivre et retraiter de vrais IDocs (WE02, BD87) |
| 20 tests automatisés, documentation | Codes `ERR-` et `WRN-`, propres au projet | Ajouter ORDCHG, DESADV, INVOIC |

<!-- À COMPLÉTER par l'auteur si souhaité : formation, période du projet, contact, outils d'assistance utilisés (IA comprise). -->

---

## Démarrage rapide

Prérequis : Python 3.10 ou plus récent (testé avec 3.14). Aucune bibliothèque à installer.

```bash
git clone https://github.com/Rihem10/industrial-erp-edi-integration.git
cd industrial-erp-edi-integration

python src/main.py scenarios          # 7 scénarios métier + ouverture du moniteur HTML
python src/main.py demo               # un bon de commande suivi étape par étape
python src/main.py                    # menu interactif (14 options)
python tests/test_integration.py      # 20 tests + reports/test_report.md
node tests/test_web_engine.js         # mêmes 20 scénarios, moteur web
```

## Le flux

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

## Ce que le projet couvre

| Domaine | Fonctionnalités | Équivalent SAP |
|---|---|---|
| ERP A (MM) | Bons de commande, envoi ORDERS, réception des confirmations, avertissements d'écart de prix et de date | ME21N, ME23N, sortie NEU, EKES |
| Messages | XML inspirés d'ORDERS05 : `EDI_DC40`, `E1EDK01`, `E1EDK14`, `E1EDK03`, `E1EDKA1`, `E1EDK02`, `E1EDP01`, `E1EDP20`, `E1EDP19` | ORDERS / ORDRSP |
| Mapping | Partenaires, articles client → fournisseur, unités (BOX → PC), dates | WE20, EDPAR, KNMT (VD51) |
| ERP B (SD) | Validation, contrôle de disponibilité avec réservation, commande client, confirmation totale / partielle / rejet, **reliquat en 2ᵉ échéance** | `IDOC_INPUT_ORDERS`, VA01, ATP, VBEP, BA00 |
| Supervision | Statuts 30 / 03 / 64 / 53 / 51 / 56 / 68, historique, détail des erreurs, doublons, **retraitement** | WE02, EDIDS, BD87 |
| Décisions métier | Qui traite une confirmation partielle, un rejet, un écart de prix, une date décalée ; quand une commande est « confirmée » | [Spécifications, 7.1 et 7.2](documentation/functional_specifications.md) |

## Scénarios testés : 20 / 20

Les tests sont lancés automatiquement par GitHub à chaque envoi de code (Python 3.10 et 3.14) : voir le badge **tests** ci-dessus et l'onglet [Actions](https://github.com/Rihem10/industrial-erp-edi-integration/actions).


| # | Scénario | Résultat attendu |
|---|---|---|
| T1 | Confirmation totale | Bon de commande `CONFIRMED` |
| T2 | Confirmation partielle (50 commandés, stock 40, pas de réapprovisionnement) | 40 confirmés, `PARTIALLY_CONFIRMED` |
| T3 | Rejet (stock 0) | Quantité confirmée 0, `REJECTED` |
| T4 | Article sans correspondance | 51 · ERR-MAT-001 · aucune commande client |
| T5 | Émetteur inconnu | 56 · ERR-PRT-001 |
| T6 | Quantité 0 injectée dans le XML | 51 · ERR-QTY-001 |
| T7 | Date de livraison absente | 51 · ERR-DAT-001 |
| T8 | Message reçu deux fois | 68 · une seule commande client |
| T9 | Erreur → correspondance créée → retraitement | 51 → 53, même DOCNUM |
| T10 | Conversion d'unité | 3 BOX = 300 PC, confirmé en 3 BOX |
| T11 | Écart de prix | 53 + WRN-PRC-001 |
| T12 | Retraitement interdit (53 ou 68) | Refus |
| T13 | Date confirmée plus tardive que la date demandée | 53 + WRN-DAT-001 |
| T14 | Reliquat (8 commandés, stock 5, réapprovisionnement en 21 jours) | 2 échéances : 5 maintenant + 3 plus tard, `CONFIRMED` |
| T15 | Segment d'en-tête absent | 51 · ERR-STR-001 |
| T16 | Client inconnu | 51 · ERR-PRT-002 |
| T17 | Date de livraison passée | 51 · ERR-DAT-002 |
| T18 | ORDRSP qui cite un bon de commande inexistant | 51 · ERR-PO-001 · bon de commande inchangé |
| T19 | Échec technique puis retraitement | 51 · ERR-SYS-001 sans document partiel, puis 53 |
| T20 | Erreur dans le message : correction à la source | Ancien message 68, nouveau 53, une seule commande client |

Rapport : [`reports/test_report.md`](reports/test_report.md) · Traçabilité besoin → exigence → règle → test : [plan de test](documentation/test_plan.md).

## Architecture

Deux bases SQLite **séparées**, une par ERP : comme deux vrais systèmes, ERP A et ERP B ne communiquent **que** par messages.

| Module | Rôle |
|---|---|
| `customer_erp.py` | ERP A : bons de commande, envoi ORDERS, réception ORDRSP |
| `supplier_erp.py` | ERP B : réception ORDERS, contrôle de stock, commande client, envoi ORDRSP |
| `edi_generator.py` / `edi_parser.py` | Écriture et lecture des messages ORDERS05 |
| `validation.py` / `mapping_engine.py` | Règles de gestion et conversions |
| `edi_transport.py` | Transport, aiguillage par type de message, retraitement (≈ BD87) |
| `error_management.py` / `monitor.py` | Statuts, erreurs, doublons ; moniteur HTML (≈ WE02) |

## Documentation

| Document | Contenu |
|---|---|
| [Spécifications fonctionnelles](documentation/functional_specifications.md) | AS-IS / TO-BE, données de référence, 19 règles de gestion, **décisions métier**, statuts, codes d'erreur |
| [Flux de processus](documentation/process_flow.md) | Diagrammes de séquence, logigrammes, RACI |
| [Mapping EDI](documentation/edi_mapping.xlsx) | Champ par champ : source, cible, règle, référence SAP ([CSV](documentation/edi_mapping.csv)) |
| [Plan de test](documentation/test_plan.md) | Cas de test, matrice de traçabilité, stratégie d'erreurs |
| [Architecture](documentation/architecture.md) | Composants, modèle de données, cycle de vie des messages |
| [SAP réel ↔ simulation](documentation/sap_vs_simulation.md) | Correspondance objet par objet, paramétrage d'un vrai projet, **conformité du format ORDERS05** |
| [Guide utilisateur](documentation/user_guide.md) | Installation, menu, procédure de support |
| [Études de cas SAP](etudes-de-cas/README.md) | Paramétrage ALE/EDI, runbook des incidents IDoc, ABAP |

## Limites et évolutions

Hors périmètre : modification de commande (ORDCHG), avis d'expédition (DESADV), facture (INVOIC), ORDRSP successives pour une même commande, ATP complet, validation XSD, sécurité du transport (AS2, SFTP).

---

## Notions à approfondir

Sujets cités ou étudiés dans le projet, mais pas pratiqués sur un système SAP : paramétrage dans SAP GUI et Fiori, profils partenaires et ports réels, gestion des sorties (NACE, BRFplus), clés de confirmation et tolérances, ABAP et débogage d'IDocs, SAP Integration Suite, EDIFACT.

---

**Auteur :** Rihem Ben Othmen 
