import csv
import io
import re
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
from flask import current_app
from ..extensions import db
from ..models import (
    Company, CompanyProfile, EmailContact, RFBCompanyIndex, RFBSync
)
from ..services.cnpj import normalize_cnpj, validate_cnpj
from ..services.email_tools import inspect_email, normalize_domain
from ..services.intelligence import normalize_name, recompute_company_intelligence


REFERENCE_PATTERN = re.compile(r"^20\d{2}-(0[1-9]|1[0-2])$")
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class RFBReferenceError(ValueError):
    pass


class RFBUnavailableError(RuntimeError):
    pass


def normalize_reference(value):
    value = str(value or "").strip()
    if not value:
        return None
    if REFERENCE_PATTERN.fullmatch(value):
        return value
    digits = re.sub(r"\D", "", value)
    if len(digits) == 14:
        raise RFBReferenceError(
            "O campo competência recebeu um CNPJ. Para sincronizar a base, "
            "deixe-o vazio ou informe uma competência no formato AAAA-MM."
        )
    raise RFBReferenceError(
        "Competência inválida. Deixe o campo vazio para usar a mais recente "
        "ou informe no formato AAAA-MM, por exemplo 2026-01."
    )


def month_candidates(months=30):
    now = datetime.utcnow()
    year, month = now.year, now.month
    values = []
    for _ in range(months):
        values.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    return values

STATUS_LABELS = {
    "01": "NULA", "02": "ATIVA", "03": "SUSPENSA",
    "04": "INAPTA", "08": "BAIXADA",
}
SIZE_LABELS = {
    "00": "NÃO INFORMADO",
    "01": "MICRO EMPRESA",
    "03": "EMPRESA DE PEQUENO PORTE",
    "05": "DEMAIS",
}

def parse_date(value):
    value = str(value or "").strip()
    if len(value) != 8 or not value.isdigit():
        return None
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        return None

def parse_float(value):
    value = str(value or "").strip().replace(".", "").replace(",", ".")
    try:
        return float(value)
    except (ValueError, TypeError):
        return None

def archive_order(item, prefix):
    name = item["name"].lower()
    match = re.search(rf"{prefix.lower()}(\d+)\.zip", name)
    number = int(match.group(1)) if match else 99
    return (number == 0, number)

