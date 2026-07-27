from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from flask import current_app
from ..extensions import db
from ..models import (
    Company, EmailContact, CollectionJob, TransactionalFeature,
    PublicDocumentEvidence, ProviderEvidence, TechnologyEvidence,
)
from ..collectors.search import BraveSearch
from ..collectors.website import WebsiteCrawler
from ..collectors.rfb import (
    RFBCollector, enrich_company_from_local_rfb,
    RFBUnavailableError, RFBReferenceError,
)
from ..collectors.dns_intelligence import DNSIntelligenceCollector
from .cnpj import normalize_cnpj, validate_cnpj
from .email_tools import inspect_email, normalize_domain
from .intelligence import recompute_company_intelligence
from .connector_orchestration import execute_connector
from .tranco_service import sync_tranco

EXECUTOR = ThreadPoolExecutor(max_workers=3)

def _company_from_inputs(cnpj=None, company_name=None, website=None):
    normalized_cnpj = normalize_cnpj(cnpj) if cnpj else None
    domain = normalize_domain(website)
    normalized_name = (company_name or "").strip().upper()

    company = None
    if normalized_cnpj:
        company = Company.query.filter_by(cnpj=normalized_cnpj).first()
    if not company and domain:
        company = Company.query.filter_by(domain=domain).first()
    if not company and normalized_name:
        company = Company.query.filter(
            db.func.upper(Company.corporate_name) == normalized_name
        ).first()
    return company, normalized_cnpj, domain, normalized_name

def _store_public_intelligence(company, result):
    TransactionalFeature.query.filter_by(company_id=company.id).delete(
        synchronize_session=False
    )
    PublicDocumentEvidence.query.filter_by(company_id=company.id).delete(
        synchronize_session=False
    )
    ProviderEvidence.query.filter(
        ProviderEvidence.company_id == company.id,
        ProviderEvidence.evidence_type == "DOCUMENTACAO_PUBLICA",
    ).delete(synchronize_session=False)

    TechnologyEvidence.query.filter_by(
        company_id=company.id, source_code="WEBSITE"
    ).delete(synchronize_session=False)

    for technology in result.get("technologies", []):
        db.session.add(TechnologyEvidence(
            company=company,
            technology=technology,
            category="Detecção própria em HTML/scripts",
            evidence_type="PUBLIC_WEB_SIGNATURE",
            evidence_value=technology,
            source_code="WEBSITE",
            source_url=result.get("start_url"),
            confidence=75,
        ))

    for feature in result.get("features", []):
        db.session.add(TransactionalFeature(
            company=company,
            feature_code=feature["feature_code"],
            label=feature["label"],
            evidence_url=feature.get("evidence_url"),
            evidence_text=feature.get("evidence_text"),
            confidence=feature.get("confidence", 70),
            detection_method="PUBLIC_PAGE",
        ))

    for document in result.get("documents", []):
        db.session.add(PublicDocumentEvidence(
            company=company,
            document_type=document["document_type"],
            title=document.get("title"),
            url=document["url"],
            evidence_text=document.get("evidence_text"),
        ))

    for mention in result.get("provider_mentions", []):
        db.session.add(ProviderEvidence(
            company=company,
            provider=mention["provider"],
            channel="TRANSACTIONAL",
            evidence_type="DOCUMENTACAO_PUBLICA",
            evidence_value=mention.get("evidence_text") or mention["provider"],
            source=mention.get("url"),
            score=45,
        ))
        db.session.add(PublicDocumentEvidence(
            company=company,
            document_type="PROVIDER_MENTION",
            title=f"Menção pública a {mention['provider']}",
            url=mention.get("url"),
            evidence_text=mention.get("evidence_text"),
            provider_mention=mention["provider"],
        ))

