"""Réglages lus dans les variables d'environnement (fichier .env)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Reglages(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://supplier:supplier@db:5432/supplier"

    # LLM : Groq, offre gratuite
    groq_api_key: str = ""
    groq_modele: str = "openai/gpt-oss-120b"
    groq_url: str = "https://api.groq.com/openai/v1/chat/completions"
    # Prix de l'offre payante de Groq (USD par million de jetons), pour estimer le coût.
    prix_entree_par_million: float = 0.15
    prix_sortie_par_million: float = 0.60
    # Taille maximale du texte envoyé au LLM (la limite gratuite est de 8 000 jetons par minute).
    llm_max_caracteres: int = 5000

    # Moteur de recherche web
    search_provider: str = "tavily"
    search_api_key: str = ""

    # Liste consolidée UE des sanctions financières
    sanctions_url: str = (
        "https://webgate.ec.europa.eu/fsd/fsf/public/files/csvFullSanctionsList_1_1/content"
        "?token=dG9rZW4tMjAxNw"
    )

    # Délai maximal d'une étape parallèle (3 à 6), en secondes
    delai_etape_s: int = 600

    # Recherche CPV : modèle d'embeddings local
    modele_embeddings: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    charger_cpv: bool = True

    # Enregistrement des réponses HTTP (pour les tests d'intégration)
    enregistrer_http: str = ""


reglages = Reglages()
