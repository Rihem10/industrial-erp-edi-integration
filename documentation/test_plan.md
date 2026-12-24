# Plan de test d'intégration

| Élément | Valeur |
|---|---|
| Document | Plan de test et cahier de recette |
| Version | 1.3 |
| Date | 24/12/2026 |
| Script | `tests/test_integration.py` |
| Rapport | [`reports/test_report.md`](../reports/test_report.md) |

---

## 1. Objectif et périmètre

Vérifier de bout en bout que le flux ORDERS / ORDRSP :
- crée les bons documents (commande client, confirmations) dans les cas nominaux ;
- **ne crée aucun document** quand un message est invalide, et le signale avec le bon statut et le bon code d'erreur ;
- permet de corriger et de **retraiter** un message en erreur.

## 2. Stratégie

| Principe | Mise en œuvre |
|---|---|
| Tests de bout en bout | Chaque test exécute le vrai flux : ERP A → couche EDI → ERP B → couche EDI → ERP A |
| Indépendance | Chaque test repart d'un environnement vierge (bases + dossiers des messages) |
| Erreurs réalistes | Le XML est modifié **après** sa génération, comme le ferait un émetteur externe mal paramétré (ERP A refuse ces erreurs à la saisie) — équivalent pédagogique de WE19 |
| Automatisation | `unittest` (bibliothèque standard), exécution en moins de 5 secondes |
| Traçabilité | Chaque test porte l'identifiant du scénario (T1 à T20) des spécifications |

## 3. Données de test

| Article client | Article fournisseur | Stock | Rôle |
|---|---|---|---|
| MEC-RLT-6205 | IND-BRG-6205 | 500 | Cas nominal |
| MEC-MOT-075 | IND-MTR-075 | 5 (réappro. 21 j) | Reliquat en 2ᵉ échéance |
| MEC-VRN-D50 | IND-CYL-50200 | 40 | Confirmation partielle |
| MEC-CRR-A40 | IND-BLT-A40 | 0 | Rejet |
| MEC-CPT-IND8 | IND-SNS-M8PNP | 120 | Écart de prix (60,000 / 62,500) |
| MEC-JNT-T25 | IND-SEL-O25 | 2 000 | Conversion BOX → PC (×100) |
| MEC-FLT-H10 | IND-FLT-H10 | 60 | Correspondance absente au départ |

## 4. Cas de test

| ID | Scénario | Préparation / injection | Résultat attendu | Statut |
|---|---|---|---|---|
| T1 | Confirmation totale | 100 × MEC-RLT-6205 | ORDERS 53, ORDRSP 53, bon de commande `CONFIRMED`, 100 confirmés | ✅ |
| T2 | Confirmation partielle | 50 × MEC-VRN-D50 (stock 40, pas de réapprovisionnement) | 40 confirmés, une seule ligne de confirmation, bon de commande `PARTIALLY_CONFIRMED` | ✅ |
| T3 | Rejet | 20 × MEC-CRR-A40 | Quantité 0, date vide, bon de commande `REJECTED` | ✅ |
| T4 | Article sans correspondance | 10 × MEC-FLT-H10 | Statut 51, ERR-MAT-001, 0 commande client | ✅ |
| T5 | Émetteur inconnu | `SNDPRN` remplacé par `UNKNOWN01` | Statut 56, ERR-PRT-001 | ✅ |
| T6 | Quantité invalide | `MENGE` remplacé par `0` | Statut 51, ERR-QTY-001, 0 commande client | ✅ |
| T7 | Date absente | Champ `EDATU` supprimé | Statut 51, ERR-DAT-001 | ✅ |
| T8 | Doublon | Fichier déjà traité recopié dans l'inbox | 2ᵉ message au statut 68, ERR-DUP-001, 1 seule commande client | ✅ |
| T9 | Erreur puis retraitement | T4, puis correspondance créée (≈ VD51), puis retraitement (≈ BD87) | 51 → 53, même DOCNUM, compteur = 1, bon de commande `CONFIRMED` | ✅ |
| T10 | Conversion d'unité | 3 × MEC-JNT-T25 (BOX) | Commande client de 300 PC, confirmation de 3 BOX | ✅ |
| T11 | Écart de prix | 10 × MEC-CPT-IND8 | ORDRSP au statut 53 + WRN-PRC-001 | ✅ |
| T12 | Retraitement interdit | Retraitement d'un message 53, puis d'un message 68 | Refus (`ReprocessingError`) dans les deux cas | ✅ |
| T13 | Date confirmée plus tardive | Livraison demandée pour le lendemain ; délai minimal du fournisseur : 3 jours | ORDRSP au statut 53 + WRN-DAT-001, date confirmée > date demandée, bon de commande `CONFIRMED` | ✅ |
| T14 | Reliquat en 2ᵉ échéance | 8 × MEC-MOT-075 (stock 5, réapprovisionnement 21 jours) | Commande client 5 + 3 en reliquat (2ᵉ date plus tardive) ; deux lignes de confirmation chez le client ; bon de commande `CONFIRMED` + WRN-DAT-001 | ✅ |
| T15 | Segment obligatoire absent | `E1EDK01` supprimé du message | Statut 51, ERR-STR-001, aucune commande client | ✅ |
| T16 | Client inconnu | Donneur d'ordre `999999` | Statut 51, ERR-PRT-002, aucune commande client | ✅ |
| T17 | Date passée | Livraison demandée la veille | Statut 51, ERR-DAT-002, aucune commande client | ✅ |
| T18 | Confirmation non rattachée | ORDRSP qui cite un bon de commande inexistant | ORDRSP au statut 51, ERR-PO-001, bon de commande inchangé (`SENT`) | ✅ |
| T19 | Échec technique pendant l'enregistrement | Interruption simulée, puis retraitement | 51, ERR-SYS-001, aucune écriture conservée ; puis 53 avec une seule commande client | ✅ |
| T20 | Correction à la source | T6, retraitement, puis nouvel ORDERS corrigé | Retraitement : encore 51. Ancien message 68, nouveau message 53, une seule commande client | ✅ |

