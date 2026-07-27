from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    embedding_model: str = "all-mpnet-base-v2"
    chroma_persist_dir: str = "./chroma_data"

    class Config:
        env_file = ".env"


settings = Settings()
