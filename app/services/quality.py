from sqlalchemy import func
from ..models import Company

LAYER_1_FIELDS = [
    "cnpj", "razao_social", "nome_fantasia", "cnae_principal",
    "descricao_cnae", "endereco_uf", "endereco_municipio",
    "situacao_cadastral", "data_inicio_atividade", "porte",
    "natureza_juridica"
]

def is_present(value):
    return value not in (None, "", [])

def percentage(value, total):
    return round((value / total * 100), 2) if total else 0.0

def company_quality(company):
    layer1_complete = all(is_present(getattr(company, field)) for field in LAYER_1_FIELDS)
    layer2_complete = is_present(company.setor_macro) and is_present(company.porte_estimado)
    maturity_complete = is_present(company.maturidade_digital)
    traceable = is_present(company.data_ultima_coleta) and is_present(company.fonte_principal)
    cnae_format = bool(company.cnae_principal and len(company.cnae_principal) == 7 and company.cnae_principal.isdigit())
    uf_valid = company.endereco_uf in {
        "AC","AL","AP","AM","BA","CE","DF","ES","GO","MA","MT","MS","MG",
        "PA","PB","PR","PE","PI","RJ","RN","RS","RO","RR","SC","SP","SE","TO"
    }
    return {
        "layer1_complete": layer1_complete,
        "layer2_complete": layer2_complete,
        "maturity_complete": maturity_complete,
        "traceable": traceable,
        "cnae_format": cnae_format,
        "uf_valid": uf_valid,
    }

def calculate_quality():
    companies = Company.query.all()
    total = len(companies)

    counters = {
        "valid_cnpj": 0,
        "layer1_complete": 0,
        "layer2_complete": 0,
        "maturity_complete": 0,
        "traceable": 0,
        "cnae_format": 0,
        "uf_valid": 0,
    }

    for company in companies:
        details = company_quality(company)
        counters["valid_cnpj"] += int(company.cnpj_valido)
        for key in details:
            counters[key] += int(details[key])

    metrics = {key: percentage(value, total) for key, value in counters.items()}
    metrics["total"] = total
    metrics["unique_cnpj"] = Company.query.filter(Company.cnpj.isnot(None)).with_entities(
        func.count(func.distinct(Company.cnpj))
    ).scalar() or 0
    metrics["duplicate_cnpj"] = max(
        0,
        Company.query.filter(Company.cnpj.isnot(None)).count() - metrics["unique_cnpj"]
    )

    rejection_reasons = []
    if metrics["duplicate_cnpj"] > 0:
        rejection_reasons.append("Existem CNPJs duplicados.")
    if metrics["layer1_complete"] < 90:
        rejection_reasons.append("Camada 1 abaixo do limite de 90%.")
    if metrics["layer2_complete"] < 70:
        rejection_reasons.append("Camada 2 abaixo do limite de 70%.")
    if metrics["valid_cnpj"] < 98:
        rejection_reasons.append("Mais de 2% dos CNPJs estão inválidos.")
    if metrics["traceable"] < 90:
        rejection_reasons.append("Rastreabilidade abaixo de 90%.")

    metrics["accepted"] = not rejection_reasons
    metrics["rejection_reasons"] = rejection_reasons
    return metrics
