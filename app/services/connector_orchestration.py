import csv
from datetime import datetime
from pathlib import Path
from flask import current_app
from ..extensions import db
from ..models import (
    Company, ConnectorRun, DataSource, DomainMetric, TechnologyEvidence,
    ProviderEvidence,
)
from ..connectors import (
    BuiltWithConnector, WappalyzerConnector,
    StoreLeadsConnector, SimilarwebConnector, DNSlyticsConnector
)
from .email_tools import normalize_domain
from .source_catalog import mark_source_result


EMAIL_PROVIDER_ALIASES = {
    "AMAZON SES": "Amazon SES",
    "AWS SES": "Amazon SES",
    "SENDGRID": "SendGrid",
    "TWILIO SENDGRID": "SendGrid",
    "MAILGUN": "Mailgun",
    "POSTMARK": "Postmark",
    "ZEPTOMAIL": "ZeptoMail",
    "ZOHO ZEPTOMAIL": "ZeptoMail",
    "MANDRILL": "Mailchimp Transactional",
    "MAILCHIMP TRANSACTIONAL": "Mailchimp Transactional",
    "SPARKPOST": "SparkPost",
    "BREVO": "Brevo",
    "SENDINBLUE": "Brevo",
    "MAILJET": "Mailjet",
    "SMTP2GO": "SMTP2GO",
    "ELASTIC EMAIL": "Elastic Email",
    "CUSTOMER.IO": "Customer.io",
    "BRAZE": "Braze",
    "ITERABLE": "Iterable",
    "ORACLE RESPONSYS": "Oracle Responsys",
    "SALESFORCE MARKETING CLOUD": "Salesforce Marketing Cloud",
}

def provider_from_technology(name):
    normalized = str(name or "").strip().upper()
    for alias, provider in EMAIL_PROVIDER_ALIASES.items():
        if alias in normalized:
            return provider
    return None

CONNECTOR_CLASSES = {
    "BUILTWITH": BuiltWithConnector,
    "WAPPALYZER": WappalyzerConnector,
    "STORELEADS": StoreLeadsConnector,
    "SIMILARWEB": SimilarwebConnector,
    "DNSLYTICS": DNSlyticsConnector,
}

KEY_CONFIG = {
    "BUILTWITH": "BUILTWITH_API_KEY",
    "WAPPALYZER": "WAPPALYZER_API_KEY",
    "STORELEADS": "STORELEADS_API_KEY",
    "SIMILARWEB": "SIMILARWEB_API_KEY",
    "DNSLYTICS": "DNSLYTICS_API_KEY",
}

def upsert_metric(company, source_code, item):
    metric = DomainMetric.query.filter_by(
        company_id=company.id,
        metric_code=item["metric_code"],
        source_code=source_code,
        reference_date=item.get("reference_date"),
    ).first()
    if not metric:
        metric = DomainMetric(
            company=company,
            metric_code=item["metric_code"],
            source_code=source_code,
            reference_date=item.get("reference_date"),
        )
        db.session.add(metric)
    metric.numeric_value = item.get("numeric_value")
    metric.text_value = item.get("text_value")
    metric.confidence = item.get("confidence", 0)
    metric.collected_at = datetime.utcnow()
    return metric

def store_connector_result(company, result):
    TechnologyEvidence.query.filter_by(
        company_id=company.id, source_code=result.source_code
    ).delete(synchronize_session=False)
    ProviderEvidence.query.filter(
        ProviderEvidence.company_id == company.id,
        ProviderEvidence.evidence_type == f"EXTERNAL_API_{result.source_code}",
    ).delete(synchronize_session=False)

    evidence_count = 0
    merged_technologies = set(company.technologies or [])
    for item in result.technologies:
        technology = str(item.get("technology") or "").strip()
        if not technology:
            continue
        db.session.add(TechnologyEvidence(
            company=company,
            technology=technology,
            category=item.get("category"),
            evidence_type="OFFICIAL_API",
            evidence_value=item.get("evidence_value"),
            source_code=result.source_code,
            source_url=item.get("source_url"),
            confidence=item.get("confidence", 0),
        ))
        merged_technologies.add(technology)
        provider = provider_from_technology(technology)
        if provider:
            db.session.add(ProviderEvidence(
                company=company,
                provider=provider,
                channel="TRANSACTIONAL",
                evidence_type=f"EXTERNAL_API_{result.source_code}",
                evidence_value=technology,
                source=item.get("source_url"),
                score=min(90, float(item.get("confidence", 0) or 0)),
            ))
            evidence_count += 1
        evidence_count += 1

    for item in result.metrics:
        upsert_metric(company, result.source_code, item)
        evidence_count += 1

    for item in result.provider_evidence:
        db.session.add(ProviderEvidence(
            company=company,
            provider=item["provider"],
            channel=item.get("channel", "TRANSACTIONAL"),
            evidence_type=f"EXTERNAL_API_{result.source_code}",
            evidence_value=item.get("evidence_value") or item["provider"],
            source=item.get("source_url"),
            score=float(item.get("score", 0) or 0),
        ))
        evidence_count += 1

    company.technologies = sorted(merged_technologies)
    company.last_collected_at = datetime.utcnow()
    return evidence_count