## 5. Traçabilité règles de gestion ↔ tests

| Règle | Description | Test(s) |
|---|---|---|
| RG-01 | Segments obligatoires | T15 |
| RG-02 | Doublon | T8, T12 |
| RG-03 | Émetteur connu | T5 |
| RG-04 | Client connu | T16 |
| RG-05 | Correspondance d'article | T4, T9 |
| RG-06 | Quantité > 0 | T6 |
| RG-07 | Date présente | T7 |
| RG-08 | Date non passée | T17 |
| RG-09 / 10 / 11 | Confirmation totale / partielle / rejet | T1, T2, T3 |
| RG-12 | Date confirmée ≥ aujourd'hui + 3 jours | T13 (vérifie explicitement le décalage) |
| RG-13 | Écart de prix = avertissement | T11 |
| RG-17 | Date confirmée plus tardive = avertissement | T13, T14 |
| RG-18 | Reliquat en 2ᵉ échéance | T14 |
| RG-15 | ORDRSP rattaché à un bon de commande existant | T18 |
| RG-19 | Correction à la source | T20 |
| RG-14 | Statut global de la commande | T1, T2, T3 |
| RG-16 | Tout ou rien | T4 à T7, T15 à T17, T19 (aucune commande client créée) |
| EF-S03 / S04 | Retraitement autorisé (51) / interdit (68) | T9, T12 |

## 6. Matrice de traçabilité : besoin → exigence → règle → test → résultat

| Besoin métier (spécifications, 1.2) | Exigence | Règle | Test | Résultat observé (rapport du 24/12/2026) |
|---|---|---|---|---|
| P1 · Supprimer la double saisie | EF-A03, EF-B04, EF-B06 | RG-09 | T1 | ✅ Commande client créée sans ressaisie, ORDRSP 53 |
| P5 · Codes articles différents | EF-M01, EF-M05 | RG-05 | T4, T9 | ✅ 51 sans correspondance, 53 après correction |
| P5 · Unités différentes | EF-M03 | — | T10 | ✅ 3 BOX → 300 PC → 3 BOX confirmées |
| P3 · Confirmations visibles chez le client | EF-A04, EF-A05, EF-A06 | RG-10, RG-11, RG-14 | T1, T2, T3 | ✅ `CONFIRMED`, `PARTIALLY_CONFIRMED`, `REJECTED` |
| P3 · Planification sur des dates fiables | EF-A09 | RG-12, RG-17 | T13 | ✅ Date décalée enregistrée + WRN-DAT-001 |
| P3 · Savoir quand arrive le reste | EF-B07 | RG-18 | T14 | ✅ Deux échéances 5 + 3, chacune avec sa date |
| Maîtrise des prix | EF-A07 | RG-13 | T11 | ✅ 53 + WRN-PRC-001, prix du bon de commande inchangé |
| Fiabiliser les données reçues | EF-B02 | RG-03, RG-06, RG-07, RG-16 | T5, T6, T7 | ✅ 56 / 51, aucune commande client créée |
| P4 · Traçabilité | EF-E03, EF-E05, EF-S01 | RG-02 | T8 | ✅ Doublon au statut 68, historique complet |
| Corriger sans ressaisir | EF-S03, EF-S04 | — | T9, T12 | ✅ Retraitement du même DOCNUM ; refus sur 53 et 68 |

Le détail de chaque exécution figure dans [`reports/test_report.md`](../reports/test_report.md).

## 7. Exécution

```bash
python tests/test_integration.py      # moteur Python
node tests/test_web_engine.js         # moteur du simulateur web
```

Critère d'acceptation : **20 tests réussis sur 20** en Python et 20 sur 20 dans le moteur web. Les tests sont aussi lancés automatiquement par GitHub à chaque envoi de code (intégration continue, Python 3.10 et 3.14) : voir l'onglet **Actions** du dépôt. Le rapport est régénéré à chaque exécution dans `reports/test_report.md`.

## 8. Stratégie de gestion des erreurs

| Type d'erreur | Statut | Fichier déplacé vers | Action du support |
|---|---|---|---|
| Structure, données, mapping | 51 | `messages/error/` | Donnée manquante chez B : corriger, puis retraiter (option 9). Contenu faux : corriger à la source et renvoyer (option 14) |
| Échec technique | 51 + ERR-SYS-001 | `messages/error/` | Vérifier la cause, puis retraiter (option 9) |
| Partenaire inconnu | 56 | `messages/error/` | Créer le partenaire, puis retraiter |
| Doublon | 68 | `messages/error/` | Aucune : le message est conservé pour la traçabilité |
| Écart de prix | 53 + WRN-PRC-001 | `messages/archive/` | Vérification par l'acheteur |
| Date confirmée plus tardive | 53 + WRN-DAT-001 | `messages/archive/` | Replanification par l'acheteur et la production |
