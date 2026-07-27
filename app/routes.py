from collections import Counter, defaultdict
from pathlib import Path
import csv
from flask import (
    Blueprint, current_app, flash, jsonify, redirect, render_template,
    request, send_file, url_for,
)
from werkzeug.utils import secure_filename
from openpyxl import Workbook
from sqlalchemy import func

from .extensions import db
from .models import (
    Company, CompanyProfile, EmailContact, CollectionJob, RFBSync,
    RFBCompanyIndex, ProviderEvidence, TransactionalFeature, DNSRecord,
    DataSource, TechnologyEvidence, DomainMetric, ConnectorRun,
)
from .services.jobs import (
    start_website_job, start_rfb_job, start_local_rfb_enrichment,
    start_external_connector_job, start_tranco_job,
)
from .services.connector_orchestration import import_external_csv
from .services.source_catalog import seed_source_catalog
from .collectors.rfb import normalize_reference, RFBReferenceError

web_bp = Blueprint("web", __name__)
api_bp = Blueprint("api", __name__)

def _safe_int(value, default, minimum, maximum):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(parsed, maximum))

def pct(value, total):
    return round(value * 100 / total, 1) if total else 0

def dashboard_metrics():
    companies = Company.query.count()
    emails = EmailContact.query.filter_by(suppressed=False).count()
    with_email = (
        db.session.query(func.count(func.distinct(EmailContact.company_id)))
        .filter(EmailContact.suppressed.is_(False)).scalar() or 0
    )
    mx = EmailContact.query.filter_by(mx_valid=True, suppressed=False).count()
    profiles = CompanyProfile.query.all()
    provider_identified = sum(bool(item.primary_email_provider) for item in profiles)
    dmarc = sum(bool(item.has_dmarc) for item in profiles)
    rfb_confirmed = sum(item.rfb_match_status == "CONFIRMADO" for item in profiles)
    return {
        "companies": companies,
        "emails": emails,
        "with_email": with_email,
        "coverage": pct(with_email, companies),
        "mx": mx,
        "mx_rate": pct(mx, emails),
        "provider_identified": provider_identified,
        "provider_rate": pct(provider_identified, companies),
        "dmarc": dmarc,
        "dmarc_rate": pct(dmarc, companies),
        "rfb_confirmed": rfb_confirmed,
        "rfb_rate": pct(rfb_confirmed, companies),
    }

def intelligence_data():
    profiles = CompanyProfile.query.all()
    providers = Counter()
    provider_volume = defaultdict(int)
    maturity = Counter()
    for profile in profiles:
        provider = profile.primary_email_provider or "NÃO IDENTIFICADO"
        providers[provider] += 1
        provider_volume[provider] += int(profile.estimated_volume_max or 0)
        maturity[profile.transactional_maturity_level or "NÃO CALCULADA"] += 1

    feature_counts = (
        db.session.query(TransactionalFeature.label, func.count(func.distinct(TransactionalFeature.company_id)))
        .group_by(TransactionalFeature.label)
        .order_by(func.count(func.distinct(TransactionalFeature.company_id)).desc())
        .all()
    )
    total_provider_companies = sum(providers.values())
    total_volume = sum(provider_volume.values())

    provider_rows = []
    for provider, count in providers.most_common():
        provider_rows.append({
            "provider": provider,
            "companies": count,
            "company_share": pct(count, total_provider_companies),
            "volume": provider_volume[provider],
            "volume_share": pct(provider_volume[provider], total_volume),
        })

    opportunities = []
    for company in Company.query.all():
        profile = company.profile
        if not profile:
            continue
        score = int(profile.estimated_volume_max or 0)
        if profile.primary_email_provider and profile.primary_email_provider != "ZeptoMail":
            score += 200_000
        if (profile.transactional_maturity_score or 0) >= 50:
            score += 100_000
        opportunities.append((score, company))
    opportunities.sort(key=lambda item: item[0], reverse=True)

    return {
        "provider_rows": provider_rows,
        "maturity_rows": maturity.most_common(),
        "feature_rows": feature_counts,
        "opportunities": [item[1] for item in opportunities[:15]],
        "total_volume": total_volume,
        "technology_rows": (
            db.session.query(
                TechnologyEvidence.technology,
                func.count(func.distinct(TechnologyEvidence.company_id))
            )
            .group_by(TechnologyEvidence.technology)
            .order_by(func.count(func.distinct(TechnologyEvidence.company_id)).desc())
            .limit(20).all()
        ),
        "metric_coverage": (
            db.session.query(
                DomainMetric.metric_code,
                func.count(func.distinct(DomainMetric.company_id))
            )
            .group_by(DomainMetric.metric_code)
            .order_by(func.count(func.distinct(DomainMetric.company_id)).desc())
            .all()
        ),
    }

