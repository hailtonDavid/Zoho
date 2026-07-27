from urllib.parse import urlparse
import requests

BLOCKED = {
    "facebook.com","instagram.com","linkedin.com","youtube.com","tiktok.com",
    "wikipedia.org","reclameaqui.com.br","jusbrasil.com.br","econodata.com.br"
}

class BraveSearch:
    def __init__(self, key, endpoint):
        self.key = key
        self.endpoint = endpoint

    def find_site(self, company_name, cnpj=None):
        if not self.key:
            raise RuntimeError("BRAVE_SEARCH_API_KEY não configurada.")
        query = f'"{company_name}"'
        if cnpj:
            query += f' "{cnpj}"'
        query += " site oficial contato"
        response = requests.get(
            self.endpoint,
            params={"q": query, "count": 10, "country": "BR", "search_lang": "pt-br"},
            headers={"X-Subscription-Token": self.key, "Accept": "application/json"},
            timeout=20,
        )
        response.raise_for_status()
        for item in response.json().get("web", {}).get("results", []):
            url = item.get("url")
            if not url:
                continue
            host = urlparse(url).netloc.lower().removeprefix("www.")
            if any(host == blocked or host.endswith("." + blocked) for blocked in BLOCKED):
                continue
            return {
                "url": url, "domain": host, "title": item.get("title"),
                "description": item.get("description"), "query": query
            }
        return None
