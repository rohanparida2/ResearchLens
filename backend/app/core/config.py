import os
from pathlib import Path
from dotenv import dotenv_values, load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / ".env"
_PROCESS_ENV = os.environ.copy()

load_dotenv(dotenv_path=ENV_FILE)

BASE_DIR = PROJECT_ROOT

class Settings:
    # App
    APP_NAME: str = "ResearchLens"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Security
    SECRET_KEY: str = os.getenv(
        "SECRET_KEY",
        os.getenv("APP_SECRET_KEY", "change-this-secret-key-in-production"),
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

    # Database (defaults to SQLite for easy local development)
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{BASE_DIR / 'researchlens.db'}"
    )

    # File Storage
    UPLOAD_DIR: Path = BASE_DIR / "uploads"
    REPORTS_DIR: Path = BASE_DIR / "reports"
    VECTOR_STORE_DIR: Path = BASE_DIR / "vector_store"
    MAX_FILE_SIZE_MB: int = int(os.getenv("MAX_FILE_SIZE_MB", "50"))
    ALLOWED_EXTENSIONS: set = {"pdf", "docx", "txt"}

    # AI / LLM
    AI_PROVIDER: str = "gemini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.8-flash"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")

    # RAG
    CHUNK_SIZE: int = int(os.getenv("CHUNK_SIZE", "800"))
    CHUNK_OVERLAP: int = int(os.getenv("CHUNK_OVERLAP", "100"))
    TOP_K_RESULTS: int = int(os.getenv("TOP_K_RESULTS", "5"))

    # CORS
    CORS_ORIGINS: list = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:5500").split(",")

    def __init__(self):
        self.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        self.VECTOR_STORE_DIR.mkdir(parents=True, exist_ok=True)
        self.reload_ai_settings()

    def reload_ai_settings(self):
        """Refresh AI credentials and model settings from the root .env file."""
        env_file_values = dotenv_values(ENV_FILE)

        def configured_value(name: str, default: str) -> str:
            value = _PROCESS_ENV.get(name)
            if value is None:
                value = env_file_values.get(name, default)
            return str(value if value is not None else default).strip()

        self.AI_PROVIDER = configured_value("AI_PROVIDER", "gemini").lower()
        self.GEMINI_API_KEY = configured_value("GEMINI_API_KEY", "")
        self.GEMINI_MODEL = configured_value("GEMINI_MODEL", "gemini-3.8-flash")
        self.OPENAI_API_KEY = configured_value("OPENAI_API_KEY", "")
        if self.OPENAI_API_KEY.lower() == "sk-your-openai-api-key-here":
            self.OPENAI_API_KEY = ""
        self.OPENAI_MODEL = configured_value("OPENAI_MODEL", "gpt-4o-mini")

settings = Settings()
