-- =====================================================================
-- Application tables (outside the 14-table academic model).
-- They are prefixed with APP_ so the GAMEFLOW model stays untouched:
--   APP_UTILISATEUR : accounts that can log into the web app
--   APP_IMAGE_PRODUIT : optional real photo uploaded for a product
-- =====================================================================

CREATE TABLE IF NOT EXISTS APP_UTILISATEUR (
    idUtilisateur SERIAL PRIMARY KEY,
    login         VARCHAR(50)  NOT NULL UNIQUE,
    nomAffiche    VARCHAR(100) NOT NULL,
    motDePasse    VARCHAR(255) NOT NULL,           -- salted hash, never plain text
    role          VARCHAR(20)  NOT NULL CHECK (role IN ('admin', 'lecteur')),
    dateCreation  TIMESTAMP    NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS APP_IMAGE_PRODUIT (
    idProduit   INTEGER PRIMARY KEY REFERENCES PRODUIT (idProduit),
    typeMime    VARCHAR(50) NOT NULL,
    contenu     BYTEA       NOT NULL,
    dateAjout   TIMESTAMP   NOT NULL DEFAULT NOW()
);
