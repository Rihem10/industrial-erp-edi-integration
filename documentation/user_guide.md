# Guide utilisateur

| Élément | Valeur |
|---|---|
| Document | Installation, utilisation et procédure de support |
| Version | 1.1 |
| Date | 24/12/2026 |

---

## Simulateur web (sans installation)

Ouvrir https://rihem10.github.io/industrial-erp-edi-integration/ ou le fichier `docs/index.html`.

Chaque titre du menu ouvre sa page. Le bouton **+** déplie le détail ; « Tout déplier » ouvre toute la page.

| Je veux… | Où aller |
|---|---|
| Comprendre le flux en 1 minute | **Accueil**, « Lancer la démo guidée », puis « Exécuter l'étape » |
| Voir un exemple complet | **Suivi du flux** : un exemple est chargé à l'ouverture |
| Créer ma propre commande | **Simulateur** : ajouter un article, créer, envoyer, lancer le cycle EDI |
| Provoquer une erreur | Simulateur : choisir une erreur dans la liste à côté de « Envoyer l'ORDERS » |
| Corriger une erreur | **Moniteur** : ouvrir le message, lire la cause et l'action proposée, utiliser le bouton indiqué |
| Suivre une donnée de A à B | **Mapping** : choisir un exemple et un sens |
| Vérifier les tests | **Tests** : « Exécuter les tests », puis **+** sur un test et « Voir ce test dans le suivi » |

Les données sont effacées à chaque rechargement de la page.

## 1. Installation

| Étape | Action |
|---|---|
| 1 | Installer **Python 3.10 ou plus récent** depuis python.org (cocher « Add python.exe to PATH » sous Windows) |
| 2 | Cloner le dépôt : `git clone https://github.com/Rihem10/industrial-erp-edi-integration.git` |
| 3 | Se placer dans le dossier : `cd industrial-erp-edi-integration` |

Aucune bibliothèque à installer. Les bases de données sont créées automatiquement au premier lancement.

## 2. Commandes

| Commande | Effet |
|---|---|
| `python src/main.py` | Menu interactif |
| `python src/main.py demo` | Flux complet d'un bon de commande, en 8 étapes commentées |
| `python src/main.py scenarios` | 7 scénarios métier + ouverture du moniteur HTML |
| `python src/monitor.py` | Régénère et ouvre le moniteur HTML |
| `python src/db.py --reset` | Recrée les deux bases à vide |
| `python tests/test_integration.py` | 20 tests + rapport |
| `node tests/test_web_engine.js` | Les mêmes 20 scénarios sur le moteur web (Node.js nécessaire) |

> ⚠️ `demo`, `scenarios`, l'option 13 et les tests **remettent les données à zéro**.

## 3. Le menu

| Option | Rôle | Équivalent SAP |
|---|---|---|
| 1 | Créer un bon de commande (choix des articles, quantités, délais) | ME21N |
| 2 | Envoyer un bon de commande `CREATED` (ORDERS) | Sortie NEU |
| 3 | Lancer le cycle EDI : transport + traitement jusqu'à ce que tout soit traité | Port + traitement entrant |
| 4 | Afficher les bons de commande et leurs confirmations | ME23N |
| 5 | Afficher les commandes client | VA03 |
| 6 | Liste des messages des deux systèmes | WE02 |
| 7 | Détail d'un message : historique des statuts et erreurs | WE02 (détail) |
| 8 | Ouvrir le moniteur HTML | WE02 / WE05 |
| 9 | Retraiter un message au statut 51 ou 56 | BD87 |
| 10 | Créer une correspondance d'article client → fournisseur | VD51 |
| 11 | Démonstration complète | — |
| 12 | Charger tous les scénarios | — |
| 13 | Remise à zéro | — |
| 14 | Corriger à la source : clôturer l'ORDERS refusé et en envoyer un nouveau | Statut 68, puis nouvelle sortie NEU |

## 4. Procédure de support : un message est en erreur

Exemple : un nouvel article `MEC-FLT-H10` est commandé, mais sa correspondance n'existe pas chez le fournisseur.

| Étape | Option | Ce que l'on observe / fait |
|---|---|---|
| 1. Détecter | 8 ou 6 | Le message ORDERS est au statut **51** (rouge dans le moniteur) |
| 2. Analyser | 7 | Erreur `ERR-MAT-001`, segment `E1EDP19`, champ `IDTNR`, valeur `MEC-FLT-H10` |
| 3. Corriger | 10 | Créer la correspondance `MEC-FLT-H10` → `IND-FLT-H10` |
| 4. Retraiter | 9 | Le même message (même DOCNUM) passe au statut **53**, la commande client est créée |
| 5. Terminer | 3 | L'ORDRSP est envoyée puis traitée : le bon de commande est confirmé |

> **Quel bouton choisir ?** Donnée manquante chez le fournisseur (article non relié) : corriger, puis retraiter (9). Contenu faux dans le message (quantité, date, émetteur) : retraiter ne change rien, utiliser l'option 14.

## 5. Où trouver quoi

| Dossier | Contenu |
|---|---|
| `data/` | `erp_customer.db`, `erp_supplier.db` (lisibles avec l'extension VS Code SQLite Viewer) |
| `messages/outbox/` | Messages écrits par un émetteur, pas encore transportés |
| `messages/inbox/` | Messages transportés, en attente de traitement |
| `messages/archive/` | Messages traités avec succès (53) |
| `messages/error/` | Messages en erreur (51, 56) ou doublons (68) |
| `messages/samples/` | Exemples d'ORDERS et d'ORDRSP |
| `reports/` | `monitor.html`, `test_report.md` |

## 6. Problèmes fréquents (Windows)

| Symptôme | Cause | Solution |
|---|---|---|
| « Python est introuvable » ou le Microsoft Store s'ouvre | Alias d'exécution Windows | Paramètres → Alias d'exécution d'application : garder les alias « Python (default) » et « Python install manager », désactiver ceux de « Programme d'installation d'application » ; puis redémarrer VS Code |
| « Le fichier est utilisé par un autre processus » lors d'une remise à zéro | Une base `.db` est ouverte dans SQLite Viewer | Fermer l'onglet de la base, puis relancer |
| `ImportError: cannot import name ...` | Un fichier `.py` n'est pas à jour | Vérifier qu'aucun doublon `fichier (1).py` n'existe dans `src/` |
