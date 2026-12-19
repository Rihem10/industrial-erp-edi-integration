# Flux de Processus
## AS-IS / TO-BE — Commande intersociétés MECATECH ↔ INDUSPARTS

| Élément | Valeur |
|---|---|
| Document | Flux de processus métier |
| Version | 1.0 |
| Date | 18/12/2026 |
| Documents liés | [Spécifications fonctionnelles](functional_specifications.md) · [Architecture](architecture.md) |

---

## 1. Processus de bout en bout : P2P et O2C

Le flux relie deux processus SAP standard :

| Côté | Processus | Étapes couvertes par le projet | Étapes hors périmètre |
|---|---|---|---|
| Client (ERP A) | **Procure-to-Pay** (MM) | Bon de commande → confirmation fournisseur | Réception de marchandises, contrôle de facture, paiement |
| Fournisseur (ERP B) | **Order-to-Cash** (SD) | Commande client → confirmation | Livraison, facturation, encaissement |

```mermaid
flowchart LR
    subgraph P2P["Procure-to-Pay — ERP A"]
        direction LR
        a1[Besoin] --> a2[Bon de commande]:::scope --> a3[Confirmation]:::scope --> a4[Réception] --> a5[Facture] --> a6[Paiement]
    end
    subgraph O2C["Order-to-Cash — ERP B"]
        direction LR
        b1[Commande client]:::scope --> b2[Disponibilité]:::scope --> b3[Confirmation]:::scope --> b4[Livraison] --> b5[Facture] --> b6[Encaissement]
    end
    a2 -. ORDERS .-> b1
    b3 -. ORDRSP .-> a3
    classDef scope fill:#1f6feb,color:#fff,stroke:#1f6feb
```

Les étapes en **bleu** sont couvertes par le projet.

---

## 2. Processus actuel (AS-IS) : manuel

```mermaid
sequenceDiagram
    actor Ach as Acheteur MECATECH
    participant A as ERP A
    actor ADV as ADV INDUSPARTS
    participant B as ERP B

    Ach->>A: Crée le bon de commande
    A-->>Ach: PDF du bon de commande
    Ach->>ADV: E-mail avec le PDF
    Note over ADV: Délai : 24 à 48 h
    ADV->>B: Ressaisie manuelle (risque d'erreur)
    ADV->>ADV: Vérifie le stock
    ADV->>Ach: E-mail ou appel : quantités et dates
    Ach->>A: Mise à jour manuelle (souvent oubliée)
```

| Point de douleur | Conséquence |
|---|---|
| Double saisie | Erreurs de code article et de quantité |
| Délai de 24 à 48 h | Planification de production retardée |
| Confirmation non saisie dans ERP A | Le calcul des besoins (MRP) s'appuie sur des dates fausses |
| Aucun historique | Litiges impossibles à trancher |

---

## 3. Processus cible (TO-BE) : EDI automatisé

### 3.1 Diagramme de séquence complet

```mermaid
sequenceDiagram
    actor Ach as Acheteur MECATECH
    participant A as ERP A (MM)
    participant EDI as Couche EDI
    participant B as ERP B (SD)

    Ach->>A: Crée le bon de commande 4500000001
    A->>EDI: Génère ORDERS (statut 30)
    EDI->>EDI: Dépose dans outbox (statut 03)
    A->>A: Bon de commande = SENT
    EDI->>B: Transfert vers inbox (statut 64)

    B->>B: Contrôles de structure, doublon, partenaire
    B->>B: Mapping des articles, unités, dates
    B->>B: Contrôle de disponibilité par poste
    B->>B: Crée la commande client 1000001
    B->>EDI: ORDERS = 53, génère ORDRSP (30 → 03)

    EDI->>A: ORDRSP reçu (statut 64)
    A->>A: Rattache au bon de commande 4500000001
    A->>A: Enregistre les confirmations (≈ EKES)
    A->>EDI: ORDRSP = 53
    A-->>Ach: Bon de commande CONFIRMED / PARTIALLY_CONFIRMED / REJECTED
```

### 3.2 Logigramme du traitement entrant ORDERS (ERP B)