def _save_website(company, result, job):
    company.website_url = result["start_url"]
    company.domain = result["domain"] or company.domain
    company.website_title = result["title"] or company.website_title
    company.website_description = result["description"] or company.website_description
    company.technologies = sorted(
        set((company.technologies or []) + result.get("technologies", []))
    )
    company.social_networks = sorted(
        set((company.social_networks or []) + result.get("social_networks", []))
    )
    company.last_collected_at = datetime.utcnow()
    company.primary_source = company.primary_source or "PESQUISA_WEB"

    if not company.corporate_name:
        company.corporate_name = (
            (result.get("title") or result.get("domain") or "EMPRESA SEM NOME")
            .split("|")[0].strip().upper()
        )

    for item in result.get("emails", []):
        info = inspect_email(
            item["email"],
            source_type="SITE_CORPORATIVO",
            official_domain=result["domain"],
        )
        if not info["syntax_valid"]:
            continue
        contact = EmailContact.query.filter_by(
            company_id=company.id, email=info["email"]
        ).first()
        if not contact:
            contact = EmailContact(
                company=company,
                email=info["email"],
                domain=info["domain"],
                contact_type=info["contact_type"],
                generic_role=info["generic_role"],
                consumer_provider=info["consumer_provider"],
                syntax_valid=info["syntax_valid"],
                mx_valid=info["mx_valid"],
                confidence=info["confidence"],
                source_type="SITE_CORPORATIVO",
                source_url=item.get("source_url"),
                source_page_title=item.get("source_page_title"),
            )
            db.session.add(contact)
            job.emails_found += 1
        else:
            contact.last_seen_at = datetime.utcnow()
            contact.mx_valid = info["mx_valid"]
            contact.confidence = info["confidence"]
            contact.source_url = item.get("source_url") or contact.source_url
            contact.source_page_title = (
                item.get("source_page_title") or contact.source_page_title
            )

    _store_public_intelligence(company, result)
    parameters = dict(job.parameters or {})
    parameters.update({
        "result_company_id": company.id,
        "result_domain": company.domain,
        "pages_visited": result.get("pages_visited", []),
        "pages_succeeded": result.get("pages_succeeded", []),
        "result_email_count": len(company.active_emails),
        "features_detected": len(result.get("features", [])),
        "documents_detected": len(result.get("documents", [])),
    })
    job.parameters = parameters
    db.session.flush()

def _website_worker(app, job_id):
    with app.app_context():
        job = db.session.get(CollectionJob, job_id)
        job.status = "RUNNING"
        job.started_at = datetime.utcnow()
        db.session.commit()

        try:
            params = job.parameters or {}
            company, normalized_cnpj, _, normalized_name = _company_from_inputs(
                params.get("cnpj"), params.get("company_name"), params.get("website")
            )
            if not company:
                company = Company(
                    cnpj=normalized_cnpj,
                    cnpj_valid=validate_cnpj(normalized_cnpj) if normalized_cnpj else False,
                    corporate_name=normalized_name or None,
                    primary_source="PESQUISA_WEB",
                )
                db.session.add(company)
                db.session.flush()
                company.ensure_profile()
                job.companies_created += 1
            else:
                company.ensure_profile()
                job.companies_updated += 1

            early_parameters = dict(job.parameters or {})
            early_parameters["result_company_id"] = company.id
            job.parameters = early_parameters
            db.session.commit()

            if params.get("enrich_rfb", True):
                job.progress_message = "Consultando o índice local da Receita Federal."
                db.session.commit()
                enrich_company_from_local_rfb(company)

            target = params.get("website") or company.website_url or company.domain
            if not target:
                search = BraveSearch(
                    app.config["BRAVE_SEARCH_API_KEY"],
                    app.config["BRAVE_SEARCH_ENDPOINT"],
                )
                job.progress_message = "Localizando o site corporativo pela Brave Search."
                db.session.commit()
                found = search.find_site(company.corporate_name or normalized_name, company.cnpj)
                if not found:
                    raise RuntimeError("Nenhum site corporativo confiável foi encontrado.")
                target = found["url"]
                company.collection_reference = "brave:" + found["query"]

            crawler = WebsiteCrawler(
                app.config["CRAWLER_USER_AGENT"],
                app.config["CRAWLER_TIMEOUT"],
                app.config["CRAWLER_DELAY_SECONDS"],
                int(params.get("max_pages") or app.config["CRAWLER_MAX_PAGES"]),
            )
            job.progress_message = f"Examinando site, documentação e fluxos públicos de {target}."
            db.session.commit()
            result = crawler.crawl(target)
            job.total_examined = len(result.get("pages_succeeded", []))
            _save_website(company, result, job)

            if params.get("analyze_dns", True):
                job.progress_message = "Analisando MX, SPF, DMARC, DKIM e assinaturas de fornecedores."
                db.session.commit()
                dns_result = DNSIntelligenceCollector(
                    app.config["DNS_TIMEOUT"], app.config["DNS_LIFETIME"]
                ).collect(company)
                params = dict(job.parameters or {})
                params["dns_records"] = dns_result["records"]
                params["provider_evidence"] = dns_result["evidence"]
                job.parameters = params

            for source_code in params.get("external_sources", []) or []:
                job.progress_message = f"Consultando fonte externa {source_code}."
                db.session.commit()
                execute_connector(company, source_code)

            db.session.flush()
            db.session.expire(
                company,
                [
                    "dns_records", "provider_evidence", "transactional_features",
                    "public_documents", "technology_evidence", "domain_metrics",
                ],
            )
            recompute_company_intelligence(company)
            db.session.commit()

            job.status = "SUCCESS"
            job.progress_message = (
                f"Concluído: {job.total_examined} páginas; {job.emails_found} novo(s) e-mail(s); "
                f"{len(company.transactional_features)} funcionalidade(s) transacional(is); "
                f"{len(company.provider_evidence)} evidência(s) de fornecedor."
            )
        except Exception as exc:
            db.session.rollback()
            job = db.session.get(CollectionJob, job_id)
            job.status = "FAILED"
            job.errors = [str(exc)]
            job.progress_message = str(exc)
        finally:
            job.finished_at = datetime.utcnow()
            db.session.commit()