class RFBCollector:
    def __init__(self, base_url, download_dir, timeout=300):
        self.base_url = base_url.rstrip("/") + "/"
        self.download_dir = Path(download_dir)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": current_app.config["CRAWLER_USER_AGENT"],
            "Accept": "text/html,application/xhtml+xml,application/zip,*/*;q=0.8",
        })
        retry = Retry(
            total=5, connect=5, read=5, status=5,
            backoff_factor=1.5,
            status_forcelist=sorted(RETRYABLE_STATUS),
            allowed_methods=frozenset({"GET", "HEAD"}),
            respect_retry_after_header=True,
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=4)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def _request(self, url, **kwargs):
        response = self.session.get(url, **kwargs)
        if response.status_code in RETRYABLE_STATUS:
            response.close()
            raise RFBUnavailableError(
                "O servidor de arquivos da Receita Federal está temporariamente "
                f"indisponível (HTTP {response.status_code}). Tente novamente mais tarde; "
                "os dados existentes foram preservados."
            )
        response.raise_for_status()
        return response

    def _probe_reference(self, reference):
        reference = normalize_reference(reference)
        self._last_probe_status = None
        if not reference:
            return False
        url = urljoin(self.base_url, f"{reference}/Cnaes.zip")
        try:
            with self.session.get(
                url, stream=True, timeout=35, headers={"Range": "bytes=0-3"}
            ) as response:
                self._last_probe_status = response.status_code
                return response.status_code in (200, 206)
        except requests.RequestException:
            return False

    def latest_reference(self):
        refs = []
        for url in (self.base_url, self.base_url + "?C=N;O=D"):
            try:
                response = self.session.get(url, timeout=60)
                if response.status_code == 200:
                    for anchor in BeautifulSoup(response.text, "html.parser").select("a[href]"):
                        match = re.fullmatch(
                            r"(\d{4}-\d{2})/?",
                            anchor.get("href", "").strip(),
                        )
                        if match:
                            refs.append(match.group(1))
                response.close()
            except requests.RequestException:
                continue
        for reference in sorted(set(refs), reverse=True):
            if self._probe_reference(reference):
                return reference

        last_sync = (
            RFBSync.query.filter_by(status="SUCCESS")
            .order_by(RFBSync.finished_at.desc()).first()
        )
        preferred = []
        if last_sync and normalize_reference(last_sync.reference):
            preferred.append(last_sync.reference)
        preferred.extend(month_candidates())
        checked = set()
        for reference in preferred:
            if reference in checked:
                continue
            checked.add(reference)
            if self._probe_reference(reference):
                return reference
            if self._last_probe_status in RETRYABLE_STATUS:
                break

        raise RFBUnavailableError(
            "Não foi possível descobrir uma competência disponível no repositório "
            "oficial da Receita Federal. O servidor pode estar temporariamente "
            "indisponível. Tente novamente mais tarde."
        )

    def _synthetic_archives(self, reference):
        base = urljoin(self.base_url, reference.rstrip("/") + "/")
        names = ["Cnaes.zip", "Municipios.zip", "Naturezas.zip", "Motivos.zip", "Simples.zip"]
        names += [f"Estabelecimentos{i}.zip" for i in range(10)]
        names += [f"Empresas{i}.zip" for i in range(10)]
        return [{"name": name, "url": urljoin(base, name)} for name in names]

    def archives(self, reference):
        reference = normalize_reference(reference)
        url = urljoin(self.base_url, reference.rstrip("/") + "/")
        try:
            response = self.session.get(url, timeout=60)
            if response.status_code == 200:
                items = [
                    {"name": anchor.get("href"), "url": urljoin(url, anchor.get("href"))}
                    for anchor in BeautifulSoup(response.text, "html.parser").select("a[href]")
                    if str(anchor.get("href", "")).lower().endswith(".zip")
                ]
                response.close()
                if items:
                    return items
            else:
                response.close()
        except requests.RequestException:
            pass

        # A listagem de diretório pode retornar 5xx mesmo quando os ZIPs diretos
        # continuam disponíveis. Nesse caso, usa os nomes oficiais previsíveis.
        if self._probe_reference(reference):
            return self._synthetic_archives(reference)
        raise RFBUnavailableError(
            f"A competência {reference} não está acessível no repositório oficial "
            "da Receita Federal neste momento."
        )

    def download(self, item, reference, job=None):
        folder = self.download_dir / reference
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / item["name"]
        if target.exists() and target.stat().st_size > 0:
            return target

        temp = target.with_suffix(target.suffix + ".part")
        try:
            with self._request(
                item["url"], stream=True, timeout=self.timeout
            ) as response:
                total = 0
                with temp.open("wb") as output:
                    for chunk in response.iter_content(1024 * 1024):
                        if not chunk:
                            continue
                        output.write(chunk)
                        total += len(chunk)
                        if job and total % (25 * 1024 * 1024) < 1024 * 1024:
                            job.progress_message = (
                                f"Baixando {item['name']}: {total / 1024 / 1024:.1f} MB"
                            )
                            db.session.commit()
            if total == 0:
                raise RuntimeError(f"A Receita retornou o arquivo vazio: {item['name']}.")
            with zipfile.ZipFile(temp) as archive:
                bad_member = archive.testzip()
                if bad_member:
                    raise RuntimeError(
                        f"Arquivo corrompido {item['name']}; falha em {bad_member}."
                    )
            temp.replace(target)
            return target
        except Exception:
            if temp.exists():
                temp.unlink()
            raise

    def rows(self, path):
        with zipfile.ZipFile(path) as archive:
            members = [name for name in archive.namelist() if not name.endswith("/")]
            if not members:
                return
            with archive.open(members[0]) as raw:
                text = io.TextIOWrapper(
                    raw, encoding="latin-1", errors="replace", newline=""
                )
                yield from csv.reader(text, delimiter=";", quotechar='"')

    def _archive(self, items, startswith):
        return next(
            (item for item in items if item["name"].lower().startswith(startswith.lower())),
            None,
        )

    def _reference_map(self, items, reference, startswith):
        item = self._archive(items, startswith)
        if not item:
            return {}
        path = self.download(item, reference)
        result = {}
        for row in self.rows(path):
            if len(row) >= 2:
                result[row[0].strip()] = row[1].strip()
        return result

    def _merge_index_into_company(self, indexed, job=None):
        company = Company.query.filter_by(cnpj=indexed.cnpj).first()
        is_new = company is None
        if not company:
            company = Company(cnpj=indexed.cnpj, cnpj_valid=validate_cnpj(indexed.cnpj))
            db.session.add(company)
            db.session.flush()
            if job:
                job.companies_created += 1
        elif job:
            job.companies_updated += 1

        company.corporate_name = indexed.corporate_name or company.corporate_name
        company.trade_name = indexed.trade_name or company.trade_name
        company.main_cnae = indexed.main_cnae or company.main_cnae
        company.uf = indexed.uf or company.uf
        company.municipality = indexed.municipality or company.municipality
        company.primary_source = "RECEITA_FEDERAL_CNPJ"
        company.last_collected_at = datetime.utcnow()
        company.collection_reference = f"{indexed.reference}/{indexed.source_file}"

        profile = company.ensure_profile()
        profile.legal_nature_code = indexed.legal_nature_code
        profile.legal_nature_description = indexed.legal_nature_description
        profile.legal_size = indexed.legal_size
        profile.share_capital = indexed.share_capital
        profile.registration_status = indexed.registration_status
        profile.registration_status_code = indexed.registration_status_code
        profile.status_reason = indexed.status_reason
        profile.activity_start_date = indexed.activity_start_date
        profile.street_type = indexed.street_type
        profile.street = indexed.street
        profile.number = indexed.number
        profile.complement = indexed.complement
        profile.district = indexed.district
        profile.postal_code = indexed.postal_code
        profile.municipality_code = indexed.municipality_code
        profile.secondary_cnaes = indexed.secondary_cnaes or []
        profile.phone_1 = indexed.phone_1
        profile.phone_2 = indexed.phone_2
        profile.rfb_email = indexed.email
        profile.simples_option = indexed.simples_option
        profile.mei_option = indexed.mei_option
        profile.rfb_reference = indexed.reference
        profile.rfb_source_url = self.base_url + indexed.reference + "/"
        profile.rfb_last_sync = datetime.utcnow()
        profile.rfb_match_status = "CONFIRMADO"
        profile.rfb_match_method = "CNPJ_EXATO"
        profile.rfb_match_confidence = 100

        if indexed.email:
            info = inspect_email(
                indexed.email,
                source_type="RECEITA_FEDERAL_CNPJ",
                official_domain=indexed.email_domain,
            )
            if info["syntax_valid"]:
                contact = EmailContact.query.filter_by(
                    company_id=company.id, email=info["email"]
                ).first()
                if not contact:
                    db.session.add(EmailContact(
                        company=company,
                        email=info["email"],
                        domain=info["domain"],
                        contact_type=info["contact_type"],
                        generic_role=info["generic_role"],
                        consumer_provider=info["consumer_provider"],
                        syntax_valid=info["syntax_valid"],
                        mx_valid=info["mx_valid"],
                        confidence=info["confidence"],
                        source_type="RECEITA_FEDERAL_CNPJ",
                        source_url=profile.rfb_source_url,
                        source_page_title="Dados Abertos do CNPJ",
                    ))
                    if job:
                        job.emails_found += 1
            if not company.domain and indexed.email_domain and not info["consumer_provider"]:
                company.domain = indexed.email_domain

        recompute_company_intelligence(company)
        return company

    def collect(
        self,
        job,
        reference=None,
        limit=5000,
        uf=None,
        cnae_prefixes=None,
        include_simples=False,
    ):
        reference = normalize_reference(reference) or self.latest_reference()
        items = self.archives(reference)
        source_url = self.base_url + reference + "/"
        sync = RFBSync(
            reference=reference,
            status="RUNNING",
            filters={
                "limit": limit, "uf": uf,
                "cnae_prefixes": cnae_prefixes or [],
                "include_simples": include_simples,
            },
            source_url=source_url,
        )
        db.session.add(sync)
        db.session.commit()

        cnae_map = self._reference_map(items, reference, "cnaes")
        municipality_map = self._reference_map(items, reference, "municipios")
        nature_map = self._reference_map(items, reference, "naturezas")
        reason_map = self._reference_map(items, reference, "motivos")

        establishments = sorted(
            [item for item in items if item["name"].lower().startswith("estabelecimentos")],
            key=lambda item: archive_order(item, "estabelecimentos"),
        )
        companies = sorted(
            [item for item in items if item["name"].lower().startswith("empresas")],
            key=lambda item: archive_order(item, "empresas"),
        )
        if not establishments or not companies:
            sync.status = "FAILED"
            sync.finished_at = datetime.utcnow()
            db.session.commit()
            raise RuntimeError("Arquivos Empresas/Estabelecimentos não encontrados.")

        prefixes = [str(item).strip() for item in (cnae_prefixes or []) if str(item).strip()]
        selected_roots = set()
        selected_cnpjs = []
        selected = 0

        for item in establishments:
            if selected >= limit:
                break
            path = self.download(item, reference, job)
            job.progress_message = f"Processando {item['name']} e filtrando empresas elegíveis."
            db.session.commit()

            for row in self.rows(path):
                job.total_examined += 1
                if len(row) < 30:
                    continue

                status_code = row[5].strip()
                main_cnae = row[11].strip()
                row_uf = row[19].strip().upper()
                if status_code != "02":
                    continue
                if uf and row_uf != uf.upper():
                    continue
                if prefixes and not any(main_cnae.startswith(prefix) for prefix in prefixes):
                    continue

                cnpj = normalize_cnpj(row[0] + row[1] + row[2])
                raw_email = row[27].strip()
                email_info = inspect_email(raw_email) if raw_email else None

                indexed = db.session.get(RFBCompanyIndex, cnpj)
                if not indexed:
                    indexed = RFBCompanyIndex(
                        cnpj=cnpj, cnpj_root=row[0].strip(), reference=reference
                    )
                    db.session.add(indexed)

                indexed.trade_name = row[4].strip().upper() or None
                indexed.normalized_trade_name = normalize_name(indexed.trade_name)
                indexed.main_cnae = main_cnae or None
                indexed.cnae_description = cnae_map.get(main_cnae)
                indexed.secondary_cnaes = [
                    code.strip() for code in row[12].split(",") if code.strip()
                ]
                indexed.registration_status_code = status_code
                indexed.registration_status = STATUS_LABELS.get(status_code, status_code)
                indexed.status_reason = reason_map.get(row[7].strip())
                indexed.activity_start_date = parse_date(row[10])
                indexed.street_type = row[13].strip() or None
                indexed.street = row[14].strip() or None
                indexed.number = row[15].strip() or None
                indexed.complement = row[16].strip() or None
                indexed.district = row[17].strip() or None
                indexed.postal_code = row[18].strip() or None
                indexed.uf = row_uf or None
                indexed.municipality_code = row[20].strip() or None
                indexed.municipality = municipality_map.get(row[20].strip(), row[20].strip())
                indexed.phone_1 = "".join(filter(None, [row[21].strip(), row[22].strip()])) or None
                indexed.phone_2 = "".join(filter(None, [row[23].strip(), row[24].strip()])) or None
                indexed.email = email_info["email"] if email_info and email_info["syntax_valid"] else None
                indexed.email_domain = email_info["domain"] if indexed.email else None
                indexed.reference = reference
                indexed.source_file = item["name"]
                indexed.indexed_at = datetime.utcnow()

                selected_roots.add(row[0].strip())
                selected_cnpjs.append(cnpj)
                selected += 1
                if selected % 250 == 0:
                    job.progress_message = f"{selected} estabelecimentos elegíveis indexados."
                    sync.indexed_count = selected
                    db.session.commit()
                if selected >= limit:
                    break
        db.session.commit()

        pending_roots = set(selected_roots)
        for item in companies:
            if not pending_roots:
                break
            path = self.download(item, reference, job)
            job.progress_message = f"Enriquecendo razão social e porte em {item['name']}."
            db.session.commit()
            for row in self.rows(path):
                if len(row) < 7 or row[0].strip() not in pending_roots:
                    continue
                root = row[0].strip()
                for indexed in RFBCompanyIndex.query.filter_by(cnpj_root=root, reference=reference).all():
                    indexed.corporate_name = row[1].strip().upper() or None
                    indexed.normalized_name = normalize_name(indexed.corporate_name)
                    indexed.legal_nature_code = row[2].strip() or None
                    indexed.legal_nature_description = nature_map.get(indexed.legal_nature_code)
                    indexed.share_capital = parse_float(row[4])
                    indexed.legal_size = SIZE_LABELS.get(row[5].strip(), row[5].strip())
                pending_roots.discard(root)
            db.session.commit()

        if include_simples:
            simples_item = self._archive(items, "simples")
            if simples_item:
                path = self.download(simples_item, reference, job)
                roots = set(selected_roots)
                job.progress_message = "Consultando opção pelo Simples Nacional e MEI."
                db.session.commit()
                for row in self.rows(path):
                    if len(row) < 7 or row[0].strip() not in roots:
                        continue
                    for indexed in RFBCompanyIndex.query.filter_by(
                        cnpj_root=row[0].strip(), reference=reference
                    ).all():
                        indexed.simples_option = row[1].strip() or None
                        indexed.mei_option = row[4].strip() or None
                db.session.commit()

        job.progress_message = "Integrando os dados oficiais às fichas das empresas."
        db.session.commit()
        for position, cnpj in enumerate(selected_cnpjs, start=1):
            indexed = db.session.get(RFBCompanyIndex, cnpj)
            if indexed:
                self._merge_index_into_company(indexed, job)
            if position % 200 == 0:
                db.session.commit()
        db.session.commit()

        sync.status = "SUCCESS"
        sync.indexed_count = selected
        sync.finished_at = datetime.utcnow()
        db.session.commit()
        job.progress_message = (
            f"Receita Federal concluída: {selected} empresas indexadas e enriquecidas."
        )
        return selected

