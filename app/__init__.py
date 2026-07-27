from pathlib import Path
from flask import Flask
from config import Config
from .extensions import db

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    for key in ("INSTANCE_DIR", "DOWNLOAD_DIR", "EXPORT_DIR"):
        Path(app.config[key]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)

    @app.template_filter("brl")
    def brl(value):
        if value is None:
            return "—"
        formatted = f"{float(value):,.2f}"
        return "R$ " + formatted.replace(",", "X").replace(".", ",").replace("X", ".")

    from .routes import web_bp, api_bp
    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp, url_prefix="/api")

    with app.app_context():
        db.create_all()
        from .services.source_catalog import seed_source_catalog
        seed_source_catalog()
        from .models import Company, CompanyProfile, EmailContact
        changed = EmailContact.query.filter(EmailContact.confidence > 85).update(
            {EmailContact.confidence: 85}, synchronize_session=False
        )
        missing_query = (
            Company.query.outerjoin(CompanyProfile)
            .filter(CompanyProfile.company_id.is_(None))
        )
        missing_count = 0
        for company in missing_query.yield_per(500):
            company.ensure_profile()
            missing_count += 1
            if missing_count % 500 == 0:
                db.session.flush()
        if changed or missing_count:
            db.session.commit()

    return app
