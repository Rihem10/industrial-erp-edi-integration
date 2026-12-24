# Études de cas – Flux EDI ORDERS / ORDRSP dans SAP S/4HANA

Le simulateur montre la **logique** du flux. Ces trois études de cas montrent ce qu'il faudrait faire **dans SAP** : paramétrer, supporter et programmer.

> **Statut :** documents **conçus**, non exécutés sur un système SAP. Chaque étude indique ce qui est à valider sur un vrai système.

| # | Étude de cas | Question à laquelle elle répond | Contenu |
|---|---|---|---|
| 1 | [Dossier de paramétrage ALE/EDI](01_dossier_parametrage_ale_edi.md) | Que faut-il paramétrer, dans quel ordre, avec quelles valeurs ? | Systèmes logiques, RFC, ports, sorties NEU / BA00, profils partenaires WE20, codes de traitement, correspondance clients / articles / prix / dates, script de recette en 11 étapes |
| 2 | [Runbook des incidents IDoc](02_runbook_incidents_idoc.md) | Un IDoc est en erreur : comment trouver la cause, corriger et retraiter ? | Méthode en 5 étapes, 11 incidents (statuts 02, 30, 03, 56, 51, 64, doublons…), escalade, indicateurs du support |
| 3 | [ABAP appliqué au flux](abap/README.md) | Comment traduire ces besoins en code SAP ? | Rapport de supervision des IDocs en erreur (ALV), classe de règles de contrôle avec 7 tests ABAP Unit |

## Correspondance avec un sujet de stage type « flux EDI intersociétés ORDERS / ORDRSP »

| Activité attendue | Où elle est traitée dans ce dépôt |
|---|---|
| Analyse du processus et spécifications fonctionnelles (mapping IDoc, règles de gestion) | [Spécifications](../documentation/functional_specifications.md) (AS-IS / TO-BE, 19 règles), [mapping champ par champ](../documentation/edi_mapping.xlsx), [flux de processus](../documentation/process_flow.md) |
| Paramétrage ALE/EDI, profils partenaires, types de messages MM/SD | **[Étude de cas 1](01_dossier_parametrage_ale_edi.md)**, §3 à §5 |
| Règles de correspondance clients, articles, prix et dates | Étude de cas 1, §6 ; implémentées dans `src/mapping_engine.py` et `src/validation.py` |
| Tests d'intégration, gestion et retraitement des erreurs IDoc | [20 tests automatisés](../reports/test_report.md), [plan de test](../documentation/test_plan.md), script de recette SAP (étude de cas 1, §7), **[runbook](02_runbook_incidents_idoc.md)** |
| Documentation technique et guide utilisateur | [Architecture](../documentation/architecture.md), [guide utilisateur](../documentation/user_guide.md), ce dossier |
| Bases en programmation (ABAP apprécié) | Simulateur en Python + **[étude de cas 3 (ABAP)](abap/README.md)** |
