from datetime import datetime
import dns.exception
import dns.resolver
from ..extensions import db
from ..models import DNSRecord, ProviderEvidence
from ..services.email_tools import normalize_domain

PROVIDER_SIGNATURES = {
    "Amazon SES": ["amazonses.com", "dkim.amazonses.com", "feedback-smtp"],
    "SendGrid": ["sendgrid.net", "mx.sendgrid.net"],
    "Mailgun": ["mailgun.org", "mailgun.com"],
    "Postmark": ["mtasv.net", "pm.mtasv.net", "postmarkapp.com"],
    "ZeptoMail": ["zeptomail.com", "zeptomail.net", "zcsend.net"],
    "Microsoft 365": ["protection.outlook.com", "spf.protection.outlook.com", "onmicrosoft.com"],
    "Google Workspace": ["aspmx.l.google.com", "_spf.google.com", "googlemail.com"],
    "Zoho Mail": ["zoho.com", "zoho.eu", "zoho.in"],
    "Mailchimp/Mandrill": ["mandrillapp.com", "servers.mcsv.net", "mailchimp.com"],
    "Brevo": ["sendinblue.com", "brevo.com"],
    "SparkPost": ["sparkpostmail.com", "sparkpost.com"],
}

DKIM_SELECTORS = [
    "default", "google", "selector1", "selector2", "s1", "s2", "k1", "k2",
    "pm", "mail", "smtp", "zoho", "zmail", "zeptomail", "mandrill",
    "sendgrid", "ses", "dkim",
]
SERVICE_HOSTS = [
    ("mail", "MAIL"), ("email", "MAIL"), ("em", "MAIL"), ("smtp", "MAIL"),
    ("bounce", "BOUNCE"), ("return", "RETURN_PATH"), ("mta", "RETURN_PATH"),
    ("transactional", "MAIL"), ("notify", "MAIL"), ("notifications", "MAIL"),
    ("mg", "MAIL"), ("pm", "MAIL"), ("sg", "MAIL"),
]

def provider_hint(value):
    low = str(value or "").lower()
    for provider, signatures in PROVIDER_SIGNATURES.items():
        if any(signature in low for signature in signatures):
            return provider
    return None

class DNSIntelligenceCollector:
    def __init__(self, timeout=5, lifetime=8):
        self.resolver = dns.resolver.Resolver()
        self.resolver.timeout = timeout
        self.resolver.lifetime = lifetime

    def _resolve(self, host, record_type):
        try:
            answers = self.resolver.resolve(host, record_type)
            values = []
            for answer in answers:
                if record_type == "TXT":
                    if hasattr(answer, "strings"):
                        value = b"".join(answer.strings).decode("utf-8", errors="replace")
                    else:
                        value = str(answer).strip('"')
                elif record_type == "MX":
                    value = f"{answer.preference} {str(answer.exchange).rstrip('.')}"
                else:
                    value = str(answer).rstrip(".")
                values.append(value)
            return values
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers, dns.exception.Timeout):
            return []
        except Exception:
            return []

    def collect(self, company):
        domain = normalize_domain(company.domain or company.website_url)
        if not domain:
            return {"records": 0, "evidence": 0}

        DNSRecord.query.filter_by(company_id=company.id).delete(synchronize_session=False)
        ProviderEvidence.query.filter(
            ProviderEvidence.company_id == company.id,
            ProviderEvidence.evidence_type.like("DNS_%"),
        ).delete(synchronize_session=False)

        records = []
        evidences = []

        def add(record_type, host, value, purpose):
            hint = provider_hint(value)
            record = DNSRecord(
                company=company, record_type=record_type, hostname=host,
                value=value, purpose=purpose, provider_hint=hint,
            )
            db.session.add(record)
            records.append(record)
            if hint:
                if purpose == "MX":
                    channel, score = "RECEIVING", 65
                elif purpose == "DKIM":
                    channel, score = "TRANSACTIONAL", 85
                elif purpose in {"SPF", "RETURN_PATH", "BOUNCE"}:
                    channel, score = "TRANSACTIONAL", 70 if purpose == "SPF" else 80
                else:
                    channel, score = "TRANSACTIONAL", 55
                evidence = ProviderEvidence(
                    company=company, provider=hint, channel=channel,
                    evidence_type=f"DNS_{purpose}", evidence_value=value,
                    source=host, score=score,
                )
                db.session.add(evidence)
                evidences.append(evidence)

        for value in self._resolve(domain, "MX"):
            add("MX", domain, value, "MX")
        for value in self._resolve(domain, "TXT"):
            purpose = "SPF" if "v=spf1" in value.lower() else "TXT"
            add("TXT", domain, value, purpose)
        for value in self._resolve(f"_dmarc.{domain}", "TXT"):
            add("TXT", f"_dmarc.{domain}", value, "DMARC")

        for selector in DKIM_SELECTORS:
            host = f"{selector}._domainkey.{domain}"
            for value in self._resolve(host, "CNAME"):
                add("CNAME", host, value, "DKIM")
            for value in self._resolve(host, "TXT"):
                if "v=dkim1" in value.lower() or "p=" in value.lower():
                    add("TXT", host, value, "DKIM")

        for prefix, purpose in SERVICE_HOSTS:
            host = f"{prefix}.{domain}"
            for value in self._resolve(host, "CNAME"):
                add("CNAME", host, value, purpose)
            for value in self._resolve(host, "MX"):
                add("MX", host, value, purpose)

        profile = company.ensure_profile()
        profile.dns_last_checked = datetime.utcnow()
        db.session.flush()
        return {"records": len(records), "evidence": len(evidences)}
