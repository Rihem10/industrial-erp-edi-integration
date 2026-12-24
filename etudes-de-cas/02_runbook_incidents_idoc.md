# Étude de cas 2 – Runbook de support : incidents IDoc ORDERS / ORDRSP

| Élément | Valeur |
|---|---|
| Public | Support EDI (niveau 1), consultant SAP MM/SD (niveau 2), équipe technique Basis (niveau 3) |
| Périmètre | Flux ORDERS et ORDRSP entre MECATECH (ERP A) et INDUSPARTS (ERP B) |
| Statut | **Conçu à partir du fonctionnement standard des IDocs, non testé sur un système SAP.** Les incidents 51, 56, 68 et le retraitement sont reproduits dans le simulateur (scénarios T4 à T9, T12, T15 à T20) |
| Objectif | Qu'un utilisateur du support sache, pour chaque incident : **reconnaître le symptôme, trouver la cause, corriger, retraiter, éviter qu'il se reproduise** |

---

## 1. Méthode en 5 étapes (pour tout incident)

| Étape | Question | Outil principal |
|---|---|---|
| 1. Détecter | Quel IDoc, quel statut, depuis quand ? | WE02 / WE05 (liste des IDocs), WE09 (recherche par contenu, par ex. n° de bon de commande) |
| 2. Qualifier | Erreur **technique** (transport, partenaire) ou **applicative** (données, règles) ? | Statut + texte du statut dans l'IDoc |
| 3. Analyser | Quel segment, quel champ, quelle valeur ? | Données de l'IDoc dans WE02, documentation du type de base (WE60) |
| 4. Corriger | Corriger la **cause** (donnée de base, paramétrage), jamais seulement le symptôme | Transaction de la donnée concernée (VD51, VOE2, WE20…) |
| 5. Retraiter et clôturer | Le même IDoc passe-t-il au statut final ? Le métier est-il informé ? | BD87, puis contrôle du document créé (VA03, ME23N) |

> **Règle d'or :** quand la cause est chez le destinataire, on **retraite** l'IDoc existant après correction, au lieu de demander un nouvel envoi. Quand le contenu envoyé est faux, on clôture l'IDoc refusé et l'émetteur en envoie un nouveau. On garde ainsi la traçabilité et on évite les doublons.

## 2. Rappel des statuts utilisés dans ce runbook

| Statut | Sens | Direction | Bon ou mauvais |
|---|---|---|---|
| 30 | IDoc prêt pour l'envoi | Sortant | En attente |
| 02 | Erreur lors du passage au port | Sortant | ❌ Technique |
| 26 | Erreur au contrôle de syntaxe | Sortant | ❌ Technique |
| 29 | Erreur dans le service ALE | Sortant | ❌ Paramétrage |
| 03 | Données transmises au port | Sortant | ✅ (côté émetteur) |
| 64 | IDoc prêt à être transmis à l'application | Entrant | En attente |
| 56 | IDoc avec erreurs ajouté (profil partenaire non trouvé) | Entrant | ❌ Paramétrage |
| 51 | Document applicatif non créé | Entrant | ❌ Données / règles |
| 53 | Document applicatif créé | Entrant | ✅ |
| 68 | Erreur, pas de traitement ultérieur | Entrant | Clôturé volontairement |

## 3. Matrice d'escalade

| Niveau | Qui | Traite | Délai cible (hypothèse) |
|---|---|---|---|
| N1 | Support EDI | Détection, qualification, retraitement après correction des données | Jour même |
| N2 | Consultant SAP MM/SD | Paramétrage (profils partenaires, sorties, conversions), analyse fonctionnelle | 1 jour ouvré |
| N3 | Équipe technique Basis | Destinations RFC, ports, files tRFC, jobs d'arrière-plan | Selon criticité |

---

## 4. Catalogue des incidents

### INC-01 · ORDERS sortant au statut 02 (ERP A)