def enrich_company_from_local_rfb(company):
    profile = company.ensure_profile()
    candidates = []
    method = None

    if company.cnpj:
        indexed = db.session.get(RFBCompanyIndex, company.cnpj)
        if indexed:
            candidates = [indexed]
            method = "CNPJ_EXATO"

    if not candidates and company.domain:
        candidates = RFBCompanyIndex.query.filter_by(
            email_domain=normalize_domain(company.domain)
        ).limit(10).all()
        if len(candidates) == 1:
            method = "DOMINIO_EMAIL_UNICO"

    if not candidates:
        normalized = normalize_name(company.corporate_name or company.trade_name)
        if normalized:
            candidates = RFBCompanyIndex.query.filter(
                (RFBCompanyIndex.normalized_name == normalized)
                | (RFBCompanyIndex.normalized_trade_name == normalized)
            ).limit(10).all()
            if len(candidates) == 1:
                method = "NOME_EXATO_UNICO"

    if len(candidates) != 1:
        profile.rfb_match_status = (
            "BASE_NAO_SINCRONIZADA"
            if RFBCompanyIndex.query.count() == 0
            else "AMBIGUO" if len(candidates) > 1 else "NAO_ENCONTRADO"
        )
        profile.rfb_match_candidates = [
            {
                "cnpj": item.cnpj,
                "razao_social": item.corporate_name,
                "nome_fantasia": item.trade_name,
                "uf": item.uf,
                "municipio": item.municipality,
            }
            for item in candidates
        ]
        db.session.flush()
        return False

    indexed = candidates[0]
    collector = RFBCollector(
        current_app.config["RFB_CNPJ_BASE_URL"],
        current_app.config["DOWNLOAD_DIR"],
        current_app.config["RFB_DOWNLOAD_TIMEOUT"],
    )
    collector._merge_index_into_company(indexed)
    profile = company.ensure_profile()
    profile.rfb_match_method = method
    profile.rfb_match_confidence = 100 if method == "CNPJ_EXATO" else 90
    profile.rfb_match_status = "CONFIRMADO"
    db.session.flush()
    return True