@web_bp.get("/")
def dashboard():
    sectors = (
        db.session.query(Company.macro_sector, func.count(Company.id))
        .group_by(Company.macro_sector)
        .order_by(func.count(Company.id).desc()).all()
    )
    providers = (
        db.session.query(CompanyProfile.primary_email_provider, func.count(CompanyProfile.company_id))
        .group_by(CompanyProfile.primary_email_provider)
        .order_by(func.count(CompanyProfile.company_id).desc()).all()
    )
    jobs = CollectionJob.query.order_by(CollectionJob.created_at.desc()).limit(8).all()
    return render_template(
        "dashboard.html",
        metrics=dashboard_metrics(),
        sectors=sectors,
        providers=providers,
        jobs=jobs,
    )

@web_bp.get("/intelligence")
def intelligence():
    data = intelligence_data()
    return render_template("intelligence.html", **data)

@web_bp.route("/collect", methods=["GET", "POST"])
def collect():
    if request.method == "POST":
        action = request.form.get("action")

        if action == "website":
            name = request.form.get("company_name", "").strip()
            cnpj = request.form.get("cnpj", "").strip() or None
            website = request.form.get("website", "").strip() or None
            max_pages = _safe_int(request.form.get("max_pages"), 15, 3, 30)
            analyze_dns = request.form.get("analyze_dns") == "on"
            enrich_rfb = request.form.get("enrich_rfb") == "on"
            external_sources = request.form.getlist("external_sources")

            if not name and not cnpj and not website:
                flash("Informe o nome, o CNPJ ou o site da empresa.", "danger")
            elif not website and not current_app.config["BRAVE_SEARCH_API_KEY"]:
                flash(
                    "Para descobrir o site automaticamente, configure BRAVE_SEARCH_API_KEY.",
                    "danger",
                )
            else:
                job = start_website_job(
                    name, cnpj, website, max_pages,
                    analyze_dns=analyze_dns, enrich_rfb=enrich_rfb,
                    external_sources=external_sources,
                )
                return redirect(url_for("web.job", job_id=job.id))

        if action == "rfb":
            try:
                reference = normalize_reference(request.form.get("reference", ""))
            except RFBReferenceError as exc:
                flash(str(exc), "danger")
                return redirect(url_for("web.collect"))
            job = start_rfb_job(
                reference,
                _safe_int(request.form.get("limit"), 100, 1, 50000),
                request.form.get("uf", "").strip().upper(),
                request.form.get("cnae_prefixes", ""),
                include_simples=request.form.get("include_simples") == "on",
            )
            return redirect(url_for("web.job", job_id=job.id))

    recent_companies = Company.query.order_by(Company.created_at.desc()).limit(6).all()
    return render_template(
        "collect.html",
        brave_configured=bool(current_app.config["BRAVE_SEARCH_API_KEY"]),
        recent_companies=recent_companies,
        rfb_index_count=RFBCompanyIndex.query.count(),
        optional_sources=DataSource.query.filter(
            DataSource.code.in_(["BUILTWITH", "WAPPALYZER", "STORELEADS", "SIMILARWEB", "DNSLYTICS"])
        ).order_by(DataSource.name).all(),
        prefill={
            "company_name": request.args.get("company_name", ""),
            "cnpj": request.args.get("cnpj", ""),
            "website": request.args.get("website", ""),
            "max_pages": request.args.get("max_pages", "15"),
        },
    )

@web_bp.route("/receita", methods=["GET", "POST"])
def receita():
    if request.method == "POST":
        try:
            reference = normalize_reference(request.form.get("reference", ""))
        except RFBReferenceError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("web.receita"))
        job = start_rfb_job(
            reference,
            _safe_int(request.form.get("limit"), 1000, 1, 50000),
            request.form.get("uf", "").strip().upper(),
            request.form.get("cnae_prefixes", ""),
            include_simples=request.form.get("include_simples") == "on",
        )
        return redirect(url_for("web.job", job_id=job.id))

    last_sync = RFBSync.query.order_by(RFBSync.started_at.desc()).first()
    by_reference = (
        db.session.query(RFBCompanyIndex.reference, func.count(RFBCompanyIndex.cnpj))
        .group_by(RFBCompanyIndex.reference)
        .order_by(RFBCompanyIndex.reference.desc()).all()
    )
    return render_template(
        "receita.html",
        last_sync=last_sync,
        index_count=RFBCompanyIndex.query.count(),
        company_confirmed=CompanyProfile.query.filter_by(rfb_match_status="CONFIRMADO").count(),
        by_reference=by_reference,
    )