```mermaid
flowchart TD
    S([ORDERS reçu — statut 64]) --> C1{Structure valide ?}
    C1 -- Non --> E1[51 · ERR-STR-001]
    C1 -- Oui --> C2{DOCNUM déjà traité ?}
    C2 -- Oui --> E2[68 · ERR-DUP-001]
    C2 -- Non --> C3{Émetteur connu ?}
    C3 -- Non --> E3[56 · ERR-PRT-001]
    C3 -- Oui --> C4{Client identifié ?}
    C4 -- Non --> E4[51 · ERR-PRT-002]
    C4 -- Oui --> L[[Pour chaque poste]]
    L --> C5{Correspondance d'article ?}
    C5 -- Non --> E5[51 · ERR-MAT-001]
    C5 -- Oui --> C6{Quantité > 0 ?}
    C6 -- Non --> E6[51 · ERR-QTY-001]
    C6 -- Oui --> C7{Date présente et non passée ?}
    C7 -- Non --> E7[51 · ERR-DAT-001 / 002]
    C7 -- Oui --> OK{Tous les postes OK ?}
    OK -- Oui --> ATP[Contrôle de disponibilité]
    ATP --> SO[Création de la commande client]
    SO --> R[Génération ORDRSP]
    R --> F([ORDERS — statut 53])

    E1 & E4 & E5 & E6 & E7 --> ERR[(error/ + journal d'erreurs)]
    E3 --> ERR
    E2 --> ERR
```

> **Règle RG-16 (tout ou rien) :** tous les postes sont contrôlés **avant** la création de la commande. Une seule erreur bloque tout le message, comme dans SAP où un IDoc au statut 51 ne crée aucun document.

### 3.3 Contrôle de disponibilité (par poste)

```mermaid
flowchart LR
    Q[Quantité convertie en unité fournisseur] --> D{Stock disponible ?}
    D -- "stock ≥ quantité" --> C1[1 échéance · CONFIRMED]
    D -- "stock < quantité" --> R{Réapprovisionnement planifié ?}
    R -- Oui --> C4[2 échéances : disponible maintenant + reliquat à J + délai · CONFIRMED]
    R -- "Non, stock > 0" --> C2[Stock confirmé · PARTIALLY_CONFIRMED]
    R -- "Non, stock = 0" --> C3[Quantité confirmée 0 · REJECTED]
    C1 & C2 & C4 --> DT[Date de la 1re échéance = max date souhaitée, aujourd'hui + 3 jours]
```

### 3.4 Traitement entrant ORDRSP (ERP A)

```mermaid
flowchart TD
    S([ORDRSP reçu — statut 64]) --> C1{Bon de commande référencé existe ?}
    C1 -- Non --> E1[51 · ERR-PO-001]
    C1 -- Oui --> U[Enregistre la confirmation par poste]
    U --> P{Prix confirmé = prix du bon de commande ?}
    P -- Non --> W[Avertissement WRN-PRC-001]
    P -- Oui --> D{Date confirmée après la date demandée ?}
    W --> D
    D -- Oui --> WD[Avertissement WRN-DAT-001]
    D -- Non --> ST
    WD --> ST[Calcul du statut global du bon de commande]
    ST --> F([ORDRSP — statut 53])
```

---

## 4. Gestion des erreurs et retraitement

```mermaid
sequenceDiagram
    actor Sup as Support EDI
    participant B as ERP B
    participant Mon as Moniteur (≈ WE02)

    B->>B: ORDERS avec MEC-FLT-H10 (nouvel article)
    B->>Mon: Statut 51 · ERR-MAT-001
    Sup->>Mon: Consulte l'erreur
    Sup->>B: Crée la correspondance MEC-FLT-H10 → IND-FLT-H10 (≈ VD51)
    Sup->>B: Retraite le message (≈ BD87)
    B->>B: Nouveau contrôle → commande client créée
    B->>Mon: Statut 53
```

| Statut | Action possible | Équivalent SAP |
|---|---|---|
| 51 | Corriger la donnée de base, puis retraiter | BD87 |
| 56 | Créer le partenaire, puis retraiter | WE20 + BD87 |
| 68 | Aucune (archivé) | Statut 68 « pas de traitement ultérieur » |

---

## 5. Gains attendus

| Indicateur | AS-IS | TO-BE |
|---|---|---|
| Délai de confirmation | 24 à 48 h | Quelques secondes |
| Saisies manuelles par commande | 2 (ADV + acheteur) | 0 |
| Erreurs de code article | Fréquentes | Bloquées par le mapping (ERR-MAT-001) |
| Confirmations visibles dans ERP A | Partielles | 100 % |
| Traçabilité | E-mails | Historique complet des statuts par message |

---

## 6. RACI simplifié

| Activité | Acheteur | ADV | Support EDI | Système |
|---|---|---|---|---|
| Création du bon de commande | **R/A** | — | — | — |
| Émission ORDERS | I | — | — | **R** |
| Création de la commande client | — | I | — | **R** |
| Gestion des ruptures de stock | I | **R/A** | — | C |
| Analyse des erreurs | — | C | **R/A** | — |
| Retraitement | — | — | **R/A** | — |
| Maintenance des correspondances d'articles | — | **R/A** | C | — |

R = Réalise · A = Approuve · C = Consulté · I = Informé
