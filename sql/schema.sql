-- =====================================================================
-- GAMEFLOW - relational schema (PostgreSQL)
-- Exact translation of the relational model of step 6 and of the
-- Microsoft Access database of step 7: 14 tables, 13 relations,
-- same table names, same column names, same keys and constraints.
-- Referential integrity is enforced without cascade (as in Access).
-- =====================================================================

CREATE TABLE IF NOT EXISTS CLIENT (
    idClient        SERIAL PRIMARY KEY,
    nomClient       VARCHAR(50)  NOT NULL,
    prenomClient    VARCHAR(50)  NOT NULL,
    emailClient     VARCHAR(100) NOT NULL,
    telephoneClient VARCHAR(20),
    adresseClient   VARCHAR(150),
    CONSTRAINT emailUnique UNIQUE (emailClient)            -- query R02
);

CREATE TABLE IF NOT EXISTS CATEGORIE (
    idCategorie          SERIAL PRIMARY KEY,
    nomCategorie         VARCHAR(50) NOT NULL,
    descriptionCategorie TEXT
);

CREATE TABLE IF NOT EXISTS PLATEFORME (
    idPlateforme  SERIAL PRIMARY KEY,
    nomPlateforme VARCHAR(50) NOT NULL
);

CREATE TABLE IF NOT EXISTS PRODUIT (
    idProduit          SERIAL PRIMARY KEY,
    nomProduit         VARCHAR(100)  NOT NULL,
    descriptionProduit TEXT,
    prixVente          NUMERIC(10,2) NOT NULL CHECK (prixVente >= 0),
    poidsProduit       DOUBLE PRECISION CHECK (poidsProduit >= 0),
    stockMinimum       INTEGER NOT NULL DEFAULT 0 CHECK (stockMinimum >= 0),
    idCategorie        INTEGER NOT NULL REFERENCES CATEGORIE (idCategorie)
);

-- Association "Compatible" (PRODUIT 1,n - PLATEFORME 0,n) -> rule 3
CREATE TABLE IF NOT EXISTS COMPATIBLE (
    idProduit    INTEGER NOT NULL REFERENCES PRODUIT (idProduit),
    idPlateforme INTEGER NOT NULL REFERENCES PLATEFORME (idPlateforme),
    PRIMARY KEY (idProduit, idPlateforme)
);

CREATE TABLE IF NOT EXISTS FOURNISSEUR (
    idFournisseur        SERIAL PRIMARY KEY,
    nomFournisseur       VARCHAR(100) NOT NULL,
    emailFournisseur     VARCHAR(100),
    telephoneFournisseur VARCHAR(20),
    adresseFournisseur   VARCHAR(150)
);

CREATE TABLE IF NOT EXISTS APPROVISIONNEMENT (
    idApprovisionnement     SERIAL PRIMARY KEY,
    dateApprovisionnement   DATE NOT NULL,
    statutApprovisionnement VARCHAR(30) NOT NULL,
    idFournisseur           INTEGER NOT NULL REFERENCES FOURNISSEUR (idFournisseur)
);

-- Association "Référencer" (APPROVISIONNEMENT 1,n - PRODUIT 0,n) -> rule 3
CREATE TABLE IF NOT EXISTS LIGNE_APPROVISIONNEMENT (
    idApprovisionnement INTEGER NOT NULL REFERENCES APPROVISIONNEMENT (idApprovisionnement),
    idProduit           INTEGER NOT NULL REFERENCES PRODUIT (idProduit),
    quantiteCommande    INTEGER NOT NULL CHECK (quantiteCommande > 0),
    quantiteRecue       INTEGER NOT NULL DEFAULT 0 CHECK (quantiteRecue >= 0),
    prixAchatUnitaire   NUMERIC(10,2) NOT NULL CHECK (prixAchatUnitaire >= 0),
    PRIMARY KEY (idApprovisionnement, idProduit)
);

CREATE TABLE IF NOT EXISTS COMMANDE (
    idCommande     SERIAL PRIMARY KEY,
    dateCommande   DATE NOT NULL,
    statutCommande VARCHAR(30) NOT NULL,
    idClient       INTEGER NOT NULL REFERENCES CLIENT (idClient)
);

-- Association "Détailler" (COMMANDE 1,n - PRODUIT 0,n) -> rule 3
CREATE TABLE IF NOT EXISTS LIGNE_COMMANDE (
    idCommande        INTEGER NOT NULL REFERENCES COMMANDE (idCommande),
    idProduit         INTEGER NOT NULL REFERENCES PRODUIT (idProduit),
    quantiteCommande  INTEGER NOT NULL CHECK (quantiteCommande > 0),
    prixVenteUnitaire NUMERIC(10,2) NOT NULL CHECK (prixVenteUnitaire >= 0),
    PRIMARY KEY (idCommande, idProduit)
);

-- Association "Donner_lieu" (COMMANDE 0,1 - LIVRAISON 1,1) -> rule 4
CREATE TABLE IF NOT EXISTS LIVRAISON (
    idLivraison     SERIAL PRIMARY KEY,
    dateExpedition  DATE,
    datePrevue      DATE,
    dateEffective   DATE,
    statutLivraison VARCHAR(30) NOT NULL,
    idCommande      INTEGER NOT NULL UNIQUE REFERENCES COMMANDE (idCommande)
);

CREATE TABLE IF NOT EXISTS ENTREPOT (
    idEntrepot      SERIAL PRIMARY KEY,
    nomEntrepot     VARCHAR(100) NOT NULL,
    adresseEntrepot VARCHAR(150),
    villeEntrepot   VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS STOCK (
    idStock            SERIAL PRIMARY KEY,
    quantiteDisponible INTEGER NOT NULL DEFAULT 0 CHECK (quantiteDisponible >= 0),
    idProduit          INTEGER NOT NULL REFERENCES PRODUIT (idProduit),
    idEntrepot         INTEGER NOT NULL REFERENCES ENTREPOT (idEntrepot),
    CONSTRAINT stockProduitEntrepotUnique UNIQUE (idProduit, idEntrepot)
);

CREATE TABLE IF NOT EXISTS MOUVEMENT_STOCK (
    idMouvement       SERIAL PRIMARY KEY,
    dateMouvement     DATE NOT NULL,
    typeMouvement     VARCHAR(20) NOT NULL,
    quantiteMouvement INTEGER NOT NULL CHECK (quantiteMouvement > 0),
    motifMouvement    VARCHAR(150),
    idStock           INTEGER NOT NULL REFERENCES STOCK (idStock)
);

-- Indexes on foreign keys ("Indexé : Oui - Avec doublons" in Access)
CREATE INDEX IF NOT EXISTS ix_produit_categorie   ON PRODUIT (idCategorie);
CREATE INDEX IF NOT EXISTS ix_commande_client     ON COMMANDE (idClient);
CREATE INDEX IF NOT EXISTS ix_appro_fournisseur   ON APPROVISIONNEMENT (idFournisseur);
CREATE INDEX IF NOT EXISTS ix_stock_entrepot      ON STOCK (idEntrepot);
CREATE INDEX IF NOT EXISTS ix_mouvement_stock     ON MOUVEMENT_STOCK (idStock);