| Rubrique | Contenu |
|---|---|
| Symptôme | Le bon de commande est sauvegardé, la sortie NEU est traitée, mais l'IDoc reste au statut **02** |
| Cause probable | Destination RFC indisponible ou mal paramétrée, port incorrect |
| Diagnostic | WE02 : lire le texte du statut 02 → SM59 : tester la connexion de la destination `INDCLNT200` |
| Correction | N3 : rétablir la destination (hôte, utilisateur technique, mot de passe) ; N2 : vérifier le port dans WE21 et dans le profil partenaire (WE20) |
| Retraitement | BD87 : sélectionner les IDocs au statut 02 → Traiter → statut **03** |
| Prévention | Surveillance quotidienne des statuts sortants ; alerte sur les destinations RFC |
| Simulateur | Non simulé (transport par dossiers) |

### INC-02 · ORDERS bloqué au statut 30 (ERP A)

| Rubrique | Contenu |
|---|---|
| Symptôme | L'IDoc est créé mais **n'est jamais envoyé** : il reste au statut 30 |
| Cause probable | Profil partenaire sortant en mode **« Collecter les IDocs »** sans job d'envoi planifié |
| Diagnostic | WE20 → partenaire 300045 (LI) → ORDERS : vérifier le mode de traitement |
| Correction | Soit passer en « Transférer l'IDoc immédiatement », soit planifier le programme d'envoi **RSEOUT00** en job périodique (choix à faire avec le métier selon les volumes) |
| Retraitement | Exécuter RSEOUT00 pour les IDocs concernés → statut **03** |
| Prévention | Documenter le mode choisi dans le dossier de paramétrage (étude de cas 1, §5.1) |
| Simulateur | Statut 30 visible avant le transport |

### INC-03 · Statut 03 chez MECATECH, mais aucun IDoc chez INDUSPARTS

| Rubrique | Contenu |
|---|---|
| Symptôme | ERP A affiche 03 (transmis au port), ERP B ne trouve rien dans WE02 |
| Cause probable | Appel tRFC bloqué en file d'attente (connexion ou autorisation de l'utilisateur technique) |
| Diagnostic | ERP A : **SM58** (appels tRFC en erreur) → lire le message d'erreur |
| Correction | N3 : corriger la connexion ou les autorisations |
| Retraitement | SM58 : relancer l'appel → l'IDoc apparaît dans ERP B |
| Prévention | Surveillance de SM58 ; le statut 03 signifie « remis au port », pas « reçu par le partenaire » |
| Simulateur | Non simulé |

### INC-04 · ORDERS entrant au statut 56 (ERP B)

| Rubrique | Contenu |
|---|---|
| Symptôme | L'IDoc arrive chez INDUSPARTS mais tombe au statut **56** |
| Cause probable | Aucun profil partenaire entrant ne correspond à l'émetteur de l'enregistrement de contrôle (numéro, type `LS`/`KU`, fonction partenaire ou type de message) |
| Diagnostic | WE02 → enregistrement de contrôle : relever `SNDPRT`, `SNDPRN`, `MESTYP` → WE20 : comparer avec le profil existant |
| Correction | N2 : créer ou corriger le profil partenaire entrant (ORDERS, code de traitement `ORDE`) |
| Retraitement | BD87 : retraiter l'IDoc → statut 64 puis **53** (comportement à confirmer sur le système cible) |
| Prévention | Test avec WE19 avant la mise en production de chaque nouveau partenaire |
| Simulateur | **T5** : émetteur inconnu → 56, ERR-PRT-001 |

### INC-05 · ORDERS au statut 51 : article non trouvé (ERP B)