def _rfb_worker(app, job_id):
    with app.app_context():
        job = db.session.get(CollectionJob, job_id)
        job.status = "RUNNING"
        job.started_at = datetime.utcnow()
        db.session.commit()
        try:
            params = job.parameters or {}
            collector = RFBCollector(
                app.config["RFB_CNPJ_BASE_URL"],
                app.config["DOWNLOAD_DIR"],
                app.config["RFB_DOWNLOAD_TIMEOUT"],
            )
            collector.collect(
                job,
                reference=params.get("reference"),
                limit=int(params.get("limit") or 5000),
                uf=params.get("uf"),
                cnae_prefixes=params.get("cnae_prefixes") or [],
                include_simples=bool(params.get("include_simples")),
            )
            job.status = "SUCCESS"
        except Exception as exc:
            db.session.rollback()
            from ..models import RFBSync
            job = db.session.get(CollectionJob, job_id)
            job.status = "FAILED"
            params = dict(job.parameters or {})
            if isinstance(exc, RFBUnavailableError):
                params["failure_kind"] = "RFB_UNAVAILABLE"
                job.progress_message = str(exc)
            elif isinstance(exc, RFBReferenceError):
                params["failure_kind"] = "INVALID_REFERENCE"
                job.progress_message = str(exc)
            else:
                params["failure_kind"] = "RFB_PROCESSING_ERROR"
                job.progress_message = (
                    "A sincronização não foi concluída. "
                    f"Detalhe técnico: {exc}"
                )
            job.parameters = params
            job.errors = [str(exc)]
            running_sync = RFBSync.query.filter_by(status="RUNNING").order_by(RFBSync.started_at.desc()).first()
            if running_sync:
                running_sync.status = "FAILED"
                running_sync.finished_at = datetime.utcnow()
        finally:
            job.finished_at = datetime.utcnow()
            db.session.commit()

def _local_rfb_enrich_worker(app, job_id, company_id):
    with app.app_context():
        job = db.session.get(CollectionJob, job_id)
        company = db.session.get(Company, company_id)
        job.status = "RUNNING"
        job.started_at = datetime.utcnow()
        db.session.commit()
        try:
            matched = enrich_company_from_local_rfb(company)
            db.session.expire(
                company,
                ["provider_evidence", "technology_evidence", "domain_metrics"],
            )
            recompute_company_intelligence(company)
            params = dict(job.parameters or {})
            params["result_company_id"] = company.id
            job.parameters = params
            job.companies_updated = 1 if matched else 0
            job.status = "SUCCESS"
            job.progress_message = (
                "Dados oficiais integrados à ficha."
                if matched else
                "Nenhuma correspondência única foi encontrada no índice local da Receita Federal."
            )
        except Exception as exc:
            job.status = "FAILED"
            job.errors = [str(exc)]
            job.progress_message = str(exc)
        finally:
            job.finished_at = datetime.utcnow()
            db.session.commit()

def start_website_job(
    company_name, cnpj=None, website=None, max_pages=15,
    analyze_dns=True, enrich_rfb=True, external_sources=None,
):
    app = current_app._get_current_object()
    job = CollectionJob(
        job_type="WEBSITE_INTELLIGENCE",
        parameters={
            "company_name": company_name,
            "cnpj": cnpj,
            "website": website,
            "max_pages": max_pages,
            "analyze_dns": analyze_dns,
            "enrich_rfb": enrich_rfb,
            "external_sources": external_sources or [],
        },
        progress_message="Aguardando execução.",
    )
    db.session.add(job)
    db.session.commit()
    EXECUTOR.submit(_website_worker, app, job.id)
    return job

def start_rfb_job(reference, limit, uf, prefixes, include_simples=False):
    app = current_app._get_current_object()
    values = [
        item.strip()
        for item in str(prefixes or "").replace(";", ",").split(",")
        if item.strip()
    ]
    job = CollectionJob(
        job_type="RFB_OPEN_DATA",
        parameters={
            "reference": reference or None,
            "limit": int(limit),
            "uf": uf or None,
            "cnae_prefixes": values,
            "include_simples": include_simples,
        },
        progress_message="Aguardando download e processamento dos dados oficiais.",
    )
    db.session.add(job)
    db.session.commit()
    EXECUTOR.submit(_rfb_worker, app, job.id)
    return job

