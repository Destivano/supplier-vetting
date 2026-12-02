"""Réglages lus dans les variables d'environnement (fichier .env)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Reglages(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://supplier:supplier@db:5432/supplier"

    # LLM : « commandcode » (par défaut) ou « groq »
    llm_fournisseur: str = "commandcode"
    # Command Code (payant), modèle DeepSeek V4.1 Flash. Prix de la liste publique, hors heures de
    # pointe (USD par million de jetons) ; ils doublent de 01 h à 04 h et de 06 h à 10 h UTC en semaine.
    commandcode_api_key: str = ""
    commandcode_modele: str = "deepseek/deepseek-v4.1-flash"
    commandcode_url: str = "https://api.commandcode.ai/provider/v1/chat/completions"
    commandcode_prix_entree: float = 0.15
    commandcode_prix_sortie: float = 0.60
    commandcode_prix_cache: float = 0.003
    # Groq (offre gratuite : 8 000 jetons/minute, 200 000 jetons/jour). Prix de l'offre payante.
    groq_api_key: str = ""
    groq_modele: str = "openai/gpt-oss-120b"
    groq_url: str = "https://api.groq.com/openai/v1/chat/completions"
    groq_prix_entree: float = 0.15
    groq_prix_sortie: float = 0.60
    # Taille maximale du texte envoyé au LLM (limite gratuite de Groq : 8 000 jetons par minute).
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
