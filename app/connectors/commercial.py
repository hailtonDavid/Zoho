from datetime import date, timedelta
from urllib.parse import quote
import requests
from .base import ConnectorError, ConnectorResult

def _require(value, name):
    if not value:
        raise ConnectorError(f"{name} não configurada.")
    return value

def _walk_technology_objects(value):
    """Extrai objetos de tecnologia sem depender rigidamente do formato do fornecedor."""
    found = []
    if isinstance(value, dict):
        name = (
            value.get("Name") or value.get("name") or
            value.get("Tag") or value.get("tag") or
            value.get("slug")
        )
        categories = value.get("Categories") or value.get("categories") or []
        if name and (
            "technology" in " ".join(str(k).lower() for k in value.keys())
            or categories
            or any(k in value for k in ("FirstDetected", "LastDetected", "versions", "cpe"))
        ):
            category_names = []
            if isinstance(categories, list):
                for item in categories:
                    if isinstance(item, dict):
                        category_names.append(item.get("name") or item.get("Name") or "")
                    else:
                        category_names.append(str(item))
            found.append({
                "technology": str(name),
                "category": ", ".join(filter(None, category_names)) or None,
                "evidence_value": str(value)[:2000],
            })
        for child in value.values():
            found.extend(_walk_technology_objects(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_walk_technology_objects(child))
    return found

def _dedupe_technologies(items):
    output = []
    seen = set()
    for item in items:
        key = item.get("technology", "").strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        output.append(item)
    return output

def _find_numeric(value, preferred_keys):
    matches = []
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in preferred_keys and isinstance(child, (int, float)):
                matches.append(float(child))
            matches.extend(_find_numeric(child, preferred_keys))
    elif isinstance(value, list):
        for child in value:
            matches.extend(_find_numeric(child, preferred_keys))
    return matches

class BuiltWithConnector:
    source_code = "BUILTWITH"

    def __init__(self, api_key, timeout=30):
        self.api_key = _require(api_key, "BUILTWITH_API_KEY")
        self.timeout = timeout

    def lookup(self, domain):
        response = requests.get(
            "https://api.builtwith.com/v23/api.json",
            params={
                "KEY": self.api_key,
                "LOOKUP": domain,
                "LIVEONLY": "yes",
                "NOPII": "yes",
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        technologies = _dedupe_technologies(_walk_technology_objects(payload))
        for item in technologies:
            item["confidence"] = 90
            item["source_url"] = f"https://builtwith.com/{domain}"
        return ConnectorResult(
            source_code=self.source_code,
            technologies=technologies,
            metadata={"domain": domain, "count": len(technologies)},
            raw=payload,
        )

class WappalyzerConnector:
    source_code = "WAPPALYZER"

    def __init__(self, api_key, timeout=35):
        self.api_key = _require(api_key, "WAPPALYZER_API_KEY")
        self.timeout = timeout

    def lookup(self, domain):
        url = domain if domain.startswith(("http://", "https://")) else f"https://{domain}"
        response = requests.get(
            "https://api.wappalyzer.com/v2/lookup/",
            params={"urls": url, "recursive": "false", "denoise": "true"},
            headers={"x-api-key": self.api_key},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        rows = payload if isinstance(payload, list) else [payload]
        technologies = []
        for row in rows:
            for tech in row.get("technologies", []) or []:
                categories = [
                    category.get("name")
                    for category in tech.get("categories", [])
                    if isinstance(category, dict) and category.get("name")
                ]
                technologies.append({
                    "technology": tech.get("name") or tech.get("slug"),
                    "category": ", ".join(categories) or None,
                    "evidence_value": str(tech)[:2000],
                    "confidence": 92,
                    "source_url": "https://www.wappalyzer.com/lookup/",
                })
        technologies = _dedupe_technologies(technologies)
        return ConnectorResult(
            source_code=self.source_code,
            technologies=technologies,
            metadata={"domain": domain, "count": len(technologies)},
            raw=payload,
        )

class StoreLeadsConnector:
    source_code = "STORELEADS"

    def __init__(self, api_key, timeout=35):
        self.api_key = _require(api_key, "STORELEADS_API_KEY")
        self.timeout = timeout

    def lookup(self, domain):
        endpoint = f"https://storeleads.app/json/api/v1/all/domain/{quote(domain, safe='')}"
        response = requests.get(
            endpoint,
            params={"follow_redirects": "true"},
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        data = payload.get("domain") or payload.get("details") or payload

        technologies = []
        platform = data.get("platform") if isinstance(data, dict) else None
        if platform:
            technologies.append({
                "technology": str(platform).upper(),
                "category": "E-commerce platform",
                "evidence_value": f"platform={platform}",
                "confidence": 95,
                "source_url": endpoint,
            })

        for tech in (data.get("technologies", []) if isinstance(data, dict) else []):
            if isinstance(tech, dict):
                name = tech.get("name") or tech.get("token")
            else:
                name = str(tech)
            if name:
                technologies.append({
                    "technology": name,
                    "category": "Store technology",
                    "evidence_value": str(tech)[:2000],
                    "confidence": 90,
                    "source_url": endpoint,
                })

        for app in (data.get("apps", []) if isinstance(data, dict) else []):
            name = app.get("name") if isinstance(app, dict) else str(app)
            if name:
                technologies.append({
                    "technology": name,
                    "category": "E-commerce app",
                    "evidence_value": str(app)[:2000],
                    "confidence": 85,
                    "source_url": endpoint,
                })

        metrics = []
        metric_map = {
            "estimated_visits": "MONTHLY_VISITS",
            "estimated_page_views": "MONTHLY_PAGEVIEWS",
            "employee_count": "EMPLOYEE_COUNT",
            "estimated_sales": "ESTIMATED_MONTHLY_SALES_USD_CENTS",
            "rank": "STORELEADS_RANK",
        }
        if isinstance(data, dict):
            for key, metric_code in metric_map.items():
                value = data.get(key)
                if isinstance(value, (int, float)):
                    metrics.append({
                        "metric_code": metric_code,
                        "numeric_value": float(value),
                        "confidence": 85,
                        "reference_date": str(date.today()),
                    })

        return ConnectorResult(
            source_code=self.source_code,
            technologies=_dedupe_technologies(technologies),
            metrics=metrics,
            metadata={"domain": domain, "platform": platform},
            raw=payload,
        )

class SimilarwebConnector:
    source_code = "SIMILARWEB"

    def __init__(self, api_key, timeout=35):
        self.api_key = _require(api_key, "SIMILARWEB_API_KEY")
        self.timeout = timeout

    def lookup(self, domain):
        first_this_month = date.today().replace(day=1)
        last_month = first_this_month - timedelta(days=1)
        month = last_month.strftime("%Y-%m")
        endpoint = (
            f"https://api.similarweb.com/v1/website/{quote(domain, safe='')}"
            "/total-traffic-and-engagement/page-views"
        )
        response = requests.get(
            endpoint,
            params={
                "api_key": self.api_key,
                "start_date": month,
                "end_date": month,
                "country": "world",
                "granularity": "monthly",
                "main_domain_only": "true",
                "format": "json",
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        values = _find_numeric(payload, {"page_views", "pageviews", "value"})
        pageviews = max(values) if values else None
        metrics = []
        if pageviews is not None:
            metrics.append({
                "metric_code": "MONTHLY_PAGEVIEWS",
                "numeric_value": pageviews,
                "confidence": 88,
                "reference_date": month,
            })
        return ConnectorResult(
            source_code=self.source_code,
            metrics=metrics,
            metadata={"domain": domain, "reference_month": month},
            raw=payload,
        )


DNS_PROVIDER_PATTERNS = {
    "Amazon SES": ["amazonses.com", "feedback-smtp"],
    "SendGrid": ["sendgrid.net", "mx.sendgrid.net"],
    "Mailgun": ["mailgun.org", "mailgun.com"],
    "Postmark": ["mtasv.net", "postmarkapp.com"],
    "ZeptoMail": ["zeptomail.com", "zeptomail.net"],
    "Google Workspace": ["google.com", "googlemail.com", "aspmx.l.google.com"],
    "Microsoft 365": ["mail.protection.outlook.com", "outlook.com"],
    "Zoho Mail": ["zoho.com", "zohomail.com"],
    "Brevo": ["sendinblue.com", "brevo.com"],
    "SparkPost": ["sparkpostmail.com", "sparkpost.com"],
    "Mailjet": ["mailjet.com"],
    "SMTP2GO": ["smtp2go.com"],
}

def _provider_hits(values):
    evidence = []
    for value in values:
        low = str(value or "").lower()
        for provider, patterns in DNS_PROVIDER_PATTERNS.items():
            if any(pattern in low for pattern in patterns):
                evidence.append({
                    "provider": provider,
                    "channel": "TRANSACTIONAL",
                    "evidence_type": "DNS_HISTORY",
                    "evidence_value": str(value),
                    "score": 55,
                })
    unique = []
    seen = set()
    for item in evidence:
        key = (item["provider"], item["evidence_value"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique

class DNSlyticsConnector:
    source_code = "DNSLYTICS"

    def __init__(self, api_key, timeout=35):
        self.api_key = _require(api_key, "DNSLYTICS_API_KEY")
        self.timeout = timeout

    def lookup(self, domain):
        endpoint = f"https://api.dnslytics.net/v1/hostinghistory/{quote(domain, safe='')}"
        response = requests.get(
            endpoint,
            params={"apikey": self.api_key},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") not in (None, "succeed"):
            raise ConnectorError(str(payload.get("data") or payload))

        data = payload.get("data") or {}
        values = []
        for row in data.get("mx", []) or []:
            if isinstance(row, dict):
                values.append(row.get("mx"))
        for row in data.get("spf", []) or []:
            if isinstance(row, dict):
                values.append(row.get("record"))

        evidence = _provider_hits([item for item in values if item])
        metrics = [{
            "metric_code": "DNS_HISTORY_RECORD_COUNT",
            "numeric_value": float(len(values)),
            "confidence": 80,
            "reference_date": str(date.today()),
        }]
        return ConnectorResult(
            source_code=self.source_code,
            provider_evidence=evidence,
            metrics=metrics,
            metadata={"domain": domain, "history_records": len(values)},
            raw=payload,
        )
