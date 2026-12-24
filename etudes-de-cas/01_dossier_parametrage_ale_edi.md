# Étude de cas 1 – Dossier de paramétrage ALE/EDI

| Élément | Valeur |
|---|---|
| Flux | ORDERS (bon de commande MECATECH → commande client INDUSPARTS) et ORDRSP (confirmation INDUSPARTS → bon de commande MECATECH) |
| Systèmes | ERP A **MECATECH** (SAP MM) · ERP B **INDUSPARTS** (SAP SD), deux systèmes S/4HANA fictifs |
| Statut | **Conçu, non exécuté.** Ce dossier décrit le paramétrage tel qu'il serait préparé avant un atelier. Aucune valeur n'a été saisie dans un système SAP |
| Lien avec le simulateur | Les valeurs reprennent celles du projet (`src/config.py`, `database/seed_*.sql`) |

> **Objectif de l'étude de cas :** montrer que je sais **quoi paramétrer, dans quel ordre, avec quelles valeurs et pourquoi**, et quels points il faudrait valider avec l'équipe technique et les utilisateurs.

---

## 1. Vue d'ensemble

```text
ERP A · MECATECH (MM)                                             ERP B · INDUSPARTS (SD)
Bon de commande ME21N
  └─ Sortie NEU (média EDI) ── IDoc ORDERS / ORDERS05 ── port tRFC ──► Profil entrant ORDERS → code ORDE
                                                                         └─ IDOC_INPUT_ORDERS → commande client VA01
                                                                       Sortie BA00 (média EDI)
Profil entrant ORDRSP → code ORDR ◄── port tRFC ── IDoc ORDRSP / ORDERS05 ──┘
  └─ IDOC_INPUT_ORDRSP → confirmations du bon de commande (onglet Confirmations, table EKES)
```

### Ordre de réalisation

| Bloc | Contenu | Système | Qui |
|---|---|---|---|
| 1. Technique | Systèmes logiques, destination RFC, port | A et B | Équipe technique (Basis) avec le consultant |
| 2. Messages sortants | Détermination des sorties NEU (A) et BA00 (B) | A et B | Consultant MM / SD |
| 3. Profils partenaires | WE20, sortant et entrant | A et B | Consultant EDI |
| 4. Données de base | Fiche fournisseur, fiche client, conversions, fiches info client-article, clé de confirmation | A et B | Utilisateurs clés, guidés par le consultant |
| 5. Tests | Scénarios de bout en bout et cas d'erreur | A et B | Consultant + utilisateurs clés |

---

## 2. Données de référence du cas

| Donnée | ERP A · MECATECH | ERP B · INDUSPARTS |
|---|---|---|
| Mandant | 100 | 200 |
| Système logique | `MECCLNT100` | `INDCLNT200` |
| Organisation | Organisation d'achats `MC01`, division `MC10` | Domaine commercial `IND1` / `10` / `00` |
| Partenaire de l'autre côté | Fournisseur **300045** (INDUSPARTS) | Client **100210** (MECATECH) |
| Numéro croisé | Fiche fournisseur 300045 : « notre n° de compte chez le fournisseur » = **100210** | Numéro de fournisseur de INDUSPARTS chez MECATECH : **300045** |

Les codes d'organisation (`MC01`, `IND1`…) sont **fictifs**, choisis pour l'exemple.

---

## 3. Bloc 1 – Paramétrage technique (A et B)

| # | Objet | Transaction | Valeur dans A | Valeur dans B | Pourquoi |
|---|---|---|---|---|---|
| 1.1 | Systèmes logiques | BD54 | `MECCLNT100`, `INDCLNT200` | `MECCLNT100`, `INDCLNT200` | Chaque système doit connaître son propre nom et celui de son partenaire |
| 1.2 | Affectation au mandant | SCC4 | Mandant 100 → `MECCLNT100` | Mandant 200 → `INDCLNT200` | Le système logique identifie l'émetteur dans l'enregistrement de contrôle de l'IDoc |
| 1.3 | Destination RFC | SM59 (connexion ABAP, type 3) | `INDCLNT200` → hôte de B, mandant 200, utilisateur technique | `MECCLNT100` → hôte de A, mandant 100, utilisateur technique | Canal de communication entre les deux systèmes |
| 1.4 | Port tRFC | WE21 | Port tRFC (numéro généré, ex. `A000000001`) → destination `INDCLNT200` | Port tRFC → destination `MECCLNT100` | Le port indique **par où** l'IDoc sort |

**Points à valider avec l'équipe technique**

| Point | Question |
|---|---|
| Type de port | tRFC direct entre deux systèmes SAP, ou passage par un middleware (SAP Integration Suite, PI/PO) ? Le paramétrage du port en dépend |
| Utilisateur technique | Quel utilisateur système et quelles autorisations pour la destination RFC ? |
| Paysage | Le paramétrage est fait en développement, puis transporté en qualité et en production (ordres de transport SE09 / STMS). Les destinations RFC et les données de base, elles, se créent dans chaque système |

