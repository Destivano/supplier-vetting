-- Tables de l'application (DESIGN.md § 7). Exécuté au démarrage : idempotent.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS evaluations (
    id              SERIAL PRIMARY KEY,
    parent_id       INTEGER REFERENCES evaluations(id),
    acheteur_id     TEXT NOT NULL,
    demande         JSONB NOT NULL,
    etat            TEXT NOT NULL,
    entite_retenue  JSONB,
    plafond         TEXT,
    progression     JSONB NOT NULL DEFAULT '{}'::jsonb,
    pause           JSONB,
    arret           JSONB,
    synthese        JSONB,
    projet          JSONB,
    erreur          TEXT,
    cree_le         TIMESTAMPTZ NOT NULL DEFAULT now(),
    maj_le          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS sources_cache (
    id              SERIAL PRIMARY KEY,
    source          TEXT NOT NULL,
    cle             TEXT NOT NULL,
    url             TEXT NOT NULL,
    statut_http     INTEGER NOT NULL,
    recupere_le     TIMESTAMPTZ NOT NULL,
    hash            TEXT NOT NULL,
    contenu         TEXT NOT NULL,
    texte_nettoye   TEXT
);
CREATE INDEX IF NOT EXISTS sources_cache_cle ON sources_cache (source, cle, recupere_le DESC);

CREATE TABLE IF NOT EXISTS faits (
    id              SERIAL PRIMARY KEY,
    evaluation_id   INTEGER NOT NULL REFERENCES evaluations(id),
    etape           INTEGER NOT NULL,
    champ           TEXT NOT NULL,
    valeur          TEXT NOT NULL,
    citation        TEXT NOT NULL,
    url             TEXT NOT NULL,
    source_cache_id INTEGER REFERENCES sources_cache(id),
    hash_texte      TEXT,
    version_prompt  TEXT,
    modele          TEXT,
    cree_le         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS faits_evaluation ON faits (evaluation_id, etape);

CREATE TABLE IF NOT EXISTS resultats_etapes (
    id              SERIAL PRIMARY KEY,
    evaluation_id   INTEGER NOT NULL REFERENCES evaluations(id),
    etape           INTEGER NOT NULL,
    statut          TEXT NOT NULL,
    alertes         JSONB NOT NULL,
    regle           TEXT,
    raisons         JSONB NOT NULL,
    manque          JSONB NOT NULL,
    faits_ids       INTEGER[] NOT NULL DEFAULT '{}',
    resultat        JSONB NOT NULL,
    version_regles  TEXT NOT NULL,
    duree_ms        INTEGER,
    cree_le         TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (evaluation_id, etape)
);

-- Piste d'audit : ajout seulement.
CREATE TABLE IF NOT EXISTS actions_acheteur (
    id              SERIAL PRIMARY KEY,
    evaluation_id   INTEGER NOT NULL REFERENCES evaluations(id),
    acheteur_id     TEXT NOT NULL,
    type            TEXT NOT NULL,
    etape           INTEGER,
    affiche         JSONB NOT NULL DEFAULT '{}'::jsonb,
    valeur          JSONB,
    commentaire     TEXT,
    version_regles  TEXT NOT NULL,
    cree_le         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION actions_acheteur_ajout_seulement() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'actions_acheteur : ajout seulement (ni UPDATE ni DELETE)';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS actions_acheteur_protege ON actions_acheteur;
CREATE TRIGGER actions_acheteur_protege
    BEFORE UPDATE OR DELETE ON actions_acheteur
    FOR EACH ROW EXECUTE FUNCTION actions_acheteur_ajout_seulement();

CREATE TABLE IF NOT EXISTS traces_llm (
    id              SERIAL PRIMARY KEY,
    evaluation_id   INTEGER REFERENCES evaluations(id),
    etape           INTEGER,
    modele          TEXT NOT NULL,
    version_prompt  TEXT NOT NULL,
    jetons_entree   INTEGER NOT NULL,
    jetons_sortie   INTEGER NOT NULL,
    cout            DOUBLE PRECISION NOT NULL,
    duree_ms        INTEGER NOT NULL,
    cree_le         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS liste_sanctions (
    date_liste      TEXT NOT NULL,
    entree_id       TEXT NOT NULL,
    type_sujet      TEXT,
    nom             TEXT NOT NULL,
    nom_normalise   TEXT NOT NULL,
    alias           JSONB NOT NULL,
    naissance       JSONB NOT NULL,
    nationalite     JSONB NOT NULL,
    reglement       TEXT
);

CREATE TABLE IF NOT EXISTS cpv (
    code            TEXT PRIMARY KEY,
    libelle         TEXT NOT NULL,
    embedding       vector(384)
);

CREATE TABLE IF NOT EXISTS embeddings_textes (
    texte           TEXT PRIMARY KEY,
    embedding       vector(384) NOT NULL
);
