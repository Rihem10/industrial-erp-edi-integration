# SAP réel ↔ simulation

| Élément | Valeur |
|---|---|
| Document | Ce qui est simulé, ce qui exigerait un vrai SAP S/4HANA |
| Version | 1.3 |
| Date | 24/12/2026 |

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
| Disponibilité | ATP : stock, entrées planifiées, délais, règles de contrôle | Stock − réservé, délai minimal de 3 jours, délai de réapprovisionnement par article | Simplifié |
| Échéances | Plusieurs échéances par poste (VBEP), renvoyées dans plusieurs `E1EDP20` ; plusieurs lignes de confirmation (EKES) chez le client | Jusqu'à 2 échéances par poste (disponible + reliquat), 2 segments `E1EDP20`, 2 lignes dans `po_confirmations` | Logique respectée |
| Commande client | VA01 : VBAK, VBAP, VBEP, détermination de prix, partenaires | Tables `sales_orders` / `sales_order_items` | Simplifié |
| Confirmation | Message BA00, média 6 → ORDRSP | `send_ordrsp()` | Logique respectée |
| Traitement entrant ORDRSP | Code de traitement ORDR → `IDOC_INPUT_ORDRSP` | `customer_erp.process_inbound_ordrsp()` | Logique respectée |
| Confirmations fournisseur | EKES, clé de contrôle de confirmation, onglet Confirmations de ME22N | Table `po_confirmations` | Logique respectée |
| Écarts à la confirmation | Avec une clé de contrôle de confirmation, SAP compare quantités, prix et dates à des tolérances ; hors tolérance, il avertit et ne met pas à jour le document d'achat | Toute confirmation est enregistrée ; l'écart produit un avertissement | Simplifié |
| Supervision | WE02 / WE05, éventuellement SAP AIF | `monitor.py` (HTML) et option 6 du menu | Logique respectée |
| Retraitement | BD87 | `edi_transport.reprocess_message()` | Logique respectée |
| Test d'un IDoc | WE19 (outil de test) | Tests qui modifient le XML avant transport | Équivalent pédagogique |
| Doublons | Pas de contrôle générique par défaut ; selon le cas : contrôle du n° de commande client en SD, ou contrôle par le middleware | Contrôle émetteur + DOCNUM externe (RG-02) | Choix de conception |

## 2. Ce qu'il faudrait paramétrer dans un vrai projet

> Le détail (valeurs, ordre, points à valider, script de recette) se trouve dans l'[étude de cas 1 – Dossier de paramétrage ALE/EDI](../etudes-de-cas/01_dossier_parametrage_ale_edi.md). La procédure de support est dans l'[étude de cas 2](../etudes-de-cas/02_runbook_incidents_idoc.md).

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
| Cycle de vie des statuts IDoc et gestion des erreurs | Programmation ABAP en conditions réelles : du code est **illustré** dans l'[étude de cas 3](../etudes-de-cas/abap/README.md), mais non compilé |
| Stratégie de test : cas nominaux et cas d'erreur, retraitement | Performances, volumes, sécurité des échanges |
| Rédaction de spécifications, d'un mapping et d'un plan de test | Transport des paramétrages (SE09 / STMS) |

## 4. Conformité du format des messages avec ORDERS05

Le format est **inspiré** d'ORDERS05 : il reprend les vrais noms de segments et de champs, mais en sous-ensemble et sans validation contre le schéma officiel. Ce tableau dit précisément ce qui est repris et ce qui est simplifié.

| Élément | Dans le simulateur | Niveau |
|---|---|---|
| Structure XML | Racine `ORDERS05`, élément `IDOC BEGIN="1"`, attribut `SEGMENT="1"` sur chaque segment, comme le format XML des IDocs | Repris |
| Enregistrement de contrôle | `EDI_DC40` avec `TABNAM`, `DOCNUM`, `DIRECT`, `IDOCTYP`, `MESTYP`, `SNDPOR`, `SNDPRT`, `SNDPRN`, `RCVPOR`, `RCVPRT`, `RCVPRN`, `CREDAT`, `CRETIM` | Noms repris, sous-ensemble des champs |
| Noms des segments | `E1EDK01`, `E1EDK14`, `E1EDK03`, `E1EDKA1`, `E1EDK02`, `E1EDP01`, `E1EDP20`, `E1EDP19` | Repris |
| Noms des champs | `BELNR`, `CURCY`, `QUALF`, `ORGID`, `IDDAT`, `DATUM`, `PARVW`, `PARTN`, `NAME1`, `POSEX`, `MENGE`, `MENEE`, `VPREI`, `PEINH`, `NETWR`, `WMENG`, `EDATU`, `IDTNR`, `KTEXT` | Repris |
| Qualifiants | `E1EDK14` 008 · `E1EDK03` 012 et 002 · `E1EDK02` 001 et 002 · `E1EDP19` 001 et 002 · partenaires AG et LF | Usage courant, à confirmer dans la documentation de l'IDoc du système cible |
| Segments présents | 8 segments utiles au scénario. Absents : taxes, conditions de prix détaillées, textes, adresses complètes, etc. | Simplifié |
| Numérotation des segments | Absente (dans SAP, chaque enregistrement de données porte son numéro et son niveau hiérarchique) | Simplifié |
| Longueur des champs | Valeurs libres (dans SAP, chaque champ a une longueur fixe définie par le segment) | Simplifié |
| Unités | Unités internes `PC` / `BOX` (un IDoc échange en général des codes ISO, par exemple `PCE` pour la pièce) | Simplifié |
| `DIRECT` | Toujours `1` (sortant) dans le fichier ; le système récepteur ne le réécrit pas | Simplifié |
| Validation | Contrôles de structure et de règles de gestion dans `validation.py`, sans schéma XSD | Remplacé |

**Dans un vrai projet**, on récupérerait la définition exacte du type de base sur le système cible (documentation de l'IDoc dans **WE60**, qui permet aussi d'obtenir son schéma XML), puis on validerait les messages contre ce schéma et on testerait avec **WE19**. Ce schéma n'est pas reproduit ici : il appartient à SAP et se génère depuis un système sous licence.

## 5. Sources SAP consultées

| Sujet | Source |
|---|---|
| ORDERS sortant : NEU, application EF, code ME10, partenaire LI / LF | [SAP Help : Sending a Purchase Order via EDI](https://help.sap.com/saphelp_erp2005/helpdata/EN/dc/6b7c9f43d711d1893e0000e8323c4f/content.htm) |
| ORDERS entrant : code ORDE, partenaire KU, ou LS si l'IDoc vient d'un SAP par tRFC | [SAP Help : EDI Inbound Processing, Sales Order](https://help.sap.com/saphelp_470/helpdata/en/dc/6b7cac43d711d1893e0000e8323c4f/content.htm) |
| ORDRSP sortant : code SD10, partenaire KU / SP | [SAP Help : outbound order confirmation](https://help.sap.com/saphelp_470/helpdata/en/cf/ab3827940311d295e600a0c9306667/content.htm) |
| ORDRSP entrant : code ORDR, clé de confirmation, tolérances | [SAP Help : acknowledgment via EDI](https://help.sap.com/saphelp_470/helpdata/en/aa/38b05e61c711d2b459006094b9476a/content.htm) |
| Ports, profils et conditions dans S/4HANA | [SAP PRESS Blog](https://blog.sap-press.com/configure-edi-interfaces-with-mm-in-sap-s4hana) |

Les pages SAP Help citées décrivent des versions antérieures à S/4HANA : à confirmer sur le système cible.
