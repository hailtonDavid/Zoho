import re
import unicodedata
from collections import defaultdict
from datetime import datetime
from urllib.parse import urlparse
from ..extensions import db
from ..models import (
    CompanyProfile, ProviderEvidence, DNSRecord,
    TransactionalFeature, PublicDocumentEvidence, DomainMetric,
)

HIGH_TRANSACTIONAL_SECTORS = {"E-COMMERCE", "FINTECH", "FINANCEIRO", "SAAS", "LOGISTICA"}

def strip_accents(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(char for char in text if not unicodedata.combining(char))

def normalize_name(value):
    text = strip_accents(value).upper()
    text = re.sub(r"\b(LTDA|S A|SA|EIRELI|ME|EPP|SPE)\b", " ", text)
    return re.sub(r"[^A-Z0-9]+", " ", text).strip()

def infer_sector(company):
    if company.main_cnae:
        prefix = company.main_cnae[:2]
        mapping = {
            "47": "VAREJO", "46": "VAREJO", "62": "SAAS", "63": "SAAS",
            "64": "FINANCEIRO", "65": "FINANCEIRO", "66": "FINTECH",
            "49": "LOGISTICA", "50": "LOGISTICA", "51": "LOGISTICA",
            "52": "LOGISTICA", "53": "LOGISTICA", "85": "EDTECH",
            "86": "SAUDE_DIGITAL", "87": "SAUDE_DIGITAL",
        }
        if prefix in mapping:
            return mapping[prefix]

    text = normalize_name(" ".join(filter(None, [
        company.corporate_name, company.trade_name, company.website_title,
        company.website_description, company.domain,
        " ".join(company.technologies or []),
    ])))
    rules = [
        ("FINTECH", ["FINTECH", "PAGAMENTO", "CREDITO", "BANCO DIGITAL"]),
        ("FINANCEIRO", ["BANCO", "COOPERATIVA DE CREDITO", "FINANCEIRA", "SEGURO"]),
        ("E-COMMERCE", ["E COMMERCE", "ECOMMERCE", "MARKETPLACE", "SHOPIFY", "MAGENTO", "WOOCOMMERCE"]),
        ("SAAS", ["SAAS", "SOFTWARE", "PLATAFORMA", "ERP", "CRM", "API"]),
        ("LOGISTICA", ["LOGISTICA", "TRANSPORTE", "ENTREGA", "FRETE", "SUPPLY CHAIN"]),
        ("SAUDE_DIGITAL", ["TELEMEDICINA", "HEALTHTECH", "PRONTUARIO"]),
        ("EDTECH", ["EDTECH", "EAD", "PLATAFORMA DE ENSINO"]),
        ("VAREJO", ["VAREJO", "COMERCIO", "LOJA"]),
    ]
    for sector, terms in rules:
        if any(term in text for term in terms):
            return sector
    return company.macro_sector or "OUTROS"

def _best_provider(company, channel):
    scores = defaultdict(float)
    for evidence in company.provider_evidence:
        if evidence.channel == channel:
            scores[evidence.provider] += float(evidence.score or 0)
    if not scores:
        return None, 0
    provider, score = max(scores.items(), key=lambda item: item[1])
    return provider, min(100, round(score, 1))

def _latest_metric(company, metric_code):
    metrics = [
        item for item in company.domain_metrics
        if item.metric_code == metric_code and item.numeric_value is not None
    ]
    if not metrics:
        return None
    metrics.sort(key=lambda item: item.collected_at or datetime.min, reverse=True)
    return float(metrics[0].numeric_value)


def _size_score(profile):
    size = (profile.legal_size or "").upper()
    if "MICRO" in size or size in {"01", "ME"}:
        return 4
    if "PEQUENO" in size or "EPP" in size or size == "03":
        return 8
    if "DEMAIS" in size or "GRANDE" in size or size == "05":
        return 16
    return 6

def _estimate_volume(company, feature_count):
    profile = company.ensure_profile()
    size = (profile.legal_size or "").upper()

    if "MICRO" in size or size in {"01", "ME"}:
        low, high, confidence = 2_000, 30_000, "MÉDIA"
    elif "PEQUENO" in size or "EPP" in size or size == "03":
        low, high, confidence = 10_000, 120_000, "MÉDIA"
    elif "DEMAIS" in size or "GRANDE" in size or size == "05":
        low, high, confidence = 80_000, 1_500_000, "MÉDIA"
    else:
        low, high, confidence = 1_000, 20_000, "BAIXA"

    sector = company.macro_sector or "OUTROS"
    sector_factor = {
        "E-COMMERCE": 2.2, "FINTECH": 2.0, "FINANCEIRO": 1.8,
        "SAAS": 1.6, "LOGISTICA": 1.5, "VAREJO": 1.4,
        "EDTECH": 1.2, "SAUDE_DIGITAL": 1.2, "OUTROS": 1.0,
    }.get(sector, 1.0)
    feature_factor = 1 + min(feature_count, 8) * 0.12

    low = low * sector_factor * feature_factor
    high = high * sector_factor * feature_factor

    visits = _latest_metric(company, "MONTHLY_VISITS")
    pageviews = _latest_metric(company, "MONTHLY_PAGEVIEWS")
    employees = _latest_metric(company, "EMPLOYEE_COUNT")
    tranco_rank = _latest_metric(company, "TRANCO_RANK")

    evidence_notes = []
    if visits:
        # Conversão conservadora: parte das visitas gera eventos transacionais.
        traffic_low = visits * (0.08 if sector == "E-COMMERCE" else 0.03)
        traffic_high = visits * (0.80 if sector == "E-COMMERCE" else 0.35)
        low = max(low, traffic_low)
        high = max(high, traffic_high)
        confidence = "ALTA"
        evidence_notes.append(f"{int(visits):,} visitas mensais estimadas")

    if pageviews:
        page_low = pageviews * 0.01
        page_high = pageviews * 0.18
        low = max(low, page_low)
        high = max(high, page_high)
        confidence = "ALTA" if confidence == "ALTA" else "MÉDIA"
        evidence_notes.append(f"{int(pageviews):,} pageviews mensais estimadas")

    if employees:
        employee_low = employees * 300
        employee_high = employees * 8_000
        low = max(low, employee_low)
        high = max(high, employee_high)
        confidence = "ALTA" if visits or pageviews else "MÉDIA"
        evidence_notes.append(f"{int(employees)} funcionários estimados")

    if tranco_rank:
        # Ranking é apenas um proxy de relevância, nunca medição direta de tráfego.
        rank_factor = (
            3.0 if tranco_rank <= 10_000 else
            2.0 if tranco_rank <= 100_000 else
            1.4 if tranco_rank <= 500_000 else 1.1
        )
        low *= rank_factor
        high *= rank_factor
        evidence_notes.append(f"posição {int(tranco_rank):,} no Tranco")

    low = max(100, int(round(low, -2)))
    high = max(low, int(round(high, -2)))
    method = (
        f"Faixa estimada por porte cadastral ({profile.legal_size or 'não informado'}), "
        f"setor ({sector}) e {feature_count} funcionalidade(s) transacional(is)."
    )
    if evidence_notes:
        method += " Proxies externos: " + "; ".join(evidence_notes) + "."
    method += " A faixa representa potencial, não volume observado."
    return low, high, confidence, method


def recompute_company_intelligence(company):
    profile = company.ensure_profile()
    company.macro_sector = infer_sector(company)

    root_txt = [item.value.lower() for item in company.dns_records if item.record_type == "TXT" and item.hostname == company.domain]
    dmarc_txt = [item.value.lower() for item in company.dns_records if item.purpose == "DMARC"]
    dkim_records = [item for item in company.dns_records if item.purpose == "DKIM"]

    profile.has_spf = any("v=spf1" in value for value in root_txt)
    profile.has_dmarc = any("v=dmarc1" in value for value in dmarc_txt)
    profile.has_dkim = bool(dkim_records)

    policy = None
    for value in dmarc_txt:
        match = re.search(r"(?:^|;)\s*p\s*=\s*([a-z]+)", value)
        if match:
            policy = match.group(1).upper()
            break
    profile.dmarc_policy = policy

    receiving, receiving_conf = _best_provider(company, "RECEIVING")
    transactional, transactional_conf = _best_provider(company, "TRANSACTIONAL")
    profile.receiving_provider = receiving
    profile.primary_email_provider = transactional
    profile.provider_confidence = transactional_conf or receiving_conf

    score = 0
    score += 5 if profile.has_spf else 0
    score += 7 if profile.has_dkim else 0
    score += 5 if profile.has_dmarc else 0
    score += 4 if policy in {"QUARANTINE", "REJECT"} else 0
    score += 4 if any(item.purpose in {"RETURN_PATH", "BOUNCE"} for item in company.dns_records) else 0

    feature_count = len({item.feature_code for item in company.transactional_features})
    score += min(30, feature_count * 4)

    doc_types = {item.document_type for item in company.public_documents}
    sophistication = 0
    sophistication += 5 if "API" in doc_types else 0
    sophistication += 5 if "WEBHOOK" in doc_types else 0
    sophistication += 3 if "STATUS" in doc_types else 0
    sophistication += 4 if company.technologies else 0
    sophistication += 4 if len({item.provider for item in company.provider_evidence}) > 1 else 0
    sophistication += 4 if company.website_url else 0
    score += min(25, sophistication)

    score += min(20, _size_score(profile) + (4 if company.macro_sector in HIGH_TRANSACTIONAL_SECTORS else 0))
    score = min(100, score)
    profile.transactional_maturity_score = score
    profile.transactional_maturity_level = (
        "INICIAL" if score <= 25 else
        "BÁSICA" if score <= 50 else
        "AVANÇADA" if score <= 75 else
        "MUITO AVANÇADA"
    )

    low, high, confidence, method = _estimate_volume(company, feature_count)
    profile.estimated_volume_min = low
    profile.estimated_volume_max = high
    profile.volume_confidence = confidence
    profile.volume_method = method

    digital_score = 0
    digital_score += 20 if company.website_url else 0
    digital_score += min(20, len(company.technologies or []) * 4)
    digital_score += min(15, len(company.social_networks or []) * 5)
    digital_score += min(25, feature_count * 3)
    digital_score += 10 if company.active_emails else 0
    digital_score += 10 if profile.has_dmarc else 0
    company.digital_maturity_score = min(100, digital_score)
    company.digital_maturity = (
        "BAIXA" if digital_score <= 25 else
        "MÉDIA" if digital_score <= 50 else
        "ALTA" if digital_score <= 75 else
        "MUITO ALTA"
    )
    profile.updated_at = datetime.utcnow()
    db.session.flush()
    return company