| Rubrique | Contenu |
|---|---|
| Symptôme | Statut **51**, aucune commande client créée ; le texte du statut indique un article non déterminé |
| Cause probable | Nouvel article commandé par MECATECH sans **fiche info client-article** chez INDUSPARTS |
| Diagnostic | WE02 → segment `E1EDP19` (qualifiant 001) → relever l'article client (ex. `MEC-FLT-H10`) |
| Correction | ADV INDUSPARTS : créer la fiche info client-article dans **VD51** (`MEC-FLT-H10` → `IND-FLT-H10`) |
| Retraitement | BD87 → même IDoc, statut **53**, commande client créée |
| Prévention | Procédure de création d'article : chaque nouvel article vendu à un client EDI doit avoir sa correspondance avant la première commande |
| Simulateur | **T4** puis **T9** : 51 ERR-MAT-001 → correspondance créée → retraitement → 53 |

### INC-06 · ORDERS au statut 51 : domaine commercial non déterminé (ERP B)

| Rubrique | Contenu |
|---|---|
| Symptôme | Statut **51**, la commande ne peut pas être créée faute d'organisation commerciale |
| Cause probable | Entrée absente dans la table **EDSDC** pour le couple client / numéro de fournisseur |
| Diagnostic | WE02 → segment partenaire `E1EDKA1` (fonction `LF`) : numéro `300045` → VOE2 : chercher l'entrée pour le client 100210 |
| Correction | N2 : créer l'entrée VOE2 : client `100210` + fournisseur `300045` → `IND1` / `10` / `00` |
| Retraitement | BD87 → statut **53** |
| Prévention | Checklist de mise en service d'un partenaire EDI (WE20 + VOE2 + VOE4 + VD51) |
| Simulateur | Non simulé (segment `E1EDK14` informatif) |

### INC-07 · ORDERS au statut 51 : client non identifié (ERP B)

| Rubrique | Contenu |
|---|---|
| Symptôme | Statut **51**, donneur d'ordre non trouvé |
| Cause probable | Le numéro reçu dans `E1EDKA1` (fonction `AG`) est vide ou ne correspond à aucun client : champ « notre n° de compte » vide sur la fiche fournisseur dans ERP A, ou conversion **EDPAR** manquante dans ERP B |
| Diagnostic | WE02 → `E1EDKA1` / `AG` / `PARTN` → ERP A : fiche fournisseur 300045 (EIKTO) ; ERP B : VOE4 |
| Correction | ERP A : renseigner `100210` sur la fiche fournisseur (puis renvoyer) ; ou ERP B : créer la conversion dans VOE4 (puis retraiter) |
| Retraitement | Selon le côté corrigé : renvoi de la sortie NEU depuis ME22N, ou BD87 dans ERP B |
| Prévention | Contrôle de la fiche fournisseur lors du passage d'un fournisseur en EDI |
| Simulateur | **T16** : ERR-PRT-002 (client inconnu) |

### INC-08 · ORDERS bloqué au statut 64 (ERP B)

| Rubrique | Contenu |
|---|---|
| Symptôme | L'IDoc est reçu mais **jamais traité** : il reste au statut 64 |
| Cause probable | Profil partenaire entrant en mode **« Déclencher par programme d'arrière-plan »** sans job planifié |
| Diagnostic | WE20 → partenaire 100210 → ORDERS entrant : mode de traitement |
| Correction | Planifier le programme **RBDAPP01** en job périodique, ou passer en traitement immédiat |
| Retraitement | Exécuter RBDAPP01 (ou BD87) → statut **53** |
| Prévention | Choix du mode documenté : le traitement différé lisse la charge, le traitement immédiat donne une confirmation plus rapide |
| Simulateur | Statut 64 visible entre la réception et le traitement |

### INC-09 · ORDRSP au statut 51 chez MECATECH (ERP A)

