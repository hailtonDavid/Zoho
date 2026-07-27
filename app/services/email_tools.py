import re
from functools import lru_cache
from urllib.parse import urlparse
import dns.resolver

EMAIL_RE = re.compile(
    r"(?<![A-Z0-9._%+\-])([A-Z0-9._%+\-]{1,64}@[A-Z0-9.\-]+\.[A-Z]{2,63})(?![A-Z0-9._%+\-])",
    re.I,
)

GENERIC = {
    "contato", "contact", "comercial", "vendas", "sales", "atendimento",
    "suporte", "support", "financeiro", "faturamento", "marketing",
    "imprensa", "parcerias", "sac", "hello", "info", "admin", "compras",
    "rh", "carreiras", "privacidade", "privacy", "dpo", "office",
}

CONSUMER = {
    "gmail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com",
    "yahoo.com.br", "icloud.com", "uol.com.br", "bol.com.br", "terra.com.br",
    "proton.me", "protonmail.com",
}


def normalize_email(value):
    return str(value or "").strip().strip(".,;:<>[](){}'\"").lower()


def normalize_domain(value):
    value = str(value or "").strip().lower()
    if not value:
        return ""
    if "://" in value:
        value = urlparse(value).netloc
    return value.removeprefix("www.").split(":", 1)[0].rstrip(".")


def syntax_valid(value):
    email = normalize_email(value)
    return bool(EMAIL_RE.fullmatch(email)) and len(email) <= 320


@lru_cache(maxsize=10000)
def mx_valid(domain):
    try:
        return bool(list(dns.resolver.resolve(domain, "MX", lifetime=5)))
    except Exception:
        return False


def inspect_email(value, source_type=None, official_domain=None):
    email = normalize_email(value)
    local, domain = email.rsplit("@", 1) if "@" in email else ("", "")
    generic = local.split("+", 1)[0] in GENERIC
    consumer = domain in CONSUMER
    syntax = syntax_valid(email)
    mx = mx_valid(domain) if syntax else False
    official_domain = normalize_domain(official_domain)
    same_domain = bool(
        official_domain
        and (domain == official_domain or domain.endswith("." + official_domain))
    )

    kind = "CORPORATIVO_GENERICO" if generic else (
        "PROVEDOR_PESSOAL" if consumer else "CORPORATIVO_NOMINAL"
    )

    # Evidências não intrusivas. O teto de 85 deixa explícito que a existência
    # da caixa não foi comprovada por envio ou conexão SMTP.
    score = 0
    score += 15 if syntax else 0
    score += 25 if mx else 0
    score += 10 if not consumer else 0
    score += 10 if generic else 0
    score += 15 if source_type in {"SITE_CORPORATIVO", "RECEITA_FEDERAL_CNPJ"} else 0
    score += 10 if same_domain else 0

    return {
        "email": email,
        "domain": domain,
        "contact_type": kind,
        "generic_role": generic,
        "consumer_provider": consumer,
        "syntax_valid": syntax,
        "mx_valid": mx,
        "same_official_domain": same_domain,
        "confidence": min(score, 85),
    }
