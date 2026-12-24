# Spécifications Fonctionnelles
## Flux EDI intersociétés ORDERS / ORDRSP — Simulateur d'intégration ERP

| Élément | Valeur |
|---|---|
| Projet | `industrial-erp-edi-integration` |
| Document | Spécifications fonctionnelles (SFG) |
| Version | 1.3 |
| Statut | Rédigé pour le projet pédagogique, sans validation par un client |
| Auteur | Rihem Ben Othmen |
| Date | 24/12/2026 |
| Modules SAP de référence | MM (Achats), SD (Ventes), ALE/EDI (IDocs) |

> ⚠️ **Avertissement — Périmètre pédagogique**
> Ce projet est une **simulation pédagogique** qui reproduit la logique métier d'un flux EDI entre deux systèmes SAP S/4HANA.
> Aucun système SAP réel n'est configuré. Les messages XML sont **inspirés** de la structure des IDocs SAP ORDERS05 mais ne sont pas validés contre un schéma SAP officiel.
> La correspondance entre les concepts SAP réels et leur simulation est détaillée en section 11.

---

## 1. Contexte et objectifs

### 1.1 Contexte métier

**MECATECH Industries** (Sousse), fabricant de machines d'emballage, achète régulièrement des composants industriels (roulements, vérins, capteurs, moteurs) auprès de son fournisseur **INDUSPARTS Distribution** (Tunis).

Les deux entreprises disposent chacune de leur propre ERP :

| Rôle | Société | Système | Processus SAP de référence |
|---|---|---|---|
| Client | MECATECH Industries | **ERP A** | Procure-to-Pay (SAP MM) |
| Fournisseur | INDUSPARTS Distribution | **ERP B** | Order-to-Cash (SAP SD) |

> **Sens du mot « intersociétés » ici :** deux sociétés, chacune avec son propre système, échangent une commande d'achat et une commande client. Le projet ne traite pas le processus interne SAP où deux sociétés partagent le même système (commande de transfert, facturation intersociétés).

### 1.2 Situation actuelle (AS-IS)

1. L'acheteur de MECATECH crée le bon de commande dans ERP A.
2. Le bon de commande est imprimé en PDF et envoyé **par e-mail**.
3. L'administration des ventes d'INDUSPARTS **ressaisit manuellement** la commande dans ERP B.
4. La confirmation (quantités, dates) est renvoyée **par e-mail ou téléphone**.
5. L'acheteur **met à jour manuellement** le bon de commande dans ERP A.

**Problèmes identifiés :**

| # | Problème | Impact métier |
|---|---|---|
| P1 | Double saisie manuelle | Erreurs de code article, de quantité, de date |
| P2 | Délai de traitement de 24 à 48 h | Retard de planification de la production |
| P3 | Confirmations non tracées dans ERP A | Planification MRP basée sur des dates non confirmées |
| P4 | Aucune traçabilité des échanges | Litiges difficiles à résoudre |
| P5 | Codes articles différents chez le client et le fournisseur | Confusion, erreurs de référence |

### 1.3 Situation cible (TO-BE)

Mise en place d'un **flux EDI automatisé** de bout en bout :

