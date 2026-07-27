from datetime import date
from .normalize import strip_accents

MODERN_TECH = {
    "AWS", "AZURE", "GCP", "REACT", "ANGULAR", "VUE", "KUBERNETES",
    "DOCKER", "SHOPIFY", "MAGENTO", "WOOCOMMERCE", "API", "CLOUD"
}

def contains_any(text, terms):
    normalized = strip_accents((text or "").upper())
    return any(term in normalized for term in terms)

def infer_sector(company, cnae_map=None):
    if company.setor_macro:
        return company.setor_macro, company.setor_micro

    if cnae_map:
        return cnae_map.setor_macro, cnae_map.setor_micro

    text = " ".join(
        filter(None, [
            company.razao_social,
            company.nome_fantasia,
            company.descricao_cnae,
            company.dominio_principal,
            " ".join(company.tecnologias_detectadas or []),
        ])
    )

    rules = [
        ("FINTECH", ["FINTECH", "PAGAMENTO", "CREDITO", "BANCO DIGITAL", "BLOCKCHAIN"]),
        ("FINANCEIRO", ["BANCO", "COOPERATIVA DE CREDITO", "FINANCEIRA", "SEGURO"]),
        ("E-COMMERCE", ["E-COMMERCE", "ECOMMERCE", "MARKETPLACE", "LOJA ONLINE", "SHOPIFY", "MAGENTO", "WOOCOMMERCE"]),
        ("SAAS", ["SAAS", "SOFTWARE", "PLATAFORMA", "SISTEMA", "ERP", "CRM"]),
        ("LOGISTICA", ["LOGISTICA", "TRANSPORT", "ENTREGA", "FRETE", "SUPPLY CHAIN"]),
        ("SAUDE_DIGITAL", ["TELEMEDICINA", "HEALTHTECH", "PRONTUARIO", "CLINICA DIGITAL"]),
        ("EDTECH", ["EDTECH", "ENSINO A DISTANCIA", "EAD", "PLATAFORMA DE ENSINO"]),
        ("VAREJO", ["VAREJO", "COMERCIO", "LOJA"]),
    ]
    for sector, terms in rules:
        if contains_any(text, terms):
            return sector, None

    return "OUTROS", None

def infer_indicators(company):
    text = " ".join(
        filter(None, [
            company.setor_macro,
            company.descricao_cnae,
            company.dominio_principal,
            " ".join(company.tecnologias_detectadas or []),
        ])
    )
    company.indicador_ecommerce = company.setor_macro == "E-COMMERCE" or contains_any(
        text, ["SHOPIFY", "MAGENTO", "WOOCOMMERCE", "MARKETPLACE", "E-COMMERCE"]
    )
    company.indicador_fintech = company.setor_macro in {"FINTECH", "FINANCEIRO"} or contains_any(
        text, ["FINTECH", "BANCO", "PAGAMENTO", "CREDITO"]
    )
    company.indicador_saas = company.setor_macro == "SAAS" or contains_any(
        text, ["SAAS", "SOFTWARE", "API", "PLATAFORMA"]
    )

def infer_size(company):
    if company.porte_estimado:
        return company.porte_estimado

    porte = (company.porte or "").upper()
    if any(term in porte for term in ["MEI", "MICRO", "ME", "EPP"]):
        return "PEQUENA"
    if "GRANDE" in porte:
        return "GRANDE"
    if "MEDIO" in porte or "MÉDIO" in porte:
        return "MEDIA"

    if company.data_inicio_atividade:
        age_years = (date.today() - company.data_inicio_atividade).days / 365.25
        if age_years < 2:
            return "STARTUP"

    return "PEQUENA" if company.cnpj_valido else None

def maturity_score(company):
    score = 0.0

    if company.indicador_ecommerce:
        score += 25

    technologies = {str(item).upper() for item in (company.tecnologias_detectadas or [])}
    modern_hits = len(technologies.intersection(MODERN_TECH))
    score += min(20, modern_hits * 5)

    tech_jobs = company.vagas_tecnologia or 0
    if tech_jobs >= 20:
        score += 15
    elif tech_jobs >= 5:
        score += 10
    elif tech_jobs > 0:
        score += 5

    social_count = len(company.presenca_redes_sociais or [])
    score += min(15, social_count * 5)

    complaints = company.volume_reclamacoes_ra or 0
    if complaints >= 1000:
        score += 10
    elif complaints >= 100:
        score += 7
    elif complaints > 0:
        score += 3

    contracts = company.contratos_gov or 0
    if contracts >= 10:
        score += 15
    elif contracts >= 3:
        score += 10
    elif contracts > 0:
        score += 5

    return min(100.0, score)

def maturity_level(score):
    if score <= 25:
        return "BAIXA"
    if score <= 50:
        return "MEDIA"
    if score <= 75:
        return "ALTA"
    return "MUITO_ALTA"

def classify_company(company, cnae_map=None):
    company.setor_macro, company.setor_micro = infer_sector(company, cnae_map)
    infer_indicators(company)
    company.porte_estimado = infer_size(company)
    company.maturidade_score = maturity_score(company)
    company.maturidade_digital = maturity_level(company.maturidade_score)
    return company