@web_bp.route("/sources", methods=["GET", "POST"])
def sources():
    if request.method == "POST":
        action = request.form.get("action")

        if action == "refresh":
            seed_source_catalog()
            flash("Catálogo de fontes atualizado.", "success")
            return redirect(url_for("web.sources"))

        if action == "tranco":
            job = start_tranco_job(
                scan_limit=_safe_int(
                    request.form.get("scan_limit"), 1_000_000, 1_000, 1_000_000
                ),
                import_br=request.form.get("import_br") == "on",
                import_limit=_safe_int(
                    request.form.get("import_limit"), 500, 1, 10000
                ),
            )
            return redirect(url_for("web.job", job_id=job.id))

        if action == "import":
            uploaded = request.files.get("file")
            if not uploaded or not uploaded.filename:
                flash("Selecione um arquivo CSV.", "danger")
                return redirect(url_for("web.sources"))
            filename = secure_filename(uploaded.filename)
            if not filename.lower().endswith(".csv"):
                flash("Nesta versão, a importação externa aceita CSV.", "danger")
                return redirect(url_for("web.sources"))
            import_dir = Path(current_app.config["INSTANCE_DIR"]) / "imports"
            import_dir.mkdir(parents=True, exist_ok=True)
            file_path = import_dir / filename
            uploaded.save(file_path)
            try:
                result = import_external_csv(file_path)
                flash(
                    f"Importação concluída: {result['companies_created']} empresa(s) criada(s), "
                    f"{result['companies_updated']} atualizada(s) e "
                    f"{result['evidences_created']} evidência(s).",
                    "success",
                )
            except Exception as exc:
                flash(f"Falha na importação: {exc}", "danger")
            return redirect(url_for("web.sources"))

    seed_source_catalog()
    all_sources = DataSource.query.order_by(
        DataSource.category, DataSource.name
    ).all()
    return render_template(
        "sources.html",
        operational_sources=[
            item for item in all_sources
            if item.last_status != "NÃO_IMPLEMENTADO"
        ],
        planned_sources=[
            item for item in all_sources
            if item.last_status == "NÃO_IMPLEMENTADO"
        ],
        recent_runs=ConnectorRun.query.order_by(ConnectorRun.started_at.desc()).limit(30).all(),
        tranco_count=DomainMetric.query.filter_by(
            metric_code="TRANCO_RANK", source_code="TRANCO"
        ).count(),
    )


@web_bp.get("/jobs")
def jobs():
    return render_template(
        "jobs.html",
        jobs=CollectionJob.query.order_by(CollectionJob.created_at.desc()).all(),
    )

@web_bp.get("/jobs/<job_id>")
def job(job_id):
    item = db.get_or_404(CollectionJob, job_id)
    company = db.session.get(Company, item.result_company_id) if item.result_company_id else None
    params = item.parameters or {}
    retry_url = url_for(
        "web.collect",
        company_name=params.get("company_name", ""),
        cnpj=params.get("cnpj", ""),
        website=params.get("website", ""),
        max_pages=params.get("max_pages", 15),
    )
    return render_template(
        "job.html", job=item, company=company, retry_url=retry_url,
    )

@web_bp.get("/companies")
def companies():
    query = Company.query
    term = request.args.get("q", "").strip()
    with_email = request.args.get("with_email") == "1"
    provider = request.args.get("provider", "").strip()
    sector = request.args.get("sector", "").strip()

    if term:
        like = f"%{term}%"
        query = query.filter(db.or_(
            Company.corporate_name.ilike(like),
            Company.trade_name.ilike(like),
            Company.cnpj.ilike(like),
            Company.domain.ilike(like),
        ))
    if with_email:
        query = query.join(EmailContact).filter(
            EmailContact.suppressed.is_(False)
        ).distinct()
    if provider:
        query = query.join(CompanyProfile).filter(
            CompanyProfile.primary_email_provider == provider
        )
    if sector:
        query = query.filter(Company.macro_sector == sector)

    sectors = [
        row[0] for row in db.session.query(Company.macro_sector)
        .filter(Company.macro_sector.isnot(None)).distinct()
        .order_by(Company.macro_sector)
    ]
    providers = [
        row[0] for row in db.session.query(CompanyProfile.primary_email_provider)
        .filter(CompanyProfile.primary_email_provider.isnot(None)).distinct()
        .order_by(CompanyProfile.primary_email_provider)
    ]
    return render_template(
        "companies.html",
        companies=query.order_by(Company.corporate_name).limit(2000).all(),
        term=term, with_email=with_email, selected_provider=provider,
        selected_sector=sector, sectors=sectors, providers=providers,
    )

