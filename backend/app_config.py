from pathlib import Path
from pydantic import BaseSettings

project_root = Path(__file__).resolve().parent.parent


class _AppSecrets(BaseSettings):
    airtable_client_id: str = ""
    airtable_client_secret: str = ""
    notion_client_id: str = ""
    notion_client_secret: str = ""
    hubspot_client_id: str = ""
    hubspot_client_secret: str = ""

    class Config:
        env_file = project_root / "secrets/.backend.env"


app_secrets = _AppSecrets()
