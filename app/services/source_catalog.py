import os
from datetime import datetime
from flask import current_app
from ..extensions import db
from ..models import DataSource

SOURCE_DEFINITIONS = [
    {
        "code": "RFB",
        "name": "Receita Federal — Dados Abertos do CNPJ",
        "category": "UNIVERSO_EMPRESARIAL",
        "access_mode": "OPEN_DATA",
        "commercial": False,
        "credential_env": None,
        "documentation_url": "https://www.gov.br/receitafederal/dados",
        "description": "Fonte mestre para CNPJ, razão social, CNAE, situação cadastral, porte e endereço.",
    },
    {
        "code": "BRAVE",
        "name": "Brave Search API",
        "category": "DESCOBERTA_DE_DOMINIO",
        "access_mode": "API",
        "commercial": True,
        "credential_env": "BRAVE_SEARCH_API_KEY",
        "documentation_url": "https://api-dashboard.search.brave.com/documentation",
        "description": "Descoberta do site corporativo por nome e CNPJ.",
    },
    {
        "code": "WEBSITE",
        "name": "Crawler de sites e documentação pública",
        "category": "EVIDENCIA_PUBLICA",
        "access_mode": "PUBLIC_WEB",
        "commercial": False,
        "credential_env": None,
        "description": "Analisa HTML, scripts, cabeçalhos, páginas de ajuda, documentação, login e checkout.",
    },
    {
        "code": "DNS",
        "name": "Inteligência DNS",
        "category": "INFRAESTRUTURA_DE_EMAIL",
        "access_mode": "PUBLIC_DNS",
        "commercial": False,
        "credential_env": None,
        "description": "Consulta MX, SPF, DKIM, DMARC, CNAME, bounce e return-path.",
    },
    {
        "code": "TRANCO",
        "name": "Tranco List",
        "category": "RELEVANCIA_DIGITAL",
        "access_mode": "OPEN_DATA",
        "commercial": False,
        "credential_env": None,
        "documentation_url": "https://tranco-list.eu/",
        "description": "Ranking diário de domínios para relevância digital e priorização de coleta.",
    },
    {
        "code": "BUILTWITH",
        "name": "BuiltWith Domain API",
        "category": "TECNOLOGIA_INSTALADA",
        "access_mode": "API",
        "commercial": True,
        "credential_env": "BUILTWITH_API_KEY",
        "documentation_url": "https://api.builtwith.com/domain-api",
        "description": "Tecnologias atuais e históricas de um domínio.",
    },
    {
        "code": "WAPPALYZER",
        "name": "Wappalyzer Technology Lookup",
        "category": "TECNOLOGIA_INSTALADA",
        "access_mode": "API",
        "commercial": True,
        "credential_env": "WAPPALYZER_API_KEY",
        "documentation_url": "https://www.wappalyzer.com/docs/api/v2/lookup/",
        "description": "Tecnologias, metadados e sinais empresariais de websites.",
    },
    {
        "code": "STORELEADS",
        "name": "Store Leads",
        "category": "ECOMMERCE",
        "access_mode": "API",
        "commercial": True,
        "credential_env": "STORELEADS_API_KEY",
        "documentation_url": "https://storeleads.app/api",
        "description": "Plataforma, apps, tráfego, vendas estimadas e informações de lojas virtuais.",
    },
    {
        "code": "SIMILARWEB",
        "name": "Similarweb",
        "category": "TRAFEGO_DIGITAL",
        "access_mode": "API",
        "commercial": True,
        "credential_env": "SIMILARWEB_API_KEY",
        "documentation_url": "https://developers.similarweb.com/",
        "description": "Pageviews e sinais de tráfego para estimativas de escala.",
    },
    {
        "code": "DNSLYTICS",
        "name": "DNSlytics",
        "category": "INTELIGENCIA_DNS",
        "access_mode": "API",
        "commercial": True,
        "credential_env": "DNSLYTICS_API_KEY",
        "documentation_url": "https://dnslytics.com/api/",
        "description": "Enriquecimento DNS e relações entre domínios.",
    },
    {
        "code": "PUBLICWWW",
        "name": "PublicWWW",
        "category": "BUSCA_DE_CODIGO",
        "access_mode": "API_ONLY",
        "commercial": True,
        "credential_env": "PUBLICWWW_API_KEY",
        "documentation_url": "https://publicwww.com/",
        "terms_url": "https://publicwww.com/terms.html",
        "description": "Busca de assinaturas tecnológicas. Automação somente pela API permitida.",
    },
    {
        "code": "MYIPMS",
        "name": "MyIP.ms",
        "category": "INFRAESTRUTURA_E_DOMINIOS",
        "access_mode": "LICENSED_OR_MANUAL",
        "commercial": True,
        "credential_env": None,
        "documentation_url": "https://myip.ms/",
        "description": "Hospedagem, IPs e relações entre domínios. Integração condicionada a acesso autorizado.",
    },
    {
        "code": "MILLIONVERIFIER",
        "name": "MillionVerifier",
        "category": "VALIDACAO_DE_DOMINIOS",
        "access_mode": "API",
        "commercial": True,
        "credential_env": "MILLIONVERIFIER_API_KEY",
        "documentation_url": "https://www.millionverifier.com/",
        "description": "Validação e enriquecimento de domínios/e-mails corporativos.",
    },
    {
        "code": "WHATCMS",
        "name": "WhatCMS",
        "category": "TECNOLOGIA_INSTALADA",
        "access_mode": "API",
        "commercial": True,
        "credential_env": "WHATCMS_API_KEY",
        "documentation_url": "https://whatcms.org/API",
        "description": "Identificação de CMS e plataformas web.",
    },
    {
        "code": "MAPA_EMPRESAS",
        "name": "Mapa de Empresas",
        "category": "UNIVERSO_EMPRESARIAL",
        "access_mode": "OPEN_DATA_OR_REPORT",
        "commercial": False,
        "credential_env": None,
        "documentation_url": "https://www.gov.br/empresas-e-negocios/pt-br/mapa-de-empresas",
        "description": "Indicadores agregados do universo empresarial brasileiro.",
    },
    {
        "code": "IBGE",
        "name": "IBGE",
        "category": "UNIVERSO_EMPRESARIAL",
        "access_mode": "OPEN_DATA",
        "commercial": False,
        "credential_env": None,
        "documentation_url": "https://servicodados.ibge.gov.br/api/docs/",
        "description": "Estrutura econômica, localização e estatísticas setoriais.",
    },
    {
        "code": "RAIS",
        "name": "RAIS",
        "category": "PORTE_E_EMPREGO",
        "access_mode": "OPEN_DATA_OR_AUTHORIZED_DATASET",
        "commercial": False,
        "credential_env": None,
        "description": "Proxy de empregos formais e porte empresarial.",
    },
    {
        "code": "CAGED",
        "name": "Novo CAGED",
        "category": "PORTE_E_EMPREGO",
        "access_mode": "OPEN_DATA",
        "commercial": False,
        "credential_env": None,
        "description": "Movimentações de emprego e sinais de crescimento.",
    },
    {
        "code": "DATASEBRAE",
        "name": "DataSebrae",
        "category": "UNIVERSO_EMPRESARIAL",
        "access_mode": "PUBLIC_PORTAL_OR_EXPORT",
        "commercial": False,
        "credential_env": None,
        "documentation_url": "https://datasebrae.com.br/",
        "description": "Indicadores de pequenos negócios e segmentação empresarial.",
    },
    {
        "code": "CNPJ_BIZ",
        "name": "CNPJ.biz",
        "category": "DIRETORIO_EMPRESARIAL",
        "access_mode": "LICENSED_OR_MANUAL",
        "commercial": True,
        "credential_env": None,
        "description": "Diretório complementar. Uso automatizado depende de autorização e termos.",
    },
    {
        "code": "ECONODATA",
        "name": "Econodata",
        "category": "DIRETORIO_EMPRESARIAL",
        "access_mode": "LICENSED_EXPORT",
        "commercial": True,
        "credential_env": None,
        "description": "Enriquecimento empresarial por exportação ou integração contratada.",
    },
    {
        "code": "LINKEDIN_COMPANIES",
        "name": "LinkedIn Companies",
        "category": "PORTE_E_EMPREGO",
        "access_mode": "OFFICIAL_OR_LICENSED",
        "commercial": True,
        "credential_env": None,
        "description": "Funcionários e vagas. Não será raspado sem autorização.",
    },
    {
        "code": "GOOGLE_MAPS",
        "name": "Google Maps / Places",
        "category": "LOCALIZACAO_E_EMPRESAS",
        "access_mode": "OFFICIAL_API",
        "commercial": True,
        "credential_env": "GOOGLE_MAPS_API_KEY",
        "description": "Descoberta e validação de empresas por localização via API oficial.",
    },
    {
        "code": "SOFTWARE_MARKETPLACES",
        "name": "Marketplaces de software e integrações",
        "category": "ECOSSISTEMA_DE_INTEGRACOES",
        "access_mode": "PUBLIC_PAGES_OR_LICENSED_EXPORT",
        "commercial": False,
        "credential_env": None,
        "description": "Zoho Marketplace, HubSpot, AppExchange, Shopify, VTEX, Magento, Zapier, Make e Pipedream.",
    },
    {
        "code": "REVIEW_PLATFORMS",
        "name": "Plataformas de avaliação de software",
        "category": "SINAIS_DE_MERCADO",
        "access_mode": "PUBLIC_PAGES_OR_LICENSED_API",
        "commercial": True,
        "credential_env": None,
        "description": "G2, Capterra, Gartner Peer Insights, TrustRadius e Product Hunt.",
    },
    {
        "code": "COMPANY_INTELLIGENCE",
        "name": "Bases de inteligência empresarial",
        "category": "SINAIS_DE_MERCADO",
        "access_mode": "LICENSED_API_OR_EXPORT",
        "commercial": True,
        "credential_env": None,
        "description": "Crunchbase, CB Insights e Tracxn para crescimento, funding e casos de uso.",
    },
    {
        "code": "EXTERNAL_IMPORT",
        "name": "Importação de exportações licenciadas",
        "category": "INTEROPERABILIDADE",
        "access_mode": "CSV_XLSX",
        "commercial": False,
        "credential_env": None,
        "description": "Importa resultados autorizados de BuiltWith, Wappalyzer, PublicWWW e outras fontes.",
    },
]

