
from typing import Optional
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

class Settings(BaseSettings):
    
    APP_ENV: str = Field(
        default="development", 
        description="Environment: development, production, test"
        )
    LOG_LEVEL: str = Field(
        default="INFO", 
        description="Logging level"
        )

    GROQ_API_KEY: Optional[str] = Field(default=None, description="Groq API key for LLM calls")

    TAVILY_API_KEY: Optional[str] = Field(
        default=None, 
        description="Tavily Search API key"
        )
    
    FAST_LLM_MODEL: str = Field(
        default="openai/gpt-oss-120b", 
        description="Groq model name"
        )
    EMBEDDING_MODEL: str = Field(
        default="intfloat/multilingual-e5-small", 
        description="Embedding model for vector store"
        )
    EMBEDDING_DIMENSIONS: int = Field(
        default=384, 
        description="Dimensions of the embedding model"
        )
    
    MONGO_URI: Optional[str] = Field(
        default=None,
        description="MongoDB connection URI"
        )
    MONGO_DB_NAME: str = Field(
        default="traffic_law_db", 
        description="MongoDB database name"
        )
    MONGO_COLLECTION: str = Field(
        default="chat_history", 
        description="MongoDB collection name for agent state"
        )
    ENABLE_MONGO_CHECKPOINT: bool = Field(
        default=True,
        description="Use MongoDB checkpointer when MongoDB is reachable"
        )
    
    CHROMA_PERSIST_DIR: str = Field(
        default="./data/chroma_db", 
        description="ChromaDB persistence directory"
        )
    CHROMA_COLLECTION_NAME: str = Field(
        default="traffic_law", 
        description="ChromaDB collection name"
        )
    
    NEO4J_URI: Optional[str] = Field(
        default=None, 
        description="Neo4j connection URI (bolt://...)"
        )
    NEO4J_USERNAME: Optional[str] = Field(
        default="neo4j", 
        description="Neo4j username"
        )
    NEO4J_PASSWORD: Optional[str] = Field(
        default=None, 
        description="Neo4j password"
        )
    
    ENABLE_NEO4J: bool = Field(
        default=False, 
        description="Enable Neo4j graph store"
        )
    ENABLE_WEB_SEARCH: bool = Field(
        default=True, 
        description="Enable web search fallback"
        )
    
    MAX_RETRIEVAL_DOCS: int = Field(
        default=10, 
        description="Max documents to retrieve from vector store"
        )
    MAX_WEB_SEARCH_RESULTS: int = Field(
        default=3, 
        description="Max web search results"
        )
    REWRITE_HISTORY_WINDOW: int = Field(
        default=5, 
        description="Number of previous messages to include in rewrite context"
        )
    DEFAULT_TEMPERATURE: float = Field(
        default=0.1, 
        description="LLM temperature (0=deterministic, 1=creative)"
        )
    DEFAULT_TIMEOUT: int = Field(
        default=30, 
        description="LLM request timeout in seconds"
        )
    
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )
    
    @field_validator("APP_ENV", mode="before")
    def validate_env(cls, v):
        allowed = ["development", "production", "test"]
        if v not in allowed:
            raise ValueError(f"APP_ENV must be one of {allowed}, got '{v}'")
        return v

    @field_validator("LOG_LEVEL", mode="before")
    def validate_log_level(cls, v):
        allowed = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        v_upper = v.upper()
        if v_upper not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {allowed}, got '{v}'")
        return v_upper

    @field_validator("DEFAULT_TEMPERATURE", mode="before")
    def validate_temperature(cls, v):
        try:
            v = float(v)
        except ValueError:
            raise ValueError(f"DEFAULT_TEMPERATURE must be a float, got '{v}'")

        if not 0.0 <= v <= 2.0:
            raise ValueError(f"DEFAULT_TEMPERATURE must be between 0.0 and 2.0, got {v}")
        return v

    def has_neo4j(self) -> bool:
        return bool(self.ENABLE_NEO4J and self.NEO4J_URI and self.NEO4J_PASSWORD)

    def has_web_search(self) -> bool:
        return bool(self.ENABLE_WEB_SEARCH and self.TAVILY_API_KEY)

    def has_mongo_checkpoint(self) -> bool:
        return bool(self.ENABLE_MONGO_CHECKPOINT and self.MONGO_URI and self.MONGO_DB_NAME)

    def has_llm(self) -> bool:
        return bool(self.GROQ_API_KEY)

try:
    settings = Settings()
except Exception as e:
    print(f"Failed to load settings: {e}")
    print("Please check your .env file and environment variables.")
    raise
