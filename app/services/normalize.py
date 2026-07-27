import ast
import re
import unicodedata
from datetime import date, datetime
from urllib.parse import urlparse
import pandas as pd
from .cnpj import only_digits

VALID_UFS = {
    "AC","AL","AP","AM","BA","CE","DF","ES","GO","MA","MT","MS","MG",
    "PA","PB","PR","PE","PI","RJ","RN","RS","RO","RR","SC","SP","SE","TO"
}

COLUMN_ALIASES = {
    "cnpj": ["cnpj", "documento", "nr_cnpj", "numero_cnpj"],
    "razao_social": ["razao_social", "razão_social", "razao", "nome_empresarial"],
    "nome_fantasia": ["nome_fantasia", "fantasia"],
    "cnae_principal": ["cnae_principal", "cnae", "codigo_cnae"],
    "descricao_cnae": ["descricao_cnae", "descrição_cnae"],
    "endereco_uf": ["endereco_uf", "uf", "estado"],
    "endereco_municipio": ["endereco_municipio", "municipio", "município", "cidade"],
    "situacao_cadastral": ["situacao_cadastral", "situação_cadastral", "situacao"],
    "data_inicio_atividade": ["data_inicio_atividade", "data_abertura", "inicio_atividade"],
    "porte": ["porte", "porte_receita"],
    "natureza_juridica": ["natureza_juridica", "natureza"],
    "setor_macro": ["setor_macro", "setor"],
    "setor_micro": ["setor_micro", "segmento"],
    "porte_estimado": ["porte_estimado"],
    "maturidade_digital": ["maturidade_digital"],
    "dominio_principal": ["dominio_principal", "dominio", "site", "website"],
    "tecnologias_detectadas": ["tecnologias_detectadas", "tecnologias", "stack"],
    "volume_reclamacoes_ra": ["volume_reclamacoes_ra", "reclamacoes_ra"],
    "nota_ra": ["nota_ra"],
    "vagas_tecnologia": ["vagas_tecnologia", "vagas_tech"],
    "vagas_marketing": ["vagas_marketing"],
    "contratos_gov": ["contratos_gov", "contratos_publicos"],
    "valor_contratos_gov": ["valor_contratos_gov"],
    "presenca_redes_sociais": ["presenca_redes_sociais", "redes_sociais"],
    "data_ultima_coleta": ["data_ultima_coleta", "data_coleta"],
    "fonte_principal": ["fonte_principal", "fonte"],
    "fontes_secundarias": ["fontes_secundarias"],
    "versao_base": ["versao_base"],
    "log_coleta": ["log_coleta"],
}

def strip_accents(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    return "".join(char for char in normalized if not unicodedata.combining(char))

def normalize_text(value, uppercase=False, remove_accents=False):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    if not text:
        return None
    if remove_accents:
        text = strip_accents(text)
    if uppercase:
        text = text.upper()
    return text

def normalize_domain(value):
    text = normalize_text(value)
    if not text:
        return None
    if "://" not in text:
        text = "https://" + text
    parsed = urlparse(text)
    domain = (parsed.netloc or parsed.path).lower().strip()
    domain = re.sub(r"^www\.", "", domain)
    return domain.rstrip("/") or None

def parse_date(value):
    if value is None or value == "":
        return None
    if isinstance(value, date):
        return value
    parsed = pd.to_datetime(value, errors="coerce", dayfirst=True)
    if pd.isna(parsed):
        return None
    return parsed.date()

def parse_int(value):
    if value is None or value == "" or (not isinstance(value, (list, dict)) and pd.isna(value)):
        return None
    try:
        return int(float(str(value).replace(",", ".")))
    except (TypeError, ValueError):
        return None

def parse_float(value):
    if value is None or value == "" or (not isinstance(value, (list, dict)) and pd.isna(value)):
        return None
    text = str(value).strip().replace("R$", "").replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", ".")
    try:
        return float(text)
    except (TypeError, ValueError):
        return None

def parse_list(value):
    if value is None or value == "" or (not isinstance(value, (list, dict)) and pd.isna(value)):
        return []
    if isinstance(value, list):
        return [normalize_text(item) for item in value if normalize_text(item)]
    text = str(value).strip()
    try:
        parsed = ast.literal_eval(text)
        if isinstance(parsed, list):
            return [normalize_text(item) for item in parsed if normalize_text(item)]
    except (SyntaxError, ValueError):
        pass
    return [
        normalize_text(item)
        for item in re.split(r"[;,|]", text)
        if normalize_text(item)
    ]

def canonicalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    normalized_lookup = {
        strip_accents(str(column)).lower().strip().replace(" ", "_"): column
        for column in df.columns
    }
    rename_map = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            key = strip_accents(alias).lower().strip().replace(" ", "_")
            if key in normalized_lookup:
                rename_map[normalized_lookup[key]] = canonical
                break
    return df.rename(columns=rename_map)

def normalize_row(row: dict) -> dict:
    cnpj_original = normalize_text(row.get("cnpj"))
    cnpj_digits = only_digits(cnpj_original)

    uf = normalize_text(row.get("endereco_uf"), uppercase=True)
    if uf and len(uf) > 2:
        uf = uf[:2]

    cnae = only_digits(row.get("cnae_principal"))
    cnae = cnae[:7] if cnae else None

    return {
        "cnpj_original": cnpj_original,
        "cnpj_digits": cnpj_digits or None,
        "razao_social": normalize_text(row.get("razao_social"), uppercase=True),
        "nome_fantasia": normalize_text(row.get("nome_fantasia"), uppercase=True),
        "cnae_principal": cnae,
        "descricao_cnae": normalize_text(row.get("descricao_cnae"), uppercase=True),
        "endereco_uf": uf,
        "endereco_municipio": normalize_text(
            row.get("endereco_municipio"), uppercase=True, remove_accents=True
        ),
        "situacao_cadastral": normalize_text(
            row.get("situacao_cadastral"), uppercase=True
        ),
        "data_inicio_atividade": parse_date(row.get("data_inicio_atividade")),
        "porte": normalize_text(row.get("porte"), uppercase=True),
        "natureza_juridica": normalize_text(row.get("natureza_juridica")),
        "setor_macro": normalize_text(row.get("setor_macro"), uppercase=True),
        "setor_micro": normalize_text(row.get("setor_micro"), uppercase=True),
        "porte_estimado": normalize_text(row.get("porte_estimado"), uppercase=True),
        "maturidade_digital": normalize_text(
            row.get("maturidade_digital"), uppercase=True
        ),
        "dominio_principal": normalize_domain(row.get("dominio_principal")),
        "tecnologias_detectadas": parse_list(row.get("tecnologias_detectadas")),
        "volume_reclamacoes_ra": parse_int(row.get("volume_reclamacoes_ra")),
        "nota_ra": parse_float(row.get("nota_ra")),
        "vagas_tecnologia": parse_int(row.get("vagas_tecnologia")),
        "vagas_marketing": parse_int(row.get("vagas_marketing")),
        "contratos_gov": parse_int(row.get("contratos_gov")),
        "valor_contratos_gov": parse_float(row.get("valor_contratos_gov")),
        "presenca_redes_sociais": parse_list(row.get("presenca_redes_sociais")),
        "data_ultima_coleta": parse_date(row.get("data_ultima_coleta")),
        "fonte_principal": normalize_text(row.get("fonte_principal"), uppercase=True),
        "fontes_secundarias": parse_list(row.get("fontes_secundarias")),
        "versao_base": normalize_text(row.get("versao_base")),
        "log_coleta": normalize_text(row.get("log_coleta")),
    }
