import re
from collections import defaultdict
from rapidfuzz.fuzz import ratio
from ..models import Company, DedupLog
from ..extensions import db
from .normalize import strip_accents

def name_key(value):
    text = strip_accents((value or "").upper())
    return re.sub(r"[^A-Z0-9]", "", text)

def merge_company(kept, duplicate):
    fields = [
        "nome_fantasia", "descricao_cnae", "endereco_uf", "endereco_municipio",
        "situacao_cadastral", "data_inicio_atividade", "porte", "natureza_juridica",
        "setor_macro", "setor_micro", "porte_estimado", "maturidade_digital",
        "maturidade_score", "dominio_principal", "volume_reclamacoes_ra", "nota_ra",
        "vagas_tecnologia", "vagas_marketing", "contratos_gov",
        "valor_contratos_gov", "data_ultima_coleta", "fonte_principal",
        "versao_base", "log_coleta"
    ]
    for field in fields:
        if getattr(kept, field) in (None, "", []):
            setattr(kept, field, getattr(duplicate, field))

    kept.tecnologias_detectadas = sorted(set(
        (kept.tecnologias_detectadas or []) + (duplicate.tecnologias_detectadas or [])
    ))
    kept.presenca_redes_sociais = sorted(set(
        (kept.presenca_redes_sociais or []) + (duplicate.presenca_redes_sociais or [])
    ))
    kept.fontes_secundarias = sorted(set(
        (kept.fontes_secundarias or []) + (duplicate.fontes_secundarias or [])
        + ([duplicate.fonte_principal] if duplicate.fonte_principal else [])
    ))

def weak_deduplicate(threshold=85.0, commit=True):
    companies = Company.query.order_by(Company.created_at.asc()).all()
    buckets = defaultdict(list)

    for company in companies:
        key = name_key(company.razao_social)
        bucket = (
            (company.endereco_uf or ""),
            (company.dominio_principal or "")[:20],
            key[:4],
        )
        buckets[bucket].append(company)

    merged = 0
    candidates = 0

    for group in buckets.values():
        for index, kept in enumerate(group):
            if kept is None:
                continue
            for other_index in range(index + 1, len(group)):
                duplicate = group[other_index]
                if duplicate is None:
                    continue

                candidates += 1
                score_name = ratio(name_key(kept.razao_social), name_key(duplicate.razao_social))
                same_domain = (
                    kept.dominio_principal
                    and duplicate.dominio_principal
                    and kept.dominio_principal == duplicate.dominio_principal
                )
                same_city = (
                    kept.endereco_municipio
                    and duplicate.endereco_municipio
                    and kept.endereco_municipio == duplicate.endereco_municipio
                )

                combined = score_name + (10 if same_domain else 0) + (5 if same_city else 0)
                if combined >= threshold:
                    merge_company(kept, duplicate)
                    db.session.add(DedupLog(
                        kept_company_id=kept.id,
                        merged_company_id=duplicate.id,
                        rule="CHAVE_FRACA",
                        similarity=min(100.0, combined),
                        details={
                            "razao_social_mantida": kept.razao_social,
                            "razao_social_mesclada": duplicate.razao_social,
                            "same_domain": bool(same_domain),
                            "same_city": bool(same_city),
                        },
                    ))
                    db.session.delete(duplicate)
                    group[other_index] = None
                    merged += 1

    if commit:
        db.session.commit()

    return {"candidates": candidates, "merged": merged}