@web_bp.get("/companies/<company_id>")
def company_detail(company_id):
    company = db.get_or_404(Company, company_id)
    company.ensure_profile()
    recent_jobs = CollectionJob.query.order_by(CollectionJob.created_at.desc()).limit(200).all()
    company_jobs = [item for item in recent_jobs if item.result_company_id == company.id][:10]
    provider_scores = defaultdict(float)
    for evidence in company.provider_evidence:
        provider_scores[evidence.provider] += float(evidence.score or 0)
    ranked_providers = sorted(provider_scores.items(), key=lambda item: item[1], reverse=True)
    return render_template(
        "company_detail.html",
        company=company,
        company_jobs=company_jobs,
        ranked_providers=ranked_providers,
        optional_sources=DataSource.query.filter(
            DataSource.code.in_(["BUILTWITH", "WAPPALYZER", "STORELEADS", "SIMILARWEB", "DNSLYTICS"])
        ).order_by(DataSource.name).all(),
    )

@web_bp.post("/companies/<company_id>/collect-again")
def collect_again(company_id):
    company = db.get_or_404(Company, company_id)
    website = request.form.get("website", "").strip() or company.website_url or company.domain
    max_pages = _safe_int(request.form.get("max_pages"), 25, 3, 30)
    job = start_website_job(
        company.display_name, company.cnpj, website, max_pages,
        analyze_dns=True, enrich_rfb=True,
    )
    return redirect(url_for("web.job", job_id=job.id))

@web_bp.post("/companies/<company_id>/external-enrichment")
def external_enrichment(company_id):
    company = db.get_or_404(Company, company_id)
    source_codes = request.form.getlist("source_codes")
    if not source_codes:
        flash("Selecione ao menos uma fonte externa.", "warning")
        return redirect(url_for("web.company_detail", company_id=company.id))
    job = start_external_connector_job(company, source_codes)
    return redirect(url_for("web.job", job_id=job.id))


@web_bp.post("/companies/<company_id>/enrich-rfb")
def enrich_rfb(company_id):
    company = db.get_or_404(Company, company_id)
    job = start_local_rfb_enrichment(company)
    return redirect(url_for("web.job", job_id=job.id))

@web_bp.post("/emails/<email_id>/suppress")
def suppress(email_id):
    email = db.get_or_404(EmailContact, email_id)
    email.suppressed = True
    email.suppression_reason = (
        request.form.get("reason", "").strip() or "SUPRESSÃO MANUAL / OPTOUT"
    )[:500]
    db.session.commit()
    flash(f"O e-mail {email.email} foi suprimido.", "success")
    return redirect(request.referrer or url_for("web.companies"))

@web_bp.post("/emails/<email_id>/restore")
def restore_email(email_id):
    email = db.get_or_404(EmailContact, email_id)
    email.suppressed = False
    email.suppression_reason = None
    db.session.commit()
    flash(f"O e-mail {email.email} voltou a ficar ativo.", "success")
    return redirect(request.referrer or url_for("web.companies"))

EXPORT_HEADERS = [
    "cnpj", "razao_social", "nome_fantasia", "situacao_cadastral",
    "data_inicio_atividade", "natureza_juridica", "porte_receita",
    "capital_social", "cnae", "setor", "uf", "municipio", "dominio", "site",
    "email", "tipo_email", "mx_valido", "confianca_email", "fonte_email",
    "provedor_recebimento", "provedor_transacional_provavel",
    "confianca_provedor", "spf", "dkim", "dmarc", "politica_dmarc",
    "maturidade_transacional", "score_maturidade_transacional",
    "volume_mensal_min", "volume_mensal_max", "confianca_volume",
    "funcionalidades_transacionais", "tecnologias_detectadas",
    "fontes_tecnologicas", "tranco_rank", "visitas_mensais_estimadas",
    "pageviews_mensais_estimadas", "funcionarios_estimados", "ultima_coleta",
]