def execute_connector(company, source_code):
    source_code = source_code.upper()
    if source_code not in CONNECTOR_CLASSES:
        raise ValueError(f"Conector não implementado: {source_code}")
    if not company.domain:
        raise ValueError("A empresa não possui domínio para enriquecimento.")

    key_name = KEY_CONFIG[source_code]
    key_value = current_app.config.get(key_name, "")
    connector = CONNECTOR_CLASSES[source_code](key_value)

    run = ConnectorRun(
        company=company,
        source_code=source_code,
        status="RUNNING",
        parameters={"domain": company.domain},
    )
    db.session.add(run)
    db.session.commit()

    try:
        result = connector.lookup(company.domain)
        evidence_count = store_connector_result(company, result)
        run.status = "SUCCESS"
        run.records_received = (
            len(result.technologies) + len(result.metrics)
        )
        run.evidences_created = evidence_count
        run.finished_at = datetime.utcnow()
        mark_source_result(source_code, "ATIVO")
        db.session.commit()
        return run
    except Exception as exc:
        db.session.rollback()
        run = db.session.get(ConnectorRun, run.id)
        run.status = "FAILED"
        run.error = str(exc)
        run.finished_at = datetime.utcnow()
        mark_source_result(source_code, "ERRO", str(exc))
        db.session.commit()
        raise

def import_external_csv(path, default_source="EXTERNAL_IMPORT"):
    """
    Colunas aceitas:
    domain, company_name, source, technology, category, confidence,
    monthly_visits, monthly_pageviews, employee_count, tranco_rank
    """
    created = updated = evidence_count = 0
    with Path(path).open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            domain = normalize_domain(row.get("domain"))
            if not domain:
                continue
            company = Company.query.filter_by(domain=domain).first()
            if not company:
                company = Company(
                    domain=domain,
                    website_url=f"https://{domain}",
                    corporate_name=(row.get("company_name") or domain).strip().upper(),
                    primary_source=default_source,
                )
                db.session.add(company)
                db.session.flush()
                company.ensure_profile()
                created += 1
            else:
                updated += 1

            source = (row.get("source") or default_source).strip().upper()
            technology = (row.get("technology") or "").strip()
            if technology:
                db.session.add(TechnologyEvidence(
                    company=company,
                    technology=technology,
                    category=(row.get("category") or "").strip() or None,
                    evidence_type="LICENSED_EXPORT",
                    evidence_value=str(row)[:2000],
                    source_code=source,
                    confidence=float(row.get("confidence") or 80),
                ))
                company.technologies = sorted(
                    set((company.technologies or []) + [technology])
                )
                evidence_count += 1

            metric_columns = {
                "monthly_visits": "MONTHLY_VISITS",
                "monthly_pageviews": "MONTHLY_PAGEVIEWS",
                "employee_count": "EMPLOYEE_COUNT",
                "tranco_rank": "TRANCO_RANK",
            }
            for column, metric_code in metric_columns.items():
                value = row.get(column)
                if value in (None, ""):
                    continue
                try:
                    numeric = float(str(value).replace(",", "."))
                except ValueError:
                    continue
                upsert_metric(company, source, {
                    "metric_code": metric_code,
                    "numeric_value": numeric,
                    "confidence": float(row.get("confidence") or 80),
                    "reference_date": row.get("reference_date") or None,
                })
                evidence_count += 1

    db.session.commit()
    return {
        "companies_created": created,
        "companies_updated": updated,
        "evidences_created": evidence_count,
    }
