import html
import re
import time
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from ..services.email_tools import EMAIL_RE, normalize_email

PRIORITY_TERMS = (
    "contato", "contact", "fale-conosco", "atendimento", "suporte", "support",
    "comercial", "vendas", "sales", "sobre", "about", "privacidade", "privacy",
    "institucional", "help", "ajuda", "docs", "documentation", "developers",
    "api", "webhook", "status", "security", "seguranca", "login", "signin",
    "signup", "cadastro", "register", "password", "senha", "checkout", "pedido",
)

TECH = {
    "SHOPIFY": [r"cdn\.shopify\.com", r"myshopify\.com", r"shopify"],
    "MAGENTO": [r"magento", r"mage/cookies", r"static/version\d+/frontend"],
    "WOOCOMMERCE": [r"woocommerce", r"wc-ajax", r"wp-content/plugins/woocommerce"],
    "VTEX": [r"vtexassets\.com", r"vteximg\.com\.br", r"vtex\.com"],
    "NUVEMSHOP": [r"nuvemshop", r"tiendanube", r"d26lpennugtm8s\.cloudfront"],
    "LOJA_INTEGRADA": [r"lojaintegrada", r"cdn\.awsli\.com\.br"],
    "TRAY": [r"tray\.com\.br", r"traycommerce", r"images\.tray\.com\.br"],
    "SALESFORCE_COMMERCE_CLOUD": [r"demandware", r"commercecloud\.salesforce"],
    "ORACLE_COMMERCE": [r"oraclecommerce", r"atg", r"oracle cloud commerce"],
    "BIGCOMMERCE": [r"bigcommerce", r"cdn11\.bigcommerce"],
    "WIX_STORES": [r"wixstores", r"static\.wixstatic\.com"],
    "REACT": [r"react", r"_next/static"],
    "ANGULAR": [r"ng-version", r"angular"],
    "VUE": [r"vue"],
    "AWS": [r"amazonaws\.com", r"cloudfront\.net"],
    "GCP": [r"googleapis\.com"],
    "AZURE": [r"azure", r"windows\.net"],
    "SENDGRID": [r"sendgrid\.net", r"sendgrid"],
    "AMAZON_SES": [r"amazonses\.com", r"amazon ses"],
    "MAILGUN": [r"mailgun\.org", r"mailgun"],
    "POSTMARK": [r"postmarkapp\.com", r"postmark"],
    "ZEPTOMAIL": [r"zeptomail", r"zohosecurepay"],
    "MAILCHIMP_TRANSACTIONAL": [r"mandrillapp\.com", r"mailchimp transactional", r"mandrill"],
    "BREVO": [r"sendinblue", r"brevo"],
    "SPARKPOST": [r"sparkpostmail\.com", r"sparkpost"],
    "MAILJET": [r"mailjet"],
    "SMTP2GO": [r"smtp2go"],
    "CUSTOMER_IO": [r"customer\.io"],
    "BRAZE": [r"braze", r"appboy"],
    "ITERABLE": [r"iterable"],
}

SOCIAL = {
    "LINKEDIN": "linkedin.com", "INSTAGRAM": "instagram.com",
    "FACEBOOK": "facebook.com", "TIKTOK": "tiktok.com", "YOUTUBE": "youtube.com",
}

