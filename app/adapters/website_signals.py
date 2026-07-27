import re
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
from .base import AdapterResult, SourceAdapter

TECH_PATTERNS = {
    "SHOPIFY": [r"cdn\.shopify\.com", r"Shopify"],
    "MAGENTO": [r"Magento", r"mage/"],
    "WOOCOMMERCE": [r"woocommerce"],
    "REACT": [r"react", r"_next/static"],
    "ANGULAR": [r"ng-version", r"angular"],
    "VUE": [r"vue"],
    "AWS": [r"amazonaws\.com", r"cloudfront\.net"],
    "GCP": [r"googleapis\.com", r"googleusercontent\.com"],
    "AZURE": [r"azure", r"windows\.net"],
}

SOCIAL_DOMAINS = {
    "LINKEDIN": "linkedin.com",
    "INSTAGRAM": "instagram.com",
    "FACEBOOK": "facebook.com",
    "TIKTOK": "tiktok.com",
    "YOUTUBE": "youtube.com",
}

class WebsiteSignalAdapter(SourceAdapter):
    source_name = "SITE_CORPORATIVO"

    def collect(self, url, **kwargs):
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; MarketIntelligenceBot/1.0; contato=responsavel-do-projeto)"
        }
        try:
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            html = response.text
            soup = BeautifulSoup(html, "html.parser")
            technologies = [
                name for name, patterns in TECH_PATTERNS.items()
                if any(re.search(pattern, html, re.I) for pattern in patterns)
            ]
            socials = []
            for anchor in soup.select("a[href]"):
                href = urljoin(url, anchor.get("href", ""))
                for name, domain in SOCIAL_DOMAINS.items():
                    if domain in href.lower():
                        socials.append(name)

            record = {
                "dominio_principal": url,
                "tecnologias_detectadas": sorted(set(technologies)),
                "presenca_redes_sociais": sorted(set(socials)),
                "descricao_site": " ".join(soup.stripped_strings)[:5000],
            }
            return AdapterResult(
                source_name=self.source_name,
                records=[record],
                metadata={"status_code": response.status_code, "url": url},
            )
        except Exception as exc:
            return AdapterResult(
                source_name=self.source_name,
                errors=[str(exc)],
                metadata={"url": url},
            )
