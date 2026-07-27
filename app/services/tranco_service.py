from datetime import datetime
from flask import current_app
from ..extensions import db
from ..models import Company, DomainMetric
from ..connectors import TrancoConnector
from .email_tools import normalize_domain
from .source_catalog import mark_source_result

def sync_tranco(job, scan_limit=1_000_000, import_br=False, import_limit=1000):
    connector = TrancoConnector(
        current_app.config["DOWNLOAD_DIR"],
        current_app.config["TRANCO_DOWNLOAD_TIMEOUT"],
    )
    path, list_id = connector.download_latest()
    existing = {
        normalize_domain(company.domain): company
        for company in Company.query.filter(Company.domain.isnot(None)).all()
        if normalize_domain(company.domain)
    }

    matched = created = 0
    for rank, domain in connector.rows(path):
        if rank > scan_limit:
            break
        job.total_examined = rank
        company = existing.get(domain)
        is_new = False
        if not company and import_br and domain.endswith(".br") and created < import_limit:
            is_new = True
            company = Company(
                domain=domain,
                website_url=f"https://{domain}",
                corporate_name=domain.upper(),
                primary_source="TRANCO",
            )
            db.session.add(company)
            db.session.flush()
            company.ensure_profile()
            existing[domain] = company
            created += 1
            job.companies_created += 1

        if company:
            DomainMetric.query.filter_by(
                company_id=company.id,
                metric_code="TRANCO_RANK",
                source_code="TRANCO",
            ).delete(synchronize_session=False)
            db.session.add(DomainMetric(
                company=company,
                metric_code="TRANCO_RANK",
                numeric_value=rank,
                source_code="TRANCO",
                reference_date=list_id,
                confidence=95,
            ))
            matched += 1
            if not is_new:
                job.companies_updated += 1

        if rank % 10000 == 0:
            job.progress_message = (
                f"Tranco: {rank:,} domínios examinados; "
                f"{matched} empresas correspondentes; {created} leads .br criados."
            )
            db.session.commit()

    params = dict(job.parameters or {})
    params.update({
        "tranco_list_id": list_id,
        "download_path": str(path),
        "matched_companies": matched,
        "imported_br_domains": created,
    })
    job.parameters = params
    job.progress_message = (
        f"Tranco concluído: {matched} empresas ranqueadas e "
        f"{created} novos domínios .br adicionados."
    )
    mark_source_result("TRANCO", "ATIVO")
    db.session.commit()
    return {"matched": matched, "created": created, "list_id": list_id}