- Le bon de commande génère automatiquement un message **ORDERS** (inspiré de l'IDoc ORDERS05).
- La commande client est créée automatiquement dans ERP B après validation et mapping.
- ERP B renvoie automatiquement un message **ORDRSP** (confirmation de commande).
- ERP A met à jour automatiquement le bon de commande avec les quantités et dates confirmées.
- Chaque message est tracé avec un **statut**, et les erreurs sont **retraitables**.

### 1.4 Objectifs mesurables

| Objectif | Indicateur | Cible |
|---|---|---|
| Supprimer la ressaisie | Commandes créées sans intervention manuelle | 100 % des messages valides |
| Fiabiliser les données | Erreurs détectées avant création de document | 100 % des cas de test d'erreur |
| Tracer les échanges | Messages avec historique de statuts | 100 % |
| Permettre la correction | Messages en erreur retraitables après correction | Oui (scénario T9) |

---

## 2. Périmètre

### 2.1 Inclus

| Domaine | Fonctionnalités |
|---|---|
| ERP A (MM) | Création du bon de commande, émission ORDERS, réception ORDRSP, mise à jour des confirmations, suivi des statuts |
| Couche EDI | Génération XML, transport par répertoires (ports simulés), validation structurelle, détection des doublons |
| Mapping | Conversion des partenaires, des codes articles, des unités, des dates, contrôle des prix |
| ERP B (SD) | Réception ORDERS, contrôles métier, contrôle de disponibilité simplifié, création de la commande client, émission ORDRSP |
| Supervision | Moniteur des messages inspiré de WE02, journal d'erreurs, retraitement inspiré de BD87 |
| Tests | 20 scénarios automatisés, exécutés en Python et dans le simulateur web |

### 2.2 Exclus

| Exclusion | Justification |
|---|---|
| Modification de commande (ORDCHG) | Hors du périmètre réalisable en 7 jours |
| Livraison (DESADV) et facturation (INVOIC) | Étapes suivantes du flux, évolutions possibles |
| Contrôle ATP complet (réapprovisionnement, temps de transport) | Remplacé par un contrôle de stock simplifié |
| Validation XSD officielle SAP | Pas de schéma SAP disponible ; validation structurelle personnalisée |
| Sécurité de transport (AS2, SFTP, chiffrement) | Le transport est simulé par des répertoires locaux |

---

## 3. Acteurs et systèmes

| Acteur | Système | Responsabilités |
|---|---|---|
| Acheteur MECATECH | ERP A | Crée les bons de commande, consulte les confirmations |
| Administration des ventes INDUSPARTS | ERP B | Supervise les commandes reçues, gère les ruptures |
| Consultant / support EDI | Couche EDI | Surveille les messages, analyse les erreurs, déclenche le retraitement |
| ERP A | Système client | Émet ORDERS, reçoit ORDRSP |
| ERP B | Système fournisseur | Reçoit ORDERS, émet ORDRSP |

---

## 4. Données de référence (master data)

### 4.1 Partenaires

| Donnée | Dans ERP A (client) | Dans ERP B (fournisseur) |
|---|---|---|
| MECATECH Industries | Société émettrice | Client n° **100210** |
| INDUSPARTS Distribution | Fournisseur n° **300045** | Société émettrice |
| Numéro de compte de MECATECH chez le fournisseur | Stocké sur la fiche fournisseur 300045 : **100210** | — |
| Système logique (identifiant EDI) | `MECCLNT100` | `INDCLNT200` |

> **Lien SAP :** dans SAP MM, le champ « Notre numéro de compte chez le fournisseur » (EIKTO, vue achats LFM1) de la fiche fournisseur est transmis dans l'IDoc. Côté SD, l'identification du client peut s'appuyer sur ce numéro ou sur une table de conversion des partenaires (EDPAR).

### 4.2 Articles et table de correspondance

Les deux sociétés utilisent des **codes articles différents**. ERP B maintient une table de correspondance articles client / articles fournisseur (équivalent SAP : fiche **info client-article**, table KNMT, transaction VD51).

| Code article client (ERP A) | Désignation | Code article fournisseur (ERP B) | Unité A | Unité B | Conversion | Prix unitaire B (TND) | Stock B |
|---|---|---|---|---|---|---|---|
| MEC-RLT-6205 | Roulement à billes 6205-2RS | IND-BRG-6205 | PC | PC | 1:1 | 4,850 | 500 |
| MEC-VRN-D50 | Vérin pneumatique Ø50 course 200 | IND-CYL-50200 | PC | PC | 1:1 | 185,000 | 40 |
| MEC-CPT-IND8 | Capteur inductif M8 PNP | IND-SNS-M8PNP | PC | PC | 1:1 | 62,500 | 120 |
| MEC-MOT-075 | Moteur asynchrone 0,75 kW | IND-MTR-075 | PC | PC | 1:1 | 410,000 | **5** |
| MEC-CRR-A40 | Courroie trapézoïdale A40 | IND-BLT-A40 | PC | PC | 1:1 | 18,900 | **0** |
| MEC-JNT-T25 | Joint torique 25×3 NBR | IND-SEL-O25 | **BOX** | **PC** | 1 BOX = 100 PC | 0,750 | 2 000 |
| MEC-FLT-H10 | Filtre hydraulique 10 µm | IND-FLT-H10 | PC | PC | **aucune correspondance** | 95,000 | 60 |

Les articles **en gras** servent volontairement aux scénarios de test : stock partiel, stock nul et conversion d'unité.

**Réapprovisionnement :** chez le fournisseur, seul **IND-MTR-075** (moteur) est réapprovisionné, en **21 jours**. Les autres articles n'ont pas de réapprovisionnement planifié : au-delà du stock, la quantité n'est pas confirmée (RG-10, RG-11, RG-18).

**Cas particulier MEC-FLT-H10 :** c'est un nouvel article. Il existe chez le client et chez le fournisseur, mais **la correspondance n'a pas encore été créée** dans ERP B. C'est une cause très fréquente d'erreur EDI en production (scénarios T4 et T9).

**Écart de prix volontaire :** dans ERP A, le prix d'achat de MEC-CPT-IND8 est de 60,000 TND, alors que le tarif fournisseur est de 62,500 TND. Cet écart déclenche l'avertissement WRN-PRC-001.

### 4.3 Paramètres généraux

| Paramètre | Valeur |
|---|---|
| Devise | TND (3 décimales) |
| Format des dates dans les messages | `AAAAMMJJ` (format SAP) |
| Délai minimal de livraison du fournisseur | 3 jours calendaires |
| Numérotation des bons de commande (ERP A) | À partir de `4500000001` (plage standard SAP MM) |
| Numérotation des commandes client (ERP B) | À partir de `1000001` |
| Numérotation des messages (DOCNUM) | 16 chiffres, unique par système émetteur |

---

## 5. Processus cible (TO-BE) détaillé

| Étape | Système | Action | Résultat |
|---|---|---|---|
| 1 | ERP A | L'acheteur crée un bon de commande (fournisseur, articles, quantités, date souhaitée) | Bon de commande `CREATED` |
| 2 | ERP A | Génération du message ORDERS | Message au statut **30** (prêt à l'envoi) |
| 3 | Couche EDI | Dépôt du fichier XML dans le port de sortie | Message au statut **03** (transmis) ; bon de commande `SENT` |
| 4 | Couche EDI | Transfert vers le port d'entrée d'ERP B | Message reçu au statut **64** (prêt à être traité) |
| 5 | ERP B | Contrôle de la structure, du doublon et du partenaire | Erreur → statut **51**, **56** ou **68** |
| 6 | ERP B | Mapping : partenaire, articles, unités, dates | Erreur de mapping → statut **51** |
| 7 | ERP B | Contrôle de disponibilité poste par poste | Quantité confirmée par poste |
| 8 | ERP B | Création de la commande client | Commande `CONFIRMED`, `PARTIALLY_CONFIRMED` ou `REJECTED` ; message au statut **53** |
| 9 | ERP B | Génération du message ORDRSP | Message ORDRSP aux statuts **30** puis **03** |
| 10 | ERP A | Réception de l'ORDRSP et contrôle de la référence au bon de commande | Statut **64** puis **53** ou **51** |
| 11 | ERP A | Enregistrement des confirmations par poste | Bon de commande `CONFIRMED`, `PARTIALLY_CONFIRMED` ou `REJECTED` |

---

## 6. Exigences fonctionnelles

### 6.1 ERP A — Client (MM)

| ID | Exigence | Priorité |
|---|---|---|
| EF-A01 | Créer un bon de commande avec en-tête (fournisseur, date de commande, devise) et un ou plusieurs postes (article, quantité, unité, prix, date de livraison souhaitée) | Indispensable |
| EF-A02 | Numéroter les postes par pas de 10 (10, 20, 30…), comme dans SAP | Indispensable |
| EF-A03 | Générer un message ORDERS pour un bon de commande au statut `CREATED` | Indispensable |
| EF-A04 | Recevoir un ORDRSP et le rattacher au bon de commande via son numéro | Indispensable |
| EF-A05 | Enregistrer les confirmations par poste (quantité et date confirmées), comme la table SAP EKES | Indispensable |
| EF-A06 | Calculer le statut global du bon de commande à partir des confirmations | Indispensable |
| EF-A07 | Signaler un écart de prix entre le bon de commande et la confirmation (avertissement) | Important |
| EF-A09 | Signaler une date confirmée postérieure à la date demandée (avertissement) | Important |
| EF-A08 | Consulter la liste des bons de commande et leur statut | Indispensable |

### 6.2 Couche EDI

| ID | Exigence | Priorité |
|---|---|---|
| EF-E01 | Générer un XML ORDERS comportant les segments EDI_DC40, E1EDK01, E1EDK14, E1EDK03, E1EDKA1, E1EDK02, E1EDP01, E1EDP19, E1EDP20 | Indispensable |
| EF-E02 | Générer un XML ORDRSP avec la même structure de base (ORDERS05) et le type de message ORDRSP | Indispensable |
| EF-E03 | Attribuer un DOCNUM unique à chaque message | Indispensable |
| EF-E04 | Simuler le transport par répertoires : `outbox/` → `inbox/` → `archive/` ou `error/` | Indispensable |
| EF-E05 | Historiser chaque changement de statut avec horodatage et texte (comme la table SAP EDIDS) | Indispensable |

### 6.3 Mapping

| ID | Exigence | Priorité |
|---|---|---|
| EF-M01 | Convertir le code article client en code article fournisseur | Indispensable |
| EF-M02 | Identifier le client dans ERP B à partir du numéro de compte transmis | Indispensable |
| EF-M03 | Convertir les unités de mesure (ex. BOX → PC) | Indispensable |
| EF-M04 | Convertir les dates `AAAAMMJJ` ↔ format interne | Indispensable |
| EF-M05 | Maintenir la table de mapping dans la base de données, et non dans le code | Indispensable |

### 6.4 ERP B — Fournisseur (SD)

| ID | Exigence | Priorité |
|---|---|---|
| EF-B01 | Lire et analyser un XML ORDERS | Indispensable |
| EF-B02 | Appliquer les contrôles métier (section 7) | Indispensable |
| EF-B03 | Contrôler la disponibilité de chaque poste par rapport au stock | Indispensable |
| EF-B07 | Confirmer un reliquat à une deuxième date quand l'article est réapprovisionné | Important |
| EF-B04 | Créer une commande client avec référence au bon de commande du client | Indispensable |
| EF-B05 | Réserver le stock confirmé | Important |
| EF-B06 | Générer automatiquement l'ORDRSP après la création de la commande | Indispensable |

### 6.5 Supervision et gestion des erreurs

| ID | Exigence | Priorité |
|---|---|---|
| EF-S01 | Lister les messages avec type, direction, statut, partenaire et date (moniteur inspiré de WE02) | Indispensable |
| EF-S02 | Afficher le détail d'une erreur (code, texte, segment concerné) | Indispensable |
| EF-S03 | Retraiter un message au statut 51 après correction des données (inspiré de BD87) | Indispensable |
| EF-S04 | Interdire le retraitement d'un message au statut 68 | Indispensable |
| EF-S05 | Générer un rapport HTML de supervision | Important |

---

## 7. Règles de gestion

| ID | Règle | Si la règle n'est pas respectée |
|---|---|---|
| RG-01 | Le message doit contenir tous les segments obligatoires (EDI_DC40, E1EDK01, E1EDKA1, E1EDP01) | Statut 51 — ERR-STR-001 |
| RG-02 | Le DOCNUM d'un même émetteur ne doit jamais avoir été traité | Statut 68 — ERR-DUP-001 |
| RG-03 | L'émetteur doit être un partenaire connu | Statut 56 — ERR-PRT-001 |
| RG-04 | Le client identifié doit exister dans ERP B | Statut 51 — ERR-PRT-002 |
| RG-05 | Chaque article client doit avoir une correspondance dans la table de mapping | Statut 51 — ERR-MAT-001 |
| RG-06 | La quantité doit être numérique et strictement positive | Statut 51 — ERR-QTY-001 |
| RG-07 | Chaque poste doit avoir une date de livraison souhaitée | Statut 51 — ERR-DAT-001 |
| RG-08 | La date souhaitée ne peut pas être dans le passé | Statut 51 — ERR-DAT-002 |
| RG-09 | Stock ≥ quantité → confirmation totale à la date retenue | Poste `CONFIRMED` |
| RG-10 | 0 < stock < quantité, **sans réapprovisionnement planifié** → confirmation de la quantité disponible ; le reste n'est pas confirmé | Poste `PARTIALLY_CONFIRMED` |
| RG-11 | Stock = 0, **sans réapprovisionnement planifié** → poste rejeté (quantité confirmée = 0) | Poste `REJECTED` |
| RG-12 | Date confirmée = maximum(date souhaitée, date du jour + 3 jours) | — |
| RG-13 | Le prix confirmé est celui du tarif fournisseur ; un écart avec le prix du bon de commande déclenche un avertissement dans ERP A | WRN-PRC-001 (pas de blocage) |
| RG-14 | Statut de la commande : tous les postes confirmés → `CONFIRMED` ; tous rejetés → `REJECTED` ; sinon `PARTIALLY_CONFIRMED` | — |
| RG-15 | Un ORDRSP doit référencer un bon de commande existant dans ERP A | Statut 51 — ERR-PO-001 |
| RG-16 | Un message est contrôlé **entièrement** avant la création de tout document : aucune commande partielle n'est créée en cas d'erreur | — |
| RG-17 | Une date confirmée postérieure à la date demandée est acceptée et enregistrée, mais signalée à l'acheteur | WRN-DAT-001 (pas de blocage) |
| RG-18 | Stock insuffisant **avec réapprovisionnement planifié** → 1ʳᵉ échéance : quantité disponible à la date normale ; 2ᵉ échéance : **reliquat** à aujourd'hui + délai de réapprovisionnement (deux segments `E1EDP20` dans l'ORDRSP). Seule la 1ʳᵉ échéance réserve du stock | Poste `CONFIRMED` (en deux livraisons) + WRN-DAT-001 si la 2ᵉ date dépasse la date demandée |
| RG-19 | Une erreur **contenue dans le message** (quantité, date, émetteur) se corrige chez l'émetteur : le message refusé est clôturé (68) et ERP A envoie un nouvel ORDERS avec un nouveau DOCNUM. Une **donnée manquante chez le destinataire** se corrige chez lui, puis le même message est retraité | Retraitement refusé après clôture |

> **Lien SAP (RG-16) :** dans SAP, un IDoc entrant en erreur au statut 51 ne crée aucun document applicatif. Après correction des données de base, il est retraité dans BD87 et passe au statut 53.

### 7.1 Décisions métier : qui décide quoi

Le système applique les règles ; **les décisions restent humaines**. Pour chaque situation, voici ce que fait le système et ce qui est attendu de chaque acteur.

| Situation | Règle | Ce que fait le système | Acteur responsable | Décision attendue |
|---|---|---|---|---|
| Confirmation totale | RG-09, RG-14 | Bon de commande `CONFIRMED`. Les dates confirmées remplacent les dates demandées pour la planification (≈ EKES utilisée par le MRP) | Système | Aucune |
| Livraison en deux fois (reliquat) | RG-18 | Poste `CONFIRMED` avec **deux lignes de confirmation** (≈ deux lignes EKES) : 5 PC à la date normale, 3 PC à la date de réapprovisionnement, + WRN-DAT-001 | **Acheteur**, avec le **planificateur de production** | Accepter la livraison fractionnée et replanifier, ou commander le reliquat ailleurs si la 2ᵉ date est trop tardive |
| Confirmation partielle | RG-10 | Poste `PARTIALLY_CONFIRMED`. La quantité non confirmée **reste ouverte** dans le bon de commande : elle n'est ni annulée ni reportée automatiquement | **Acheteur** (MECATECH), informé par l'ADV d'INDUSPARTS | Choisir : demander une date à l'ADV, commander le complément chez un autre fournisseur, ou réduire la quantité (modification de commande, ORDCHG, hors périmètre) |
| Rejet | RG-11 | Poste `REJECTED`, quantité confirmée 0, sans date | **Acheteur**, l'ADV pouvant proposer un article de substitution | Trouver une source alternative ou décaler le besoin |
| Écart de prix | RG-13 | Confirmation enregistrée au statut 53 avec **WRN-PRC-001**. Le prix du bon de commande **n'est pas modifié** automatiquement ; le prix confirmé est stocké à côté | **Acheteur** | Accepter (mettre à jour le prix du bon de commande et la fiche info-achat) ou contester auprès de l'ADV. Dans SAP, un écart non traité réapparaît au contrôle des factures (MIRO) |
| Date confirmée plus tardive | RG-17 | Confirmation enregistrée au statut 53 avec **WRN-DAT-001**. La date confirmée est conservée et sert à la planification | **Acheteur**, avec le **planificateur de production** | Accepter et replanifier, ou négocier une livraison plus rapide |
| Message en erreur (51 / 56) | RG-01 à RG-08 | Aucune commande client créée ; message dans `error/` avec le détail de l'erreur | **Support EDI** ; l'**ADV** corrige les données de base (client, correspondance d'article) | Analyser, corriger la donnée de base, retraiter (≈ BD87). Cible proposée : traitement le jour même |
| Doublon (68) | RG-02 | Message conservé, jamais traité | **Support EDI** | Vérifier avec le partenaire pourquoi le message a été renvoyé |

### 7.2 Quand une commande est-elle « confirmée » ?

| Niveau | Définition retenue |
|---|---|
| **Message** | Le statut **53** signifie que le message a été **traité techniquement**. Ce n'est **pas** une confirmation métier : une ORDRSP au statut 53 peut annoncer un rejet |
| **Poste** | Confirmé quand la **somme des quantités confirmées** (une ou plusieurs échéances) est égale à la quantité commandée, chacune avec sa date |
| **Bon de commande** | `CONFIRMED` seulement quand **tous** ses postes sont confirmés. `PARTIALLY_CONFIRMED` signifie qu'**au moins un poste attend une décision** de l'acheteur. `SENT` signifie qu'aucune confirmation n'est encore arrivée |

> **Limite connue :** le simulateur traite une seule ORDRSP par commande (avec une ou deux échéances par poste). Dans SAP, une ORDRSP ultérieure (par exemple une date modifiée plus tard) mettrait à jour les lignes de confirmation dans EKES. Une évolution possible serait aussi une alerte quand un bon de commande reste `SENT` trop longtemps sans ORDRSP.

---

## 8. Statuts

### 8.1 Statuts des messages (inspirés des statuts IDoc SAP)

| Code | Direction | Signification | Retraitable |
|---|---|---|---|
| 30 | Sortant | Message prêt à l'envoi | — |
| 03 | Sortant | Message transmis au port | — |
| 64 | Entrant | Message reçu, prêt à être traité | — |
| 53 | Entrant | Document applicatif créé avec succès | Non (terminé) |
| 51 | Entrant | Erreur applicative (données ou règle de gestion) | **Oui** |
| 56 | Entrant | Erreur de partenaire (émetteur inconnu) | Oui, après création du partenaire |
| 68 | Entrant | Erreur sans traitement ultérieur (doublon, ou message remplacé par un ORDERS corrigé) | **Non** |

### 8.2 Statuts des documents

| Document | Statuts possibles |
|---|---|
| Bon de commande (ERP A) | `CREATED` → `SENT` → `CONFIRMED` / `PARTIALLY_CONFIRMED` / `REJECTED` |
| Commande client (ERP B) | `CONFIRMED` / `PARTIALLY_CONFIRMED` / `REJECTED` |
| Poste | `OPEN`, `CONFIRMED`, `PARTIALLY_CONFIRMED`, `REJECTED` |

---

## 9. Catalogue des erreurs

| Code | Description | Statut | Action corrective |
|---|---|---|---|
| ERR-STR-001 | Structure XML invalide ou segment obligatoire absent | 51 | Corriger l'émission, renvoyer le message |
| ERR-PRT-001 | Partenaire émetteur inconnu | 56 | Créer le partenaire EDI, retraiter |
| ERR-PRT-002 | Client inconnu dans ERP B | 51 | Créer ou corriger la fiche client, retraiter |
| ERR-MAT-001 | Article client sans correspondance | 51 | Créer la correspondance d'article, retraiter |
| ERR-QTY-001 | Quantité invalide (≤ 0 ou non numérique) | 51 | Corriger le bon de commande, renvoyer |
| ERR-DAT-001 | Date de livraison absente | 51 | Corriger le bon de commande, renvoyer |
| ERR-DAT-002 | Date de livraison dans le passé | 51 | Corriger le bon de commande, renvoyer |
| ERR-DUP-001 | Message déjà reçu (DOCNUM en double) | 68 | Aucune : message ignoré |
| ERR-PO-001 | ORDRSP faisant référence à un bon de commande inconnu | 51 | Analyser le rapprochement |
| ERR-SYS-001 | Échec technique pendant l'enregistrement ; toutes les écritures sont annulées | 51 | Vérifier la cause technique, puis retraiter |
| WRN-PRC-001 | Écart de prix entre le bon de commande et la confirmation | Avertissement | Contrôle par l'acheteur |
| WRN-DAT-001 | Date confirmée postérieure à la date demandée | Avertissement | Replanification par l'acheteur et la production |

> Les codes `ERR-` et `WRN-` appartiennent au simulateur. Ce ne sont **pas** des numéros de message SAP.

---

## 10. Scénarios de test d'intégration

| ID | Scénario | Données d'entrée | Résultat attendu |
|---|---|---|---|
| T1 | Confirmation totale | MEC-RLT-6205 × 100 PC | ORDERS 53, commande client `CONFIRMED`, bon de commande `CONFIRMED` |
| T2 | Confirmation partielle | MEC-VRN-D50 × 50 PC (stock 40, pas de réapprovisionnement) | 40 PC confirmés, bon de commande `PARTIALLY_CONFIRMED` |
| T3 | Commande rejetée | MEC-CRR-A40 × 20 PC (stock 0) | ORDRSP de rejet, bon de commande `REJECTED` |
| T4 | Article sans correspondance | MEC-FLT-H10 × 10 PC | Statut 51, ERR-MAT-001, aucune commande client |
| T5 | Partenaire invalide | Émetteur `UNKNOWN01` | Statut 56, ERR-PRT-001 |
| T6 | Quantité incorrecte | MEC-CPT-IND8 × 0 | Statut 51, ERR-QTY-001 |
| T7 | Date manquante | Poste sans date de livraison | Statut 51, ERR-DAT-001 |
| T8 | Message en double | Même DOCNUM envoyé deux fois | 1ᵉʳ message 53, 2ᵉ message 68, une seule commande client |
| T9 | Erreur puis retraitement | T4, puis création de la correspondance MEC-FLT-H10 → IND-FLT-H10, puis retraitement | 51 → 53, commande client créée |
| T10 | Conversion d'unité | MEC-JNT-T25 × 3 BOX | Commande client de 300 PC, confirmation de 3 BOX |
| T11 | Écart de prix | MEC-CPT-IND8 × 10 | ORDRSP au statut 53 + WRN-PRC-001 |
| T12 | Retraitement interdit | Retraitement d'un message 53, puis 68 | Refus dans les deux cas |
| T13 | Date confirmée plus tardive | Livraison demandée pour le lendemain (délai fournisseur : 3 jours) | ORDRSP au statut 53 + WRN-DAT-001, bon de commande `CONFIRMED` |
| T14 | Reliquat en deuxième échéance | MEC-MOT-075 × 8 PC (stock 5, réapprovisionnement 21 jours) | Deux échéances 5 + 3, deux lignes de confirmation, bon de commande `CONFIRMED` + WRN-DAT-001 |
| T15 | Segment obligatoire absent | `E1EDK01` supprimé du message | Statut 51, ERR-STR-001, aucune commande client |
| T16 | Client inconnu | Donneur d'ordre `999999` | Statut 51, ERR-PRT-002, aucune commande client |
| T17 | Date passée | Livraison demandée la veille | Statut 51, ERR-DAT-002, aucune commande client |
| T18 | Confirmation non rattachée | ORDRSP qui cite un bon de commande inexistant | ORDRSP au statut 51, ERR-PO-001, bon de commande inchangé (`SENT`) |
| T19 | Échec technique pendant l'enregistrement | Interruption simulée, puis retraitement | 51, ERR-SYS-001, aucune écriture conservée ; puis 53 avec une seule commande client |
| T20 | Correction à la source | T6, retraitement, puis nouvel ORDERS corrigé | Retraitement : encore 51. Ancien message 68, nouveau message 53, une seule commande client |

---

### 10.1 Trois niveaux à ne pas confondre

| Niveau | Exemple | Où il existe |
|---|---|---|
| Donnée SAP | `EKPO-MENGE` = 3 | Table du système A |
| Segment IDoc | `E1EDP01`, champ `MENGE` = 3 | Structure standard de l'IDoc ORDERS05 |
| Écriture XML | `<MENGE>3</MENGE>` | Fichier du simulateur. Un port XML ou un middleware peut faire de même ; un échange tRFC direct entre deux SAP n'utilise pas de fichier XML |

---

## 11. Correspondance SAP réel ↔ simulation

| Concept SAP réel | Transaction / objet SAP | Équivalent dans le simulateur |
|---|---|---|
| Création du bon de commande | ME21N, tables EKKO/EKPO | `customer_erp.py`, tables `purchase_orders` / `purchase_order_items` |
| Message de sortie EDI du bon de commande | Type de message NEU, média 6 | Fonction de génération ORDERS |
| Type de message / type de base | ORDERS / ORDERS05 ; ORDRSP / ORDERS05 | Balises `MESTYP` / `IDOCTYP` du XML |
| Enregistrement de contrôle, de données, de statut | EDIDC, EDID4, EDIDS | `EDI_DC40` (XML), tables `edi_messages` / `message_status_log` |
| Port | WE21 | Répertoires `outbox/` et `inbox/` |
| Profil partenaire | WE20 | Table `edi_partners` |
| Modèle de distribution | BD64 | Non simulé (configuration fixe A ↔ B) |
| Traitement entrant ORDERS | Code de traitement ORDE, `IDOC_INPUT_ORDERS` | `supplier_erp.process_inbound_orders()` |
| Conversion des partenaires | EDPAR | Table `partner_mapping` |
| Fiche info client-article | VD51, KNMT | Table `material_mapping` |
| Création de la commande client | VA01, VBAK/VBAP | Tables `sales_orders` / `sales_order_items` |
| Contrôle de disponibilité | ATP | Comparaison quantité / stock |
| Message de sortie de la confirmation | Type de message BA00, média 6 | Génération ORDRSP |
| Traitement entrant ORDRSP | Code de traitement ORDR, `IDOC_INPUT_ORDRSP` | `customer_erp.process_inbound_ordrsp()` |
| Confirmations fournisseur | EKES, clé de contrôle de confirmation, ME22N | Table `po_confirmations` |
| Supervision des IDocs | WE02 / WE05 | Moniteur HTML |
| Retraitement | BD87 | Fonction `reprocess(docnum)` |

---

## 12. Exigences non fonctionnelles

| ID | Exigence |
|---|---|
| ENF-01 | Python 3 avec la bibliothèque standard uniquement (xml.etree, sqlite3, unittest) |
| ENF-02 | Deux bases SQLite séparées : une par ERP, pour reproduire l'indépendance des systèmes |
| ENF-03 | Toutes les données de référence en base, aucune valeur métier codée en dur |
| ENF-04 | Exécution sous Windows en ligne de commande |
| ENF-05 | Code et commentaires en anglais, documentation en français |
| ENF-06 | Chaque scénario de test est reproductible à partir d'une base réinitialisée |
| ENF-07 | Les tests d'erreur de format (T5, T6, T7) injectent des messages XML volontairement défectueux, comme ceux d'un émetteur externe mal paramétré : ERP A, comme SAP, interdit de créer un bon de commande avec une quantité nulle ou sans date |

---

## 13. Glossaire

| Terme | Définition |
|---|---|
| EDI | Electronic Data Interchange : échange de documents commerciaux structurés entre systèmes |
| IDoc | Intermediate Document : conteneur standard SAP pour l'échange de données |
| ALE | Application Link Enabling : technologie SAP d'échange entre systèmes |
| ORDERS | Type de message SAP : commande d'achat transmise au fournisseur |
| ORDRSP | Type de message SAP : confirmation de commande envoyée au client |
| ORDERS05 | Type de base (structure de segments) utilisé par ORDERS et ORDRSP |
| Segment | Bloc de données d'un IDoc (ex. E1EDP01 = poste) |
| DOCNUM | Numéro unique d'un IDoc |
| P2P | Procure-to-Pay : processus achat → paiement |
| O2C | Order-to-Cash : processus commande → encaissement |
| ATP | Available-to-Promise : contrôle de disponibilité |