def start_local_rfb_enrichment(company):
    app = current_app._get_current_object()
    job = CollectionJob(
        job_type="RFB_LOCAL_ENRICHMENT",
        parameters={"result_company_id": company.id},
        progress_message="Aguardando consulta ao índice local da Receita Federal.",
    )
    db.session.add(job)
    db.session.commit()
    EXECUTOR.submit(_local_rfb_enrich_worker, app, job.id, company.id)
    return job


def _external_connector_worker(app, job_id, company_id, source_codes):
    with app.app_context():
        job = db.session.get(CollectionJob, job_id)
        company = db.session.get(Company, company_id)
        job.status = "RUNNING"
        job.started_at = datetime.utcnow()
        db.session.commit()
        completed = []
        failures = []
        try:
            for code in source_codes:
                job.progress_message = f"Consultando {code} para {company.domain}."
                db.session.commit()
                try:
                    execute_connector(company, code)
                    completed.append(code)
                except Exception as exc:
                    failures.append(f"{code}: {exc}")
            db.session.expire(
                company,
                ["provider_evidence", "technology_evidence", "domain_metrics"],
            )
            recompute_company_intelligence(company)
            params = dict(job.parameters or {})
            params["result_company_id"] = company.id
            params["completed_sources"] = completed
            params["failed_sources"] = failures
            job.parameters = params
            job.companies_updated = 1
            job.status = "SUCCESS" if completed else "FAILED"
            job.progress_message = (
                f"Fontes concluídas: {', '.join(completed) or 'nenhuma'}."
                + (f" Falhas: {'; '.join(failures)}" if failures else "")
            )
            if failures and not completed:
                job.errors = failures
        except Exception as exc:
            job.status = "FAILED"
            job.errors = [str(exc)]
            job.progress_message = str(exc)
        finally:
            job.finished_at = datetime.utcnow()
            db.session.commit()


def _tranco_worker(app, job_id):
    with app.app_context():
        job = db.session.get(CollectionJob, job_id)
        job.status = "RUNNING"
        job.started_at = datetime.utcnow()
        db.session.commit()
        try:
            params = job.parameters or {}
            result = sync_tranco(
                job,
                scan_limit=int(params.get("scan_limit") or 1_000_000),
                import_br=bool(params.get("import_br")),
                import_limit=int(params.get("import_limit") or 1000),
            )
            from ..models import DomainMetric
            ranked_companies = (
                Company.query.join(DomainMetric)
                .filter(
                    DomainMetric.metric_code == "TRANCO_RANK",
                    DomainMetric.source_code == "TRANCO",
                    DomainMetric.reference_date == result["list_id"],
                )
                .distinct().all()
            )
            for index, company in enumerate(ranked_companies, start=1):
                db.session.expire(company, ["domain_metrics"])
                recompute_company_intelligence(company)
                if index % 200 == 0:
                    job.progress_message = (
                        f"Recalculando inteligência com Tranco: "
                        f"{index}/{len(ranked_companies)} empresas."
                    )
                    db.session.commit()
            job.status = "SUCCESS"
        except Exception as exc:
            job.status = "FAILED"
            job.errors = [str(exc)]
            job.progress_message = str(exc)
        finally:
            job.finished_at = datetime.utcnow()
            db.session.commit()


def start_external_connector_job(company, source_codes):
    app = current_app._get_current_object()
    values = [
        code.strip().upper()
        for code in (source_codes or [])
        if code and code.strip()
    ]
    job = CollectionJob(
        job_type="EXTERNAL_CONNECTOR_ENRICHMENT",
        parameters={
            "result_company_id": company.id,
            "source_codes": values,
        },
        progress_message="Aguardando enriquecimento por fontes externas.",
    )
    db.session.add(job)
    db.session.commit()
    EXECUTOR.submit(_external_connector_worker, app, job.id, company.id, values)
    return job


def start_tranco_job(scan_limit=1_000_000, import_br=False, import_limit=1000):
    app = current_app._get_current_object()
    job = CollectionJob(
        job_type="TRANCO_SYNC",
        parameters={
            "scan_limit": int(scan_limit),
            "import_br": bool(import_br),
            "import_limit": int(import_limit),
        },
        progress_message="Aguardando download da lista Tranco.",
    )
    db.session.add(job)
    db.session.commit()
    EXECUTOR.submit(_tranco_worker, app, job.id)
    return job