| Rubrique | Contenu |
|---|---|
| Symptôme | INDUSPARTS a bien confirmé (ORDERS 53, ORDRSP 03), mais l'ORDRSP tombe au statut **51** chez MECATECH |
| Cause probable | L'ORDRSP fait référence à un bon de commande ou à un poste inconnu, ou l'article ne correspond pas au poste |
| Diagnostic | WE02 → texte du statut ; ME23N → poste → onglet Confirmations ; vérifier la référence au bon de commande dans l'ORDRSP (`E1EDK02`, qualifiant 001) |
| Correction | Vérifier la référence avec INDUSPARTS et demander une confirmation corrigée ; corriger la donnée en cause si elle est chez MECATECH |
| Retraitement | BD87 si la donnée corrigée est chez MECATECH ; sinon traitement du nouvel ORDRSP. **Cas proche :** ORDRSP au statut 53 mais aucune quantité confirmée visible → vérifier la clé de contrôle de confirmation du poste (ME22N, durablement ME12) |
| Prévention | Clé de confirmation par défaut pour les fournisseurs EDI |
| Simulateur | **T18** : ERR-PO-001 (bon de commande inconnu) |

### INC-10 · Commande reçue deux fois

| Rubrique | Contenu |
|---|---|
| Symptôme | Deux commandes client identiques chez INDUSPARTS pour le même bon de commande |
| Cause probable | Sortie NEU renvoyée manuellement chez MECATECH, ou renvoi par un middleware |
| Diagnostic | WE09 : rechercher le n° de bon de commande `4500000xxx` dans les IDocs ; VA05 : lister les commandes du client avec cette référence |
| Correction | ADV : supprimer ou refuser la commande en double ; support : passer l'IDoc en double au statut **68** pour qu'il ne soit jamais retraité (programme standard de changement de statut, par ex. RC1_IDOC_SET_STATUS, à valider sur le système) |
| Retraitement | Aucun : un IDoc au statut 68 n'est pas retraité |
| Prévention | Activer le contrôle du n° de commande client sur le type de document de vente (avertissement en cas de doublon) ; règle : ne jamais renvoyer une sortie sans vérifier l'état chez le partenaire |
| Simulateur | **T8** (doublon → 68) et **T12** (retraitement interdit) |

### INC-11 · Confirmation avec une date plus tardive (incident métier)

| Rubrique | Contenu |
|---|---|
| Symptôme | ORDRSP au statut **53**, mais la date confirmée dépasse la date demandée |
| Cause | Stock insuffisant chez INDUSPARTS, reliquat confirmé à la date de réapprovisionnement |
| Diagnostic | ME23N → onglet Confirmations : deux lignes (quantité disponible + reliquat) |
| Action | Ce n'est **pas** un incident technique : l'IDoc est correct. L'acheteur décide, avec le planificateur, d'accepter la livraison fractionnée ou de chercher une autre source |
| Prévention | Liste de suivi des confirmations en retard pour les acheteurs |
| Simulateur | **T13** et **T14** (WRN-DAT-001) |

---

## 5. Aide-mémoire des outils

| Besoin | Transaction / programme |
|---|---|
| Lister et afficher les IDocs | WE02, WE05 |
| Rechercher un IDoc par son contenu | WE09 |
| Retraiter des IDocs | BD87 |
| Tester un IDoc entrant | WE19 |
| Documentation d'un type de base | WE60 |
| Profils partenaires / ports | WE20 / WE21 |
| Destinations RFC / files tRFC | SM59 / SM58 |
| Envoi des IDocs collectés / traitement entrant différé | RSEOUT00 / RBDAPP01 |
| Données de base de la correspondance | VD51 (articles), VOE2 (domaine commercial), VOE4 (partenaires) |

## 6. Indicateurs de suivi du support (proposés)

| Indicateur | Définition | Cible (hypothèse) |
|---|---|---|
| IDocs en erreur ouverts | Nombre d'IDocs aux statuts 02, 29, 51, 56 non traités | 0 en fin de journée |
| Délai de résolution | Temps entre l'arrivée en erreur et le statut final | < 1 jour ouvré |
| Taux de traitement automatique | IDocs passés directement au statut 53 ÷ IDocs reçus | > 95 % |
| Causes récurrentes | Répartition des erreurs par cause (article, client, partenaire…) | Revue mensuelle avec le métier |
