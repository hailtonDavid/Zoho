from datetime import date
from app import create_app
from app.extensions import db
from app.models import Company
from app.services.classification import classify_company, maturity_level

class TestConfig:
    TESTING = True
    SECRET_KEY = "test"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    UPLOAD_FOLDER = "/tmp/zeptomail-test/uploads"
    EXPORT_FOLDER = "/tmp/zeptomail-test/exports"
    PIPELINE_VERSION = "test"
    QDRANT_URL = ""
    QDRANT_API_KEY = ""
    QDRANT_COLLECTION = "test"

def test_classification_and_maturity():
    app = create_app(TestConfig)
    with app.app_context():
        company = Company(
            cnpj="18400455000160",
            cnpj_valido=True,
            razao_social="PLATAFORMA SOFTWARE LTDA",
            descricao_cnae="DESENVOLVIMENTO DE SOFTWARE",
            tecnologias_detectadas=["AWS", "REACT", "DOCKER", "API"],
            vagas_tecnologia=10,
            presenca_redes_sociais=["LinkedIn", "Instagram"],
            volume_reclamacoes_ra=150,
            contratos_gov=4,
            data_inicio_atividade=date(2018, 1, 1),
            porte="ME",
        )
        classify_company(company)
        assert company.setor_macro == "SAAS"
        assert company.porte_estimado == "PEQUENA"
        assert company.maturidade_score > 0
        assert company.maturidade_digital in {"MEDIA", "ALTA", "MUITO_ALTA"}

def test_maturity_ranges():
    assert maturity_level(0) == "BAIXA"
    assert maturity_level(26) == "MEDIA"
    assert maturity_level(60) == "ALTA"
    assert maturity_level(90) == "MUITO_ALTA"
