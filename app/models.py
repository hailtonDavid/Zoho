from datetime import datetime
import uuid
from .extensions import db

def uid():
    return str(uuid.uuid4())

class Company(db.Model):
    __tablename__ = "companies"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    cnpj = db.Column(db.String(14), unique=True, index=True)
    cnpj_valid = db.Column(db.Boolean, default=False, nullable=False)
    corporate_name = db.Column(db.String(255), index=True)
    trade_name = db.Column(db.String(255))
    main_cnae = db.Column(db.String(7), index=True)
    uf = db.Column(db.String(2), index=True)
    municipality = db.Column(db.String(160))
    domain = db.Column(db.String(255), index=True)
    website_url = db.Column(db.String(500))
    website_title = db.Column(db.String(500))
    website_description = db.Column(db.Text)
    macro_sector = db.Column(db.String(50), index=True)
    digital_maturity = db.Column(db.String(30))
    digital_maturity_score = db.Column(db.Float)
    technologies = db.Column(db.JSON, default=list)
    social_networks = db.Column(db.JSON, default=list)
    primary_source = db.Column(db.String(100))
    last_collected_at = db.Column(db.DateTime)
    collection_reference = db.Column(db.String(500))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    emails = db.relationship(
        "EmailContact", back_populates="company",
        cascade="all, delete-orphan", lazy="selectin"
    )
    profile = db.relationship(
        "CompanyProfile", back_populates="company",
        cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )
    dns_records = db.relationship(
        "DNSRecord", back_populates="company",
        cascade="all, delete-orphan", lazy="selectin"
    )
    provider_evidence = db.relationship(
        "ProviderEvidence", back_populates="company",
        cascade="all, delete-orphan", lazy="selectin"
    )
    transactional_features = db.relationship(
        "TransactionalFeature", back_populates="company",
        cascade="all, delete-orphan", lazy="selectin"
    )
    public_documents = db.relationship(
        "PublicDocumentEvidence", back_populates="company",
        cascade="all, delete-orphan", lazy="selectin"
    )
    technology_evidence = db.relationship(
        "TechnologyEvidence", back_populates="company",
        cascade="all, delete-orphan", lazy="selectin"
    )
    domain_metrics = db.relationship(
        "DomainMetric", back_populates="company",
        cascade="all, delete-orphan", lazy="selectin"
    )
    connector_runs = db.relationship(
        "ConnectorRun", back_populates="company",
        cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def display_name(self):
        return self.corporate_name or self.trade_name or self.domain or "EMPRESA SEM NOME"

    @property
    def active_emails(self):
        return [item for item in self.emails if not item.suppressed]

    @property
    def suppressed_emails(self):
        return [item for item in self.emails if item.suppressed]

    def ensure_profile(self):
        if not self.profile:
            self.profile = CompanyProfile(company=self)
        return self.profile

    def as_dict(self):
        data = {column.name: getattr(self, column.name) for column in self.__table__.columns}
        for key, value in list(data.items()):
            if hasattr(value, "isoformat"):
                data[key] = value.isoformat()
        data["emails"] = [item.as_dict() for item in self.emails]
        data["profile"] = self.profile.as_dict() if self.profile else None
        data["technology_evidence"] = [
            {
                "technology": item.technology,
                "category": item.category,
                "source_code": item.source_code,
                "confidence": item.confidence,
                "source_url": item.source_url,
            }
            for item in self.technology_evidence
        ]
        data["domain_metrics"] = [
            {
                "metric_code": item.metric_code,
                "numeric_value": item.numeric_value,
                "text_value": item.text_value,
                "source_code": item.source_code,
                "reference_date": item.reference_date,
                "confidence": item.confidence,
            }
            for item in self.domain_metrics
        ]
        return data

class EmailContact(db.Model):
    __tablename__ = "email_contacts"
    __table_args__ = (
        db.UniqueConstraint("company_id", "email", name="uq_company_email"),
    )

    id = db.Column(db.String(36), primary_key=True, default=uid)
    company_id = db.Column(db.String(36), db.ForeignKey("companies.id"), nullable=False, index=True)
    email = db.Column(db.String(320), nullable=False, index=True)
    domain = db.Column(db.String(255), nullable=False, index=True)
    contact_type = db.Column(db.String(30), nullable=False)
    generic_role = db.Column(db.Boolean, default=False, nullable=False)
    consumer_provider = db.Column(db.Boolean, default=False, nullable=False)
    syntax_valid = db.Column(db.Boolean, default=False, nullable=False)
    mx_valid = db.Column(db.Boolean, default=False, nullable=False)
    confidence = db.Column(db.Float, default=0, nullable=False)
    source_type = db.Column(db.String(50), nullable=False)
    source_url = db.Column(db.String(1000))
    source_page_title = db.Column(db.String(500))
    first_seen_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    suppressed = db.Column(db.Boolean, default=False, nullable=False)
    suppression_reason = db.Column(db.String(500))

    company = db.relationship("Company", back_populates="emails")

    @property
    def display_confidence(self):
        return min(float(self.confidence or 0), 85.0)

    @property
    def confidence_label(self):
        value = self.display_confidence
        if value >= 75:
            return "ALTA"
        if value >= 55:
            return "MÉDIA"
        return "BAIXA"

    @property
    def confidence_badge(self):
        return {"ALTA": "success", "MÉDIA": "warning"}.get(self.confidence_label, "secondary")

    @property
    def contact_type_label(self):
        return {
            "CORPORATIVO_GENERICO": "Corporativo genérico",
            "CORPORATIVO_NOMINAL": "Corporativo nominal",
            "PROVEDOR_PESSOAL": "Provedor pessoal",
        }.get(self.contact_type, self.contact_type or "Não classificado")

    def as_dict(self):
        data = {column.name: getattr(self, column.name) for column in self.__table__.columns}
        for key, value in list(data.items()):
            if hasattr(value, "isoformat"):
                data[key] = value.isoformat()
        data["display_confidence"] = self.display_confidence
        data["confidence_label"] = self.confidence_label
        return data

class CompanyProfile(db.Model):
    __tablename__ = "company_profiles"

    company_id = db.Column(db.String(36), db.ForeignKey("companies.id"), primary_key=True)

    legal_nature_code = db.Column(db.String(10))
    legal_nature_description = db.Column(db.String(255))
    legal_size = db.Column(db.String(80))
    share_capital = db.Column(db.Float)
    registration_status = db.Column(db.String(80))
    registration_status_code = db.Column(db.String(10))
    status_reason = db.Column(db.String(255))
    activity_start_date = db.Column(db.Date)

    street_type = db.Column(db.String(50))
    street = db.Column(db.String(255))
    number = db.Column(db.String(50))
    complement = db.Column(db.String(255))
    district = db.Column(db.String(160))
    postal_code = db.Column(db.String(12))
    municipality_code = db.Column(db.String(10))
    secondary_cnaes = db.Column(db.JSON, default=list)
    phone_1 = db.Column(db.String(40))
    phone_2 = db.Column(db.String(40))
    rfb_email = db.Column(db.String(320))
    simples_option = db.Column(db.String(20))
    mei_option = db.Column(db.String(20))

    rfb_reference = db.Column(db.String(20))
    rfb_source_url = db.Column(db.String(1000))
    rfb_last_sync = db.Column(db.DateTime)
    rfb_match_status = db.Column(db.String(40))
    rfb_match_method = db.Column(db.String(40))
    rfb_match_confidence = db.Column(db.Float)
    rfb_match_candidates = db.Column(db.JSON, default=list)

    receiving_provider = db.Column(db.String(80))
    primary_email_provider = db.Column(db.String(80))
    provider_confidence = db.Column(db.Float)

    has_spf = db.Column(db.Boolean, default=False)
    has_dmarc = db.Column(db.Boolean, default=False)
    has_dkim = db.Column(db.Boolean, default=False)
    dmarc_policy = db.Column(db.String(30))
    dns_last_checked = db.Column(db.DateTime)

    transactional_maturity_score = db.Column(db.Float)
    transactional_maturity_level = db.Column(db.String(30))
    estimated_volume_min = db.Column(db.BigInteger)
    estimated_volume_max = db.Column(db.BigInteger)
    volume_confidence = db.Column(db.String(30))
    volume_method = db.Column(db.String(500))

    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    company = db.relationship("Company", back_populates="profile")

    @property
    def formatted_volume(self):
        if self.estimated_volume_min is None or self.estimated_volume_max is None:
            return "Não estimado"
        def fmt(value):
            if value >= 1_000_000:
                return f"{value / 1_000_000:.1f} mi"
            if value >= 1_000:
                return f"{value / 1_000:.0f} mil"
            return str(value)
        return f"{fmt(self.estimated_volume_min)} a {fmt(self.estimated_volume_max)}/mês"

    def as_dict(self):
        data = {column.name: getattr(self, column.name) for column in self.__table__.columns}
        for key, value in list(data.items()):
            if hasattr(value, "isoformat"):
                data[key] = value.isoformat()
        return data

class DNSRecord(db.Model):
    __tablename__ = "dns_records"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    company_id = db.Column(db.String(36), db.ForeignKey("companies.id"), nullable=False, index=True)
    record_type = db.Column(db.String(12), nullable=False)
    hostname = db.Column(db.String(255), nullable=False)
    value = db.Column(db.Text, nullable=False)
    purpose = db.Column(db.String(50))
    provider_hint = db.Column(db.String(80))
    collected_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company", back_populates="dns_records")

class ProviderEvidence(db.Model):
    __tablename__ = "provider_evidence"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    company_id = db.Column(db.String(36), db.ForeignKey("companies.id"), nullable=False, index=True)
    provider = db.Column(db.String(80), nullable=False, index=True)
    channel = db.Column(db.String(30), nullable=False, default="TRANSACTIONAL")
    evidence_type = db.Column(db.String(50), nullable=False)
    evidence_value = db.Column(db.Text, nullable=False)
    source = db.Column(db.String(1000))
    score = db.Column(db.Float, nullable=False, default=0)
    collected_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company", back_populates="provider_evidence")

class TransactionalFeature(db.Model):
    __tablename__ = "transactional_features"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    company_id = db.Column(db.String(36), db.ForeignKey("companies.id"), nullable=False, index=True)
    feature_code = db.Column(db.String(60), nullable=False, index=True)
    label = db.Column(db.String(160), nullable=False)
    evidence_url = db.Column(db.String(1000))
    evidence_text = db.Column(db.Text)
    confidence = db.Column(db.Float, default=0)
    detection_method = db.Column(db.String(50), default="PUBLIC_PAGE")
    collected_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company", back_populates="transactional_features")

class PublicDocumentEvidence(db.Model):
    __tablename__ = "public_document_evidence"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    company_id = db.Column(db.String(36), db.ForeignKey("companies.id"), nullable=False, index=True)
    document_type = db.Column(db.String(60), nullable=False)
    title = db.Column(db.String(500))
    url = db.Column(db.String(1000), nullable=False)
    evidence_text = db.Column(db.Text)
    provider_mention = db.Column(db.String(80))
    collected_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company", back_populates="public_documents")

class RFBCompanyIndex(db.Model):
    __tablename__ = "rfb_company_index"

    cnpj = db.Column(db.String(14), primary_key=True)
    cnpj_root = db.Column(db.String(8), nullable=False, index=True)
    corporate_name = db.Column(db.String(255), index=True)
    trade_name = db.Column(db.String(255), index=True)
    normalized_name = db.Column(db.String(255), index=True)
    normalized_trade_name = db.Column(db.String(255), index=True)

    main_cnae = db.Column(db.String(7), index=True)
    cnae_description = db.Column(db.String(500))
    secondary_cnaes = db.Column(db.JSON, default=list)
    registration_status_code = db.Column(db.String(10))
    registration_status = db.Column(db.String(80))
    status_reason = db.Column(db.String(255))
    activity_start_date = db.Column(db.Date)

    legal_nature_code = db.Column(db.String(10))
    legal_nature_description = db.Column(db.String(255))
    legal_size = db.Column(db.String(80))
    share_capital = db.Column(db.Float)

    street_type = db.Column(db.String(50))
    street = db.Column(db.String(255))
    number = db.Column(db.String(50))
    complement = db.Column(db.String(255))
    district = db.Column(db.String(160))
    postal_code = db.Column(db.String(12))
    uf = db.Column(db.String(2), index=True)
    municipality_code = db.Column(db.String(10))
    municipality = db.Column(db.String(160))
    phone_1 = db.Column(db.String(40))
    phone_2 = db.Column(db.String(40))
    email = db.Column(db.String(320))
    email_domain = db.Column(db.String(255), index=True)

    simples_option = db.Column(db.String(20))
    mei_option = db.Column(db.String(20))
    reference = db.Column(db.String(20), nullable=False, index=True)
    source_file = db.Column(db.String(255))
    indexed_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

class RFBSync(db.Model):
    __tablename__ = "rfb_syncs"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    reference = db.Column(db.String(20), nullable=False, index=True)
    status = db.Column(db.String(30), nullable=False, default="RUNNING")
    filters = db.Column(db.JSON, default=dict)
    indexed_count = db.Column(db.Integer, default=0)
    source_url = db.Column(db.String(1000))
    started_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    finished_at = db.Column(db.DateTime)

class CollectionJob(db.Model):
    __tablename__ = "collection_jobs"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    job_type = db.Column(db.String(50), nullable=False)
    status = db.Column(db.String(30), default="QUEUED", nullable=False)
    parameters = db.Column(db.JSON, default=dict)
    total_examined = db.Column(db.Integer, default=0)
    companies_created = db.Column(db.Integer, default=0)
    companies_updated = db.Column(db.Integer, default=0)
    emails_found = db.Column(db.Integer, default=0)
    progress_message = db.Column(db.String(500))
    errors = db.Column(db.JSON, default=list)
    started_at = db.Column(db.DateTime)
    finished_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    @property
    def result_company_id(self):
        return (self.parameters or {}).get("result_company_id")

    @property
    def pages_visited(self):
        return (self.parameters or {}).get("pages_visited", [])


class DataSource(db.Model):
    __tablename__ = "data_sources"

    code = db.Column(db.String(50), primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    access_mode = db.Column(db.String(40), nullable=False)
    commercial = db.Column(db.Boolean, default=False, nullable=False)
    enabled = db.Column(db.Boolean, default=True, nullable=False)
    credential_env = db.Column(db.String(100))
    documentation_url = db.Column(db.String(1000))
    terms_url = db.Column(db.String(1000))
    description = db.Column(db.Text)
    last_status = db.Column(db.String(40))
    last_error = db.Column(db.Text)
    last_run_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow,
        onupdate=datetime.utcnow, nullable=False
    )

    @property
    def status_badge(self):
        return {
            "PRONTO": "success",
            "ATIVO": "success",
            "CHAVE_AUSENTE": "warning",
            "NÃO_IMPLEMENTADO": "secondary",
            "ERRO": "danger",
            "DESATIVADO": "secondary",
        }.get(self.last_status, "info")


class ConnectorRun(db.Model):
    __tablename__ = "connector_runs"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    source_code = db.Column(
        db.String(50), db.ForeignKey("data_sources.code"),
        nullable=False, index=True
    )
    company_id = db.Column(
        db.String(36), db.ForeignKey("companies.id"),
        nullable=True, index=True
    )
    status = db.Column(db.String(30), nullable=False, default="RUNNING")
    parameters = db.Column(db.JSON, default=dict)
    records_received = db.Column(db.Integer, default=0)
    evidences_created = db.Column(db.Integer, default=0)
    error = db.Column(db.Text)
    started_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    finished_at = db.Column(db.DateTime)

    company = db.relationship("Company", back_populates="connector_runs")
    source_catalog = db.relationship("DataSource")


class TechnologyEvidence(db.Model):
    __tablename__ = "technology_evidence"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    company_id = db.Column(
        db.String(36), db.ForeignKey("companies.id"),
        nullable=False, index=True
    )
    technology = db.Column(db.String(160), nullable=False, index=True)
    category = db.Column(db.String(120))
    evidence_type = db.Column(db.String(60), nullable=False)
    evidence_value = db.Column(db.Text)
    source_code = db.Column(db.String(50), nullable=False, index=True)
    source_url = db.Column(db.String(1000))
    confidence = db.Column(db.Float, default=0)
    collected_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company", back_populates="technology_evidence")


class DomainMetric(db.Model):
    __tablename__ = "domain_metrics"

    id = db.Column(db.String(36), primary_key=True, default=uid)
    company_id = db.Column(
        db.String(36), db.ForeignKey("companies.id"),
        nullable=False, index=True
    )
    metric_code = db.Column(db.String(80), nullable=False, index=True)
    numeric_value = db.Column(db.Float)
    text_value = db.Column(db.String(500))
    source_code = db.Column(db.String(50), nullable=False, index=True)
    reference_date = db.Column(db.String(30))
    confidence = db.Column(db.Float, default=0)
    collected_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company", back_populates="domain_metrics")
