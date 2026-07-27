from datetime import datetime, date
from pathlib import Path
import json
import pandas as pd
from flask import current_app
from ..extensions import db
from ..models import Company, IngestionJob, CNAESectorMap
from .cnpj import validate_cnpj
from .normalize import canonicalize_columns, normalize_row, VALID_UFS
from .classification import classify_company

def read_dataframe(path: Path):
    suffix = path.suffix.lower()
    if suffix == ".csv":
        try:
            return pd.read_csv(path, dtype=str, sep=None, engine="python")
        except UnicodeDecodeError:
            return pd.read_csv(path, dtype=str, sep=None, engine="python", encoding="latin-1")
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path, dtype=str)
    raise ValueError("Formato não suportado. Use CSV ou XLSX.")

def find_cnae_map(cnae):
    if not cnae:
        return None
    exact = CNAESectorMap.query.filter_by(cnae_prefix=cnae).first()
    if exact:
        return exact
    for size in range(6, 1, -1):
        found = CNAESectorMap.query.filter_by(cnae_prefix=cnae[:size]).first()
        if found:
            return found
    return None

def validation_errors(data, is_valid_cnpj):
    errors = []
    if not is_valid_cnpj:
        errors.append("CNPJ inválido ou ausente")
    if not data["razao_social"]:
        errors.append("Razão social ausente")
    if data["cnae_principal"] and len(data["cnae_principal"]) != 7:
        errors.append("CNAE fora do padrão de 7 dígitos")
    if data["endereco_uf"] and data["endereco_uf"] not in VALID_UFS:
        errors.append("UF inválida")
    if data["data_inicio_atividade"] and data["data_ultima_coleta"]:
        if data["data_inicio_atividade"] > data["data_ultima_coleta"]:
            errors.append("Data de início posterior à data da coleta")
    return errors

def import_file(path: Path, source_name: str):
    job = IngestionJob(filename=path.name, source_name=source_name)
    db.session.add(job)
    db.session.commit()

    log_lines = []
    try:
        df = canonicalize_columns(read_dataframe(path))
        job.total_rows = len(df)

        for row_number, (_, row) in enumerate(df.iterrows(), start=2):
            raw = row.to_dict()
            data = normalize_row(raw)

            cnpj_is_valid = validate_cnpj(data["cnpj_digits"])
            cnpj = data["cnpj_digits"] if cnpj_is_valid else None

            company = Company.query.filter_by(cnpj=cnpj).first() if cnpj else None
            is_new = company is None
            if is_new:
                company = Company()
                db.session.add(company)

            company.cnpj = cnpj
            company.cnpj_original = data["cnpj_original"]
            company.cnpj_valido = cnpj_is_valid

            assign_fields = [
                "razao_social", "nome_fantasia", "cnae_principal", "descricao_cnae",
                "endereco_uf", "endereco_municipio", "situacao_cadastral",
                "data_inicio_atividade", "porte", "natureza_juridica",
                "setor_macro", "setor_micro", "porte_estimado", "maturidade_digital",
                "dominio_principal", "tecnologias_detectadas",
                "volume_reclamacoes_ra", "nota_ra", "vagas_tecnologia",
                "vagas_marketing", "contratos_gov", "valor_contratos_gov",
                "presenca_redes_sociais", "data_ultima_coleta", "fonte_principal",
                "fontes_secundarias", "versao_base", "log_coleta"
            ]
            for field in assign_fields:
                value = data[field]
                if value not in (None, "", []):
                    setattr(company, field, value)

            if not company.nome_fantasia:
                company.nome_fantasia = company.razao_social

            if not company.data_ultima_coleta:
                company.data_ultima_coleta = date.today()
            if not company.fonte_principal:
                company.fonte_principal = source_name.upper()
            if not company.versao_base:
                company.versao_base = current_app.config["PIPELINE_VERSION"]
            if not company.log_coleta:
                company.log_coleta = f"job:{job.id};linha:{row_number}"

            company.validation_errors = validation_errors(data, cnpj_is_valid)
            classify_company(company, find_cnae_map(company.cnae_principal))

            if is_new:
                job.inserted_rows += 1
            else:
                job.updated_rows += 1

            log_lines.append(
                f"linha={row_number};cnpj={data['cnpj_digits']};"
                f"status={'INSERIDO' if is_new else 'ATUALIZADO'};"
                f"erros={company.validation_errors}"
            )

        job.status = "SUCCESS"
        job.finished_at = datetime.utcnow()
        db.session.commit()

    except Exception as exc:
        db.session.rollback()
        job = db.session.get(IngestionJob, job.id)
        job.status = "FAILED"
        job.finished_at = datetime.utcnow()
        job.errors = [str(exc)]
        db.session.commit()
        raise

    log_path = Path(current_app.config["UPLOAD_FOLDER"]) / f"ingestion-{job.id}.log"
    log_path.write_text("\n".join(log_lines), encoding="utf-8")
    job.log_path = str(log_path)
    db.session.commit()
    return job