FEATURE_PATTERNS = {
    "EMAIL_CONFIRMATION": ("Confirmação por e-mail", [
        r"confirme (?:seu|o) e-?mail", r"email confirmation", r"verify your email",
        r"verifica(?:r|ção) (?:do|de) e-?mail",
    ]),
    "PASSWORD_RESET": ("Recuperação de senha", [
        r"esqueci (?:minha )?senha", r"recupera(?:r|ção) de senha",
        r"forgot password", r"reset password",
    ]),
    "ACCOUNT_VERIFICATION": ("Verificação de conta", [
        r"verifica(?:r|ção) (?:sua )?conta", r"account verification",
        r"activate your account", r"ativar (?:sua )?conta",
    ]),
    "PURCHASE_CONFIRMATION": ("Confirmação de compra", [
        r"confirma(?:ção|r) de compra", r"purchase confirmation",
        r"compra confirmada",
    ]),
    "ORDER_CONFIRMATION": ("Confirmação de pedido", [
        r"confirma(?:ção|r) de pedido", r"order confirmation",
        r"pedido confirmado", r"status do pedido",
    ]),
    "TWO_FACTOR": ("Autenticação em dois fatores", [
        r"autentica(?:ção|r) em dois fatores", r"two-factor authentication",
        r"\b2fa\b", r"duplo fator",
    ]),
    "OTP": ("Código de uso único (OTP)", [
        r"\botp\b", r"one[- ]time password", r"código de verifica(?:ção|r)",
        r"codigo de verificacao",
    ]),
    "PAYMENT_NOTIFICATION": ("Notificação de pagamento", [
        r"pagamento aprovado", r"payment confirmation", r"payment notification",
        r"confirmação de pagamento",
    ]),
    "SHIPPING_TRACKING": ("Rastreamento e entrega", [
        r"rastre(?:ar|amento) (?:do )?pedido", r"tracking (?:your )?order",
        r"pedido enviado", r"out for delivery", r"confirmação de entrega",
    ]),
    "BILLING_RENEWAL": ("Cobrança ou renovação", [
        r"renova(?:ção|r) de assinatura", r"subscription renewal",
        r"aviso de cobrança", r"billing notification", r"fatura disponível",
    ]),
    "SECURITY_ALERT": ("Alerta de segurança", [
        r"alerta de segurança", r"security alert", r"novo acesso",
        r"new sign-in", r"atividade suspeita",
    ]),
    "USER_INVITE": ("Convite de usuário", [
        r"convite para (?:a )?plataforma", r"user invitation", r"invite user",
        r"você foi convidado",
    ]),
}

DOCUMENT_PATTERNS = {
    "API": [r"\bapi\b", r"openapi", r"swagger"],
    "WEBHOOK": [r"webhook"],
    "STATUS": [r"status page", r"status\.|/status"],
    "SECURITY": [r"security", r"segurança"],
    "INTEGRATION": [r"integration", r"integração"],
    "DEVELOPER_DOCS": [r"developer", r"documenta(?:ção|cao)", r"/docs"],
}

PROVIDER_NAMES = [
    "Amazon SES", "SendGrid", "Mailgun", "Postmark", "ZeptoMail",
    "Microsoft 365", "Google Workspace", "Mailchimp", "Mandrill",
    "Brevo", "SparkPost",
]