---

## 4. Bloc 2 – Déclenchement des messages

### 4.1 ERP A : envoi de l'ORDERS à la sauvegarde du bon de commande

| # | Objet | Transaction | Valeur | Pourquoi |
|---|---|---|---|---|
| 2.1 | Type de message de sortie | NACE (application EF) | `NEU` (nouvelle commande) | Message standard d'achat |
| 2.2 | Enregistrement de condition | MN04 | Clé : organisation d'achats `MC01` + fournisseur `300045` · média **6 (EDI)** · fonction partenaire `VN` (fournisseur) · moment **4 (envoi immédiat)** | Seul ce fournisseur reçoit ses commandes par EDI ; les autres restent en impression ou e-mail |

> **Point S/4HANA à valider :** dans SAP S/4HANA, les bons de commande utilisent par défaut la **gestion des sorties basée sur BRFplus** (application Fiori de détermination des paramètres de sortie). La configuration par NACE / MN04 décrite ici correspond au mode classique, qui reste possible si le système est paramétré ainsi. Le choix se fait au début du projet.

### 4.2 ERP B : envoi de l'ORDRSP à la création de la commande client

| # | Objet | Transaction | Valeur | Pourquoi |
|---|---|---|---|---|
| 2.3 | Type de message de sortie | NACE (application V1) | `BA00` (confirmation de commande) | Message standard de confirmation en ventes |
| 2.4 | Enregistrement de condition | VV11 | Clé : organisation commerciale `IND1` + client `100210` · média **6 (EDI)** · fonction partenaire `SP` (donneur d'ordre) · moment **4** | Seul MECATECH reçoit sa confirmation par EDI |

---

## 5. Bloc 3 – Profils partenaires (WE20)

### 5.1 ERP A · MECATECH : partenaire 300045, type `LI` (fournisseur)

| Paramètre | Sortant ORDERS | Entrant ORDRSP |
|---|---|---|
| Fonction partenaire | `LF` (fournisseur) | `LF` |
| Type de message | `ORDERS` | `ORDRSP` |
| Port | Port tRFC vers `INDCLNT200` | – |
| Mode de traitement | Transférer l'IDoc immédiatement | Déclencher immédiatement |
| Type de base | `ORDERS05` | – |
| Contrôle des messages | Application `EF` · message `NEU` · code de traitement **`ME10`** | – |
| Code de traitement entrant | – | **`ORDR`** (module `IDOC_INPUT_ORDRSP`) |
| Agent en cas d'erreur | Groupe support EDI MECATECH | Groupe support EDI MECATECH |

### 5.2 ERP B · INDUSPARTS : partenaire 100210, type `KU` (client)

| Paramètre | Entrant ORDERS | Sortant ORDRSP |
|---|---|---|
| Fonction partenaire | `AG` (donneur d'ordre) | `AG` |
| Type de message | `ORDERS` | `ORDRSP` |
| Code de traitement entrant | **`ORDE`** (module `IDOC_INPUT_ORDERS`) | – |
| Mode de traitement | Déclencher immédiatement | Transférer l'IDoc immédiatement |
| Port | – | Port tRFC vers `MECCLNT100` |
| Type de base | – | `ORDERS05` |
| Contrôle des messages | – | Application `V1` · message `BA00` · code de traitement **`SD10`** |
| Agent en cas d'erreur | Administration des ventes INDUSPARTS | Support EDI INDUSPARTS |

**Point à valider en atelier : quel partenaire porte l'IDoc à l'arrivée ?**
Dans un échange **direct entre deux systèmes SAP**, l'enregistrement de contrôle reçu par B peut identifier l'émetteur par son **système logique** (type `LS`, `MECCLNT100`) plutôt que par le numéro de client. Le profil partenaire entrant de B doit correspondre exactement à l'émetteur de l'enregistrement de contrôle reçu, sinon l'IDoc tombe au statut **56**. La solution retenue (`LS` ou `KU`, middleware ou non) est à valider en atelier, puis à confirmer par un premier test avec **WE19**.

> Dans le simulateur, ce choix est représenté par la table `edi_partners` (type `LS`) : `MECCLNT100` est l'émetteur attendu, rattaché au client `100210` (scénario d'erreur T5 : émetteur inconnu → 56).

---

## 6. Bloc 4 – Données de base et règles de correspondance

C'est la partie demandée explicitement par le sujet : **correspondance des clients, des articles, des prix et des dates**.

| # | Règle | Où dans SAP | Système | Valeur du cas | Effet si absent | Scénario du simulateur |
|---|---|---|---|---|---|---|
| 4.1 | **Notre numéro chez le fournisseur** transmis dans l'ORDERS | Fiche fournisseur 300045, données d'achat (champ LFM1-EIKTO) | A | `100210` | B ne sait pas quel client commande | – |
| 4.2 | **Client** : numéro externe → numéro interne | Conversion des partenaires EDPAR (VOE4) | B | `100210` reçu → client `100210` (identiques ici ; utile si les numéros diffèrent, par exemple pour les adresses de livraison) | 51, client non trouvé | ERR-PRT-002 |
| 4.3 | **Domaine commercial** | Table EDSDC (VOE2) | B | Client `100210` + fournisseur `300045` → `IND1` / `10` / `00` | 51, domaine commercial non déterminé | Segment `E1EDK14`, informatif dans le simulateur |
| 4.4 | **Article** client → article fournisseur | Fiche info client-article KNMT (VD51) | B | 6 correspondances, par ex. `MEC-RLT-6205` → `IND-BRG-6205` ; `MEC-FLT-H10` **volontairement absent** | 51, article non trouvé | ERR-MAT-001 (T4, T9) |
| 4.5 | **Unité** | Unités ISO dans l'IDoc, conversion par la fiche article | A et B | 1 `BOX` = 100 `PC` pour `MEC-JNT-T25` | Quantité fausse ×100 | T10 |
| 4.6 | **Prix** : le prix du tarif fournisseur prévaut | Conditions de prix SD (VK11) ; contrôle de l'écart par l'acheteur | B puis A | Tarif `IND-SNS-M8PNP` = 62,500 TND contre 60,000 TND dans le bon de commande | Écart non vu avant la facture (MIRO) | WRN-PRC-001 (T11) |
| 4.7 | **Dates** : date confirmée = disponibilité réelle (ATP), plusieurs échéances possibles | Échéances de la commande client (VBEP), contrôle de disponibilité | B | Reliquat confirmé à J+21 pour le moteur | Le client planifie sur une date fausse | WRN-DAT-001, T13, T14 |
| 4.8 | **Réception des confirmations** dans le bon de commande | **Clé de contrôle de confirmation** (ex. `0001` Confirmations) sur la fiche info-achat (ME12) ou le poste du bon de commande (ME22N) | A | Clé de confirmation sur les postes INDUSPARTS | Selon la documentation SAP, sans clé l'accusé est seulement informatif : son numéro est enregistré, pas les quantités ni les dates par poste | – |

---

## 7. Bloc 5 – Recette de bout en bout dans SAP (script prévu)

Ce script serait exécuté par le consultant et un utilisateur clé. Statut : **à exécuter sur un système SAP**. Il reprend les scénarios déjà validés dans le simulateur (`reports/test_report.md`).

| Étape | Système | Action | Transaction | Résultat attendu | Scénario simulateur |
|---|---|---|---|---|---|
| 1 | A | Créer un bon de commande 300045, 100 × `MEC-RLT-6205` | ME21N | Message NEU proposé, média EDI | T1 |
| 2 | A | Contrôler l'IDoc sortant | WE02 / WE05 | ORDERS au statut **03** (transmis au port) | T1 |
| 3 | B | Contrôler l'IDoc entrant | WE02 | ORDERS au statut **53**, avec le numéro de la commande client | T1 |
| 4 | B | Afficher la commande client | VA03 | Client 100210, article `IND-BRG-6205`, 100 PC, date confirmée | T1 |
| 5 | B | Contrôler la sortie de confirmation | VA03 → Sorties | BA00 traité, ORDRSP au statut **03** | T1 |
| 6 | A | Contrôler l'IDoc ORDRSP entrant | WE02 | ORDRSP au statut **53** | T1 |
| 7 | A | Afficher les confirmations du bon de commande | ME23N → onglet Confirmations | Quantité et date confirmées | T1 |
| 8 | A puis B | Commande d'un article sans correspondance (`MEC-FLT-H10`) | ME21N, WE02 | ORDERS au statut **51** dans B, aucune commande client | T4 |
| 9 | B | Créer la correspondance d'article, puis retraiter | VD51, BD87 | Même IDoc passe de **51 à 53** | T9 |
| 10 | B | Simuler un IDoc avec une quantité à 0 | WE19 | Statut **51**, aucune commande client | T6 |
| 11 | A | Commande de 8 moteurs (stock 5, réapprovisionnement 21 jours) | ME21N, ME23N | Deux lignes de confirmation : 5 maintenant, 3 à J+21 | T14 |

**Critères de sortie de recette (proposés) :** tous les scénarios nominaux au statut 53, chaque cas d'erreur détecté avec un message compréhensible, retraitement validé, procédure de support (étude de cas 2) testée par l'utilisateur clé.

---

## 8. Ce que cette étude de cas démontre, et ses limites

| ✅ Démontré | ⚠️ Limite |
|---|---|
| Ordre logique du paramétrage ALE/EDI et rôle de chaque objet | Aucune saisie dans un vrai système SAP |
| Valeurs cohérentes avec un cas complet (partenaires, messages, codes de traitement) | Les choix `LS` / `KU`, NACE / BRFplus et tRFC / middleware sont à valider en atelier |
| Lien entre chaque règle de correspondance et un scénario testé dans le simulateur | Les codes d'organisation sont fictifs |
| Script de recette prêt à être exécuté | Les autorisations et la sécurité ne sont pas traitées |
