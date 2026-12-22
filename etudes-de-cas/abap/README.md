# Étude de cas 3 – ABAP appliqué au flux EDI

> ⚠️ **Code illustratif, écrit pour un portfolio.** Ces deux programmes n'ont été **ni compilés ni exécutés** dans un système SAP. Ils montrent comment je traduirais en ABAP des besoins déjà analysés et testés dans le simulateur Python. Ils doivent être relus et testés par un développeur ABAP avant tout usage.

## Pourquoi deux programmes ?

Le sujet indique : *« Des bases en programmation (ABAP appréciées) constituent un atout »*. Les deux exemples répondent à deux besoins réels du flux :

| Fichier | Besoin | Utilisateur | Lien avec le projet |
|---|---|---|---|
| [`zedi_idoc_error_monitor.abap`](zedi_idoc_error_monitor.abap) | Voir en une liste les IDocs ORDERS / ORDRSP en erreur, avec le message lisible et **l'action à mener** | Support EDI (niveau 1) | Complète WE02 ; reprend les actions du [runbook](../02_runbook_incidents_idoc.md) ; équivalent du moniteur `src/monitor.py` |
| [`zcl_edi_orders_rules.abap`](zcl_edi_orders_rules.abap) | Règles de contrôle d'un ORDERS (quantité, date, date confirmée), **isolées et testées** | Équipe projet | Mêmes règles que `src/validation.py` et `src/supplier_erp.py` (RG-06, 07, 08, 12, 16) |

## 1. Rapport `ZEDI_IDOC_ERROR_MONITOR`

**Ce qu'il fait, en 4 étapes :**

| Étape | Instruction ABAP | Explication |
|---|---|---|
| Écran de sélection | `SELECT-OPTIONS` + `INITIALIZATION` | Date de création, type de message (ORDERS, ORDRSP proposés), statuts d'erreur (02, 26, 29, 51, 56 proposés) |
| Lecture des IDocs | `SELECT … FROM edidc` | Table des enregistrements de contrôle : un enregistrement par IDoc |
| Dernier statut | `SELECT … FROM edids FOR ALL ENTRIES`, tri, `DELETE ADJACENT DUPLICATES` | Table de l'historique des statuts : on garde le plus récent de chaque IDoc |
| Message lisible | `MESSAGE ID … INTO` | Reconstruit le texte de l'erreur à partir de la classe et du numéro de message |
| Action conseillée | `SWITCH` sur le statut | Traduit le statut en action concrète pour le support |
| Affichage | `cl_salv_table` | Liste ALV avec tri, filtre et export Excel |

**Résultat attendu (exemple tiré des scénarios du simulateur) :**

| IDoc | Message | Statut | Message d'erreur | Action conseillée |
|---|---|---|---|---|
| 2000…004 | ORDERS | 51 | Article client MEC-FLT-H10 non trouvé | Corriger la donnée de base (VD51…), puis BD87 |
| 2000…005 | ORDERS | 56 | Profil partenaire non trouvé | Créer ou corriger le profil partenaire entrant (WE20), puis BD87 |

## 2. Classe `ZCL_EDI_ORDERS_RULES` et tests ABAP Unit

**Pourquoi une classe ?** Les règles de gestion sont séparées du traitement de l'IDoc. On peut ainsi les **tester sans IDoc ni base de données**, comme les tests Python du projet.

| Méthode | Règle | Exemple |
|---|---|---|
| `check_items` | RG-06 quantité > 0, RG-07 date présente, RG-08 date pas dans le passé ; toutes les erreurs sont collectées avant toute création (RG-16) | Quantité 0 → `ERR-QTY-001` |
| `confirmed_date` | RG-12 : date confirmée = max(date souhaitée, aujourd'hui + 3 jours) | Demandé le 20/12, aujourd'hui 19/12 → confirmé le 22/12 |

**Tests ABAP Unit** (classe `ltc_orders_rules`) : 7 tests, dont les équivalents des tests Python **T6** (quantité 0) et **T7** (date absente). La date du jour est passée en paramètre (`iv_today`), pour que les tests donnent toujours le même résultat.

## 3. Où ce code serait branché dans un vrai projet

| Programme | Intégration possible | À valider |
|---|---|---|
| Rapport de supervision | Transaction Z pour le support, ou job quotidien qui envoie la liste par e-mail | Besoin réel : SAP propose aussi des outils standards de supervision (WE02, et SAP AIF si le client l'utilise) |
| Règles de contrôle | Appel depuis une **amélioration du traitement entrant** de `IDOC_INPUT_ORDERS` (exit client ou BAdI disponible selon la version, à rechercher dans SMOD / la documentation) | Dans S/4HANA, privilégier d'abord le **standard** (paramétrage, contrôles de disponibilité) ; n'ajouter du code que pour une règle vraiment spécifique |

## 4. Comment je pourrais les tester

| Programme | Environnement possible |
|---|---|
| Classe de règles | Essai gratuit SAP BTP ABAP Environment, si l'offre est disponible : la classe n'utilise ni table ni IDoc. Il faudrait remplacer `sy-datum` par l'API de date autorisée en ABAP Cloud (`cl_abap_context_info=>get_system_date( )`) |
| Rapport de supervision | Nécessite un système SAP ERP / S/4HANA avec les tables IDoc (EDIDC, EDIDS) : non disponible en ABAP Cloud |

## 5. Ce que cette étude de cas démontre

| ✅ Démontré | ⚠️ Limite |
|---|---|
| Lecture des tables IDoc (EDIDC, EDIDS) et logique de supervision | Code non compilé, non exécuté |
| Syntaxe ABAP moderne : `SELECT` avec `@`, `VALUE`, `SWITCH`, `COND`, déclarations en ligne | Pas de gestion des autorisations (`AUTHORITY-CHECK`) |
| Séparation des règles métier et tests unitaires ABAP Unit | Le point d'amélioration exact (exit ou BAdI) est à confirmer sur le système |
| Cohérence avec les règles déjà testées en Python | Niveau : bases, pas d'expérience de développement ABAP en entreprise |
