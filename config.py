import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "altere-em-producao")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'instance' / 'collector.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    PIPELINE_VERSION = os.getenv("PIPELINE_VERSION", "collector-v4.1")

    INSTANCE_DIR = BASE_DIR / "instance"
    DOWNLOAD_DIR = INSTANCE_DIR / "downloads"
    EXPORT_DIR = INSTANCE_DIR / "exports"

    RFB_CNPJ_BASE_URL = os.getenv(
        "RFB_CNPJ_BASE_URL",
        "https://arquivos.receitafederal.gov.br/dados/cnpj/dados_abertos_cnpj/",
    )
    RFB_DOWNLOAD_TIMEOUT = int(os.getenv("RFB_DOWNLOAD_TIMEOUT", "300"))

    BRAVE_SEARCH_API_KEY = os.getenv("BRAVE_SEARCH_API_KEY", "")
    BRAVE_SEARCH_ENDPOINT = os.getenv(
        "BRAVE_SEARCH_ENDPOINT",
        "https://api.search.brave.com/res/v1/web/search",
    )

    CRAWLER_USER_AGENT = os.getenv(
        "CRAWLER_USER_AGENT",
        "ZohoMarketResearchBot/4.1 (+contato-do-responsavel)",
    )
    CRAWLER_TIMEOUT = int(os.getenv("CRAWLER_TIMEOUT", "15"))
    CRAWLER_DELAY_SECONDS = float(os.getenv("CRAWLER_DELAY_SECONDS", "1"))
    CRAWLER_MAX_PAGES = int(os.getenv("CRAWLER_MAX_PAGES", "15"))

    DNS_TIMEOUT = float(os.getenv("DNS_TIMEOUT", "5"))
    DNS_LIFETIME = float(os.getenv("DNS_LIFETIME", "8"))

    TRANCO_DOWNLOAD_TIMEOUT = int(os.getenv("TRANCO_DOWNLOAD_TIMEOUT", "180"))

    BUILTWITH_API_KEY = os.getenv("BUILTWITH_API_KEY", "")
    WAPPALYZER_API_KEY = os.getenv("WAPPALYZER_API_KEY", "")
    STORELEADS_API_KEY = os.getenv("STORELEADS_API_KEY", "")
    SIMILARWEB_API_KEY = os.getenv("SIMILARWEB_API_KEY", "")
    DNSLYTICS_API_KEY = os.getenv("DNSLYTICS_API_KEY", "")
    PUBLICWWW_API_KEY = os.getenv("PUBLICWWW_API_KEY", "")