def export_rows():
    for company in Company.query.order_by(Company.corporate_name).all():
        profile = company.profile
        features = "; ".join(sorted({item.label for item in company.transactional_features}))
        technologies = "; ".join(sorted({
            item.technology for item in company.technology_evidence
        } | set(company.technologies or [])))
        technology_sources = "; ".join(sorted({
            item.source_code for item in company.technology_evidence
        }))
        metric_values = {}
        for metric in sorted(
            company.domain_metrics,
            key=lambda item: item.collected_at or company.created_at,
            reverse=True,
        ):
            metric_values.setdefault(metric.metric_code, metric.numeric_value)
        emails = company.active_emails or [None]
        for email in emails:
            yield [
                company.cnpj, company.corporate_name, company.trade_name,
                profile.registration_status if profile else None,
                profile.activity_start_date.isoformat() if profile and profile.activity_start_date else None,
                profile.legal_nature_description if profile else None,
                profile.legal_size if profile else None,
                profile.share_capital if profile else None,
                company.main_cnae, company.macro_sector, company.uf, company.municipality,
                company.domain, company.website_url,
                email.email if email else None,
                email.contact_type if email else None,
                email.mx_valid if email else None,
                email.display_confidence if email else None,
                email.source_type if email else None,
                profile.receiving_provider if profile else None,
                profile.primary_email_provider if profile else None,
                profile.provider_confidence if profile else None,
                profile.has_spf if profile else None,
                profile.has_dkim if profile else None,
                profile.has_dmarc if profile else None,
                profile.dmarc_policy if profile else None,
                profile.transactional_maturity_level if profile else None,
                profile.transactional_maturity_score if profile else None,
                profile.estimated_volume_min if profile else None,
                profile.estimated_volume_max if profile else None,
                profile.volume_confidence if profile else None,
                features,
                technologies,
                technology_sources,
                metric_values.get("TRANCO_RANK"),
                metric_values.get("MONTHLY_VISITS"),
                metric_values.get("MONTHLY_PAGEVIEWS"),
                metric_values.get("EMPLOYEE_COUNT"),
                company.last_collected_at.isoformat() if company.last_collected_at else None,
            ]

@web_bp.get("/export/<kind>")
def export(kind):
    folder = Path(current_app.config["EXPORT_DIR"])
    folder.mkdir(parents=True, exist_ok=True)
    if kind == "csv":
        path = folder / "inteligencia_email_transacional.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(EXPORT_HEADERS)
            writer.writerows(export_rows())
    elif kind == "xlsx":
        path = folder / "inteligencia_email_transacional.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Empresas"
        sheet.append(EXPORT_HEADERS)
        for row in export_rows():
            sheet.append(row)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        workbook.save(path)
    else:
        flash("Formato inválido.", "danger")
        return redirect(url_for("web.dashboard"))
    return send_file(path, as_attachment=True)

@api_bp.get("/health")
def health():
    return jsonify({"status": "ok", "version": current_app.config["PIPELINE_VERSION"]})

@api_bp.get("/dashboard")
def api_dashboard():
    return jsonify(dashboard_metrics())

@api_bp.get("/jobs/<job_id>")
def api_job(job_id):
    item = db.get_or_404(CollectionJob, job_id)
    return jsonify({
        "id": item.id, "status": item.status, "job_type": item.job_type,
        "total_examined": item.total_examined,
        "companies_created": item.companies_created,
        "companies_updated": item.companies_updated,
        "emails_found": item.emails_found,
        "progress_message": item.progress_message,
        "errors": item.errors,
        "result_company_id": item.result_company_id,
        "parameters": item.parameters,
    })

@api_bp.get("/sources")
def api_sources():
    return jsonify({
        "items": [
            {
                "code": item.code,
                "name": item.name,
                "category": item.category,
                "access_mode": item.access_mode,
                "commercial": item.commercial,
                "status": item.last_status,
                "last_run_at": item.last_run_at.isoformat() if item.last_run_at else None,
            }
            for item in DataSource.query.order_by(DataSource.name).all()
        ]
    })


@api_bp.get("/companies/<company_id>/intelligence")
def api_company_intelligence(company_id):
    company = db.get_or_404(Company, company_id)
    return jsonify(company.as_dict())
