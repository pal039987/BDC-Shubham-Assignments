from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/


class Settings(BaseSettings):
    GOOGLE_API_KEY: str = ""
    TAVILY_API_KEY: str = ""

    GEMINI_MODEL: str = "gemini-flash-lite-latest"
    VISION_MODEL: str = "gemini-3.8-flash"
    EMBEDDING_MODEL: str = "models/gemini-embedding-001"

    CHROMA_PERSIST_DIR: str = str(BASE_DIR / "data" / "chroma_db")
    SQLITE_DB_PATH: str = str(BASE_DIR / "data" / "chat_history.db")
    UPLOAD_DIR: str = str(BASE_DIR / "data" / "uploads")

    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    TOP_K_RESULTS: int = 4

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

# Ensure required storage directories exist
Path(settings.CHROMA_PERSIST_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.SQLITE_DB_PATH).parent.mkdir(parents=True, exist_ok=True)