class WebsiteCrawler:
    def __init__(self, user_agent, timeout=15, delay=1, max_pages=15):
        self.user_agent = user_agent
        self.timeout = timeout
        self.delay = delay
        self.max_pages = max_pages
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.7",
        })

    def _start(self, value):
        value = str(value or "").strip()
        if not value:
            raise ValueError("Site não informado.")
        return value if "://" in value else "https://" + value

    def _robots(self, url):
        parsed = urlparse(url)
        parser = RobotFileParser(f"{parsed.scheme}://{parsed.netloc}/robots.txt")
        try:
            parser.read()
            return parser
        except Exception:
            return None

    @staticmethod
    def _host(url):
        return urlparse(url).netloc.lower().removeprefix("www.").split(":", 1)[0]

    @staticmethod
    def _excerpt(text, match, size=180):
        start = max(0, match.start() - size // 2)
        end = min(len(text), match.end() + size // 2)
        return re.sub(r"\s+", " ", text[start:end]).strip()

    def crawl(self, value):
        start = self._start(value)
        initial_host = self._host(start)
        robots = self._robots(start)
        queue = [start]
        visited, succeeded, found = set(), [], {}
        technologies, socials = set(), set()
        features, documents, provider_mentions = {}, {}, {}
        title = description = None
        seeded_paths = False

        while queue and len(visited) < self.max_pages:
            url = queue.pop(0)
            if url in visited:
                continue
            if robots and not robots.can_fetch(self.user_agent, url):
                continue
            visited.add(url)

            try:
                response = self.session.get(url, timeout=self.timeout, allow_redirects=True)
                if response.status_code >= 400 or "text/html" not in response.headers.get("Content-Type", "").lower():
                    continue
            except requests.RequestException:
                continue

            final_host = self._host(response.url)
            if final_host != initial_host and not final_host.endswith("." + initial_host):
                continue

            succeeded.append(response.url)
            soup = BeautifulSoup(response.text, "html.parser")
            page_title = soup.title.get_text(" ", strip=True) if soup.title else None
            visible_text = " ".join(soup.stripped_strings)
            normalized_text = html.unescape(visible_text)
            searchable = f"{response.url} {page_title or ''} {normalized_text}"

            if title is None:
                title = page_title
                meta = soup.select_one('meta[name="description"]')
                description = meta.get("content", "").strip() if meta else None

            for name, patterns in TECH.items():
                if any(re.search(pattern, response.text, re.I) for pattern in patterns):
                    technologies.add(name)

            deobfuscated = html.unescape(response.text) + " " + normalized_text
            deobfuscated = re.sub(r"\s*(?:\[at\]|\(at\)|\sat\s)\s*", "@", deobfuscated, flags=re.I)
            deobfuscated = re.sub(r"\s*(?:\[dot\]|\(dot\)|\sdot\s)\s*", ".", deobfuscated, flags=re.I)
            for match in EMAIL_RE.findall(deobfuscated):
                email = normalize_email(match)
                found.setdefault(email, {
                    "email": email, "source_url": response.url,
                    "source_page_title": page_title,
                })

            for anchor in soup.select('a[href^="mailto:"]'):
                for item in anchor.get("href", "")[7:].split("?", 1)[0].split(","):
                    email = normalize_email(item)
                    if email:
                        found.setdefault(email, {
                            "email": email, "source_url": response.url,
                            "source_page_title": page_title,
                        })

            for code, (label, patterns) in FEATURE_PATTERNS.items():
                for pattern in patterns:
                    match = re.search(pattern, searchable, re.I)
                    if match:
                        key = (code, response.url)
                        features.setdefault(key, {
                            "feature_code": code, "label": label,
                            "evidence_url": response.url,
                            "evidence_text": self._excerpt(searchable, match),
                            "confidence": 70,
                        })
                        break

            for doc_type, patterns in DOCUMENT_PATTERNS.items():
                for pattern in patterns:
                    match = re.search(pattern, searchable, re.I)
                    if match:
                        documents.setdefault((doc_type, response.url), {
                            "document_type": doc_type, "title": page_title,
                            "url": response.url,
                            "evidence_text": self._excerpt(searchable, match),
                        })
                        break

            for provider in PROVIDER_NAMES:
                match = re.search(re.escape(provider), searchable, re.I)
                if match:
                    provider_mentions.setdefault((provider, response.url), {
                        "provider": provider, "url": response.url,
                        "evidence_text": self._excerpt(searchable, match),
                    })

            priority_links = []
            for anchor in soup.select("a[href]"):
                href = urljoin(response.url, anchor.get("href", "")).split("#", 1)[0]
                if not href.startswith(("http://", "https://")):
                    continue
                href_host = self._host(href)
                low = href.lower()
                for name, domain in SOCIAL.items():
                    if domain in low:
                        socials.add(name)
                label = anchor.get_text(" ", strip=True).lower()
                same_site = href_host == initial_host or href_host.endswith("." + initial_host)
                if same_site and href not in visited and href not in queue:
                    if any(term in label or term in low for term in PRIORITY_TERMS):
                        priority_links.append(href)

            if not seeded_paths and self.max_pages >= 15:
                seeded_paths = True
                base = f"{urlparse(response.url).scheme}://{urlparse(response.url).netloc}"
                for path in [
                    "/docs", "/documentation", "/developers", "/api", "/help",
                    "/support", "/status", "/security", "/login", "/signup",
                    "/forgot-password", "/checkout",
                ]:
                    candidate = urljoin(base, path)
                    if candidate not in queue and candidate not in visited:
                        priority_links.append(candidate)

            queue = list(dict.fromkeys(priority_links + queue))
            time.sleep(self.delay)

        return {
            "start_url": start, "domain": initial_host, "title": title,
            "description": description, "emails": list(found.values()),
            "technologies": sorted(technologies),
            "social_networks": sorted(socials),
            "pages_visited": sorted(visited),
            "pages_succeeded": list(dict.fromkeys(succeeded)),
            "features": list(features.values()),
            "documents": list(documents.values()),
            "provider_mentions": list(provider_mentions.values()),
        }