IMPLEMENTED_CONNECTORS = {
    "RFB", "BRAVE", "WEBSITE", "DNS", "TRANCO",
    "BUILTWITH", "WAPPALYZER", "STORELEADS", "SIMILARWEB",
    "DNSLYTICS", "EXTERNAL_IMPORT",
}

def source_status(definition):
    code = definition["code"]
    credential = definition.get("credential_env")
    if code not in IMPLEMENTED_CONNECTORS:
        return "NÃO_IMPLEMENTADO"
    if credential and not os.getenv(credential, current_app.config.get(credential, "")):
        return "CHAVE_AUSENTE"
    return "PRONTO"

def seed_source_catalog():
    for definition in SOURCE_DEFINITIONS:
        source = db.session.get(DataSource, definition["code"])
        if not source:
            source = DataSource(code=definition["code"])
            db.session.add(source)
        source.name = definition["name"]
        source.category = definition["category"]
        source.access_mode = definition["access_mode"]
        source.commercial = definition["commercial"]
        source.credential_env = definition.get("credential_env")
        source.documentation_url = definition.get("documentation_url")
        source.terms_url = definition.get("terms_url")
        source.description = definition.get("description")
        if not source.enabled:
            source.last_status = "DESATIVADO"
        else:
            source.last_status = source_status(definition)
    db.session.commit()

def mark_source_result(code, status, error=None):
    source = db.session.get(DataSource, code)
    if source:
        source.last_status = status
        source.last_error = error
        source.last_run_at = datetime.utcnow()
        db.session.commit()
