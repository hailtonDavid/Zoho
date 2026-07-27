# ZeptoMail Market Intelligence v4.1

Plataforma em Python e Flask para construir uma base auditável de empresas com
potencial de uso de e-mail transacional.

A aplicação combina:

- Dados Abertos do CNPJ da Receita Federal;
- descoberta de domínio pela Brave Search;
- crawler próprio de sites e documentação pública;
- análise passiva de MX, SPF, DKIM, DMARC, CNAME, bounce e return-path;
- identificação probabilística de fornecedores de e-mail;
- detecção de plataformas de e-commerce, SaaS e tecnologias web;
- Tranco como proxy de relevância digital;
- conectores opcionais para APIs oficiais;
- importação de exportações licenciadas;
- maturidade transacional, volume potencial e participação na base observada.

## Fluxo principal

```text
Receita Federal
      |
      v
Empresas elegíveis por situação, CNAE, UF e porte
      |
      v
Domínio corporativo: e-mail cadastral, site informado ou Brave
      |
      v
Crawler público + documentação + DNS + Tranco
      |
      v
BuiltWith / Wappalyzer / Store Leads / Similarweb, quando configurados
      |
      v
Evidências de tecnologia, fornecedor, escala e funcionalidades
      |
      v
Score de maturidade + faixa de volume + dashboard
```

## Núcleo que funciona sem APIs comerciais

O sistema continua operacional sem BuiltWith, Wappalyzer, Store Leads ou
Similarweb. O núcleo utiliza:

- Receita Federal;
- crawler do próprio sistema;
- DNS público;
- Tranco;
- site informado diretamente;
- Brave apenas para descobrir o domínio quando ele ainda não é conhecido.

## Fontes opcionais implementadas

### BuiltWith

Consulta a Domain API oficial e transforma tecnologias em evidências
estruturadas.

Variável:

```env
BUILTWITH_API_KEY=
```

### Wappalyzer

Consulta o endpoint oficial de Technology Lookup.

Variável:

```env
WAPPALYZER_API_KEY=
```

### Store Leads

Consulta o domínio na API oficial e pode retornar:

- plataforma de e-commerce;
- tecnologias e aplicativos;
- visitas e pageviews estimados;
- funcionários estimados;
- ranking e vendas estimadas.

Variável:

```env
STORELEADS_API_KEY=
```

### Similarweb

Consulta pageviews mensais estimados por domínio.

Variável:

```env
SIMILARWEB_API_KEY=
```

As APIs comerciais somente são chamadas quando a chave está configurada e o
operador seleciona a fonte na busca ou na ficha da empresa.

## Fontes registradas, mas não automatizadas nesta versão

DNSlytics e PublicWWW aparecem no catálogo para governança e planejamento.
PublicWWW não é raspado pela interface; automação deve usar a API autorizada.

É possível importar uma exportação licenciada em CSV na tela **Fontes**.

## Tranco

A tela **Fontes** permite:

- baixar a lista diária mais recente;
- atribuir ranking aos domínios já cadastrados;
- criar leads a partir dos domínios `.br` mais bem posicionados;
- registrar o ID permanente da lista usada.

O ranking é um proxy de presença digital. Ele não é tratado como medição direta
de tráfego ou faturamento.

## Importação de exportações licenciadas

O CSV pode conter:

```text
domain
company_name
source
technology
category
confidence
monthly_visits
monthly_pageviews
employee_count
tranco_rank
reference_date
```

Arquivo de exemplo:

```text
data/importacao_externa_exemplo.csv
```

## Receita Federal automatizada

O sistema utiliza os arquivos oficiais dos Dados Abertos do CNPJ. Ele não tenta
automatizar a consulta individual protegida por captcha.

Na central **Receita Federal**, a aplicação:

1. identifica a referência mensal;
2. baixa e reutiliza os ZIPs oficiais;
3. processa Estabelecimentos ativos;
4. aplica filtros de UF e CNAE;
5. processa Empresas, CNAEs, municípios, naturezas e motivos;
6. opcionalmente processa Simples e MEI;
7. cria um índice local no PostgreSQL;
8. atualiza a ficha por CNPJ, domínio cadastral ou nome único.

## Tecnologias detectadas pelo crawler próprio

Entre outras assinaturas:

- Shopify;
- VTEX;
- Nuvemshop;
- Loja Integrada;
- Tray;
- Magento;
- WooCommerce;
- BigCommerce;
- Salesforce Commerce Cloud;
- Oracle Commerce;
- Amazon SES;
- SendGrid;
- Mailgun;
- Postmark;
- ZeptoMail;
- Mailchimp Transactional;
- Brevo;
- SparkPost;
- Mailjet;
- SMTP2GO;
- Customer.io;
- Braze;
- Iterable.

Cada tecnologia é armazenada com fonte, método, confiança e data.

## Fornecedor de e-mail

O sistema diferencia:

```text
provedor de recebimento
provedor transacional provável
```

Uma empresa pode receber pelo Google Workspace e enviar mensagens transacionais
pelo Amazon SES, por exemplo.

A identificação usa evidências separadas:

- MX;
- SPF;
- DMARC;
- DKIM conhecido;
- CNAME;
- return-path e bounce;
- documentação pública;
- assinatura no HTML;
- API externa autorizada.

## Funcionalidades transacionais

A análise passiva procura sinais públicos de:

- confirmação de e-mail;
- recuperação de senha;
- verificação de conta;
- confirmação de compra;
- confirmação de pedido;
- OTP;
- autenticação em dois fatores;
- pagamento;
- rastreamento e entrega;
- cobrança e renovação;
- alertas de segurança;
- convite de usuários.

O sistema não cria contas, não solicita recuperação de senha e não dispara OTPs
em serviços de terceiros.

## Estimativa de volume

A faixa potencial usa:

- porte e setor;
- funcionalidades transacionais;
- visitas e pageviews, quando disponíveis;
- funcionários estimados;
- posição Tranco;
- presença de e-commerce;
- maturidade da infraestrutura.

O valor é sempre apresentado como intervalo e metodologia. Não representa
volume observado.

## Iniciar com Docker

Crie o `.env`:

```powershell
copy .env.example .env
```

Informe ao menos a chave da Brave quando desejar descobrir o site pelo nome:

```env
BRAVE_SEARCH_API_KEY=sua_chave
```

Inicie:

```powershell
docker compose up --build -d
```

Acesse:

```text
http://localhost:5000
```

Logs:

```powershell
docker compose logs -f web
```

Parar preservando dados:

```powershell
docker compose down
```

Não use `docker compose down -v` durante uma atualização, pois esse comando
remove o banco e os downloads persistidos.

## Sequência recomendada

1. Sincronize uma amostra da Receita Federal.
2. Cadastre ou descubra os domínios.
3. Execute crawler e DNS.
4. Sincronize o Tranco.
5. Configure somente as APIs comerciais contratadas.
6. Enriqueça as empresas prioritárias.
7. Revise as evidências de fornecedor.
8. Revise a metodologia de volume com o Product Owner.
9. Exporte CSV ou Excel.
10. Amplie a amostra de forma controlada.

## API interna

```text
GET /api/health
GET /api/dashboard
GET /api/sources
GET /api/jobs/<id>
GET /api/companies/<id>/intelligence
```

## Limites metodológicos

- ranking e tráfego são proxies;
- MX não identifica necessariamente o provedor transacional;
- DKIM depende do seletor conhecido;
- palavra encontrada no HTML não é prova definitiva;
- APIs externas podem retornar dados históricos ou estimados;
- participação na base observada não equivale automaticamente a market share;
- todo resultado relevante deve manter fonte, data, método e confiança.
