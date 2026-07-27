# ZeptoMail Market Intelligence v3.0

Sistema Flask para identificar empresas elegíveis, coletar dados oficiais,
localizar e-mails públicos, analisar DNS, detectar tecnologias de envio,
identificar funcionalidades transacionais e estimar maturidade e volume.

## Fluxo

```text
Dados Abertos do CNPJ + Brave Search + site/documentação pública + DNS
                                  |
                                  v
                       identificação da empresa
                                  |
                                  v
              razão social, CNAE, porte, endereço e contatos
                                  |
                                  v
            e-mails públicos + MX/SPF/DKIM/DMARC + evidências
                                  |
                                  v
            fornecedor provável + funcionalidades transacionais
                                  |
                                  v
              maturidade + volume potencial + dashboard
```

## Principais recursos

- Brave Search para descoberta do site corporativo;
- crawler limitado ao domínio e respeitando `robots.txt`;
- páginas de contato, suporte, vendas, login, cadastro, ajuda, documentação,
  API, webhook, status e segurança;
- e-mails publicados e links `mailto:`;
- sintaxe e DNS MX, sem envio de mensagem e sem SMTP probing;
- MX, SPF, DMARC, seletores DKIM e subdomínios de bounce/return-path;
- evidências de Amazon SES, SendGrid, Mailgun, Postmark, ZeptoMail, Microsoft
  365, Google Workspace, Zoho Mail, Mailchimp/Mandrill, Brevo e SparkPost;
- confirmação de e-mail, recuperação de senha, verificação de conta, compra,
  pedido, OTP, 2FA, pagamento, entrega, cobrança, segurança e convite;
- score de maturidade transacional de 0 a 100;
- faixa estimada de mensagens mensais, com método e confiança;
- participação estimada por empresas e por volume na base observada;
- exportação CSV e Excel com dados, métricas e evidências.

## Receita Federal automática

O sistema não raspa a consulta individual da Receita Federal. Ele utiliza os
arquivos oficiais dos Dados Abertos do CNPJ.

Na tela **Receita Federal**, a aplicação:

1. descobre a referência mensal mais recente;
2. lista os ZIPs oficiais;
3. baixa tabelas de CNAEs, municípios, naturezas e motivos;
4. processa Estabelecimentos ativos;
5. aplica filtros de UF e CNAE;
6. processa Empresas para razão social, natureza, capital e porte;
7. opcionalmente processa Simples e MEI;
8. cria um índice local;
9. cria ou atualiza as fichas do sistema;
10. usa o índice nas próximas buscas por CNPJ, domínio ou nome único.

Os arquivos oficiais são grandes. O volume Docker preserva os downloads para
que não sejam baixados novamente.

## Iniciar com Docker

```powershell
copy .env.example .env
```

Edite `.env`:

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

Parar sem apagar dados:

```powershell
docker compose down
```

Não use `docker compose down -v` durante uma atualização, pois isso remove os
volumes do PostgreSQL e dos downloads.

## Primeiro teste

1. Abra **Nova busca**.
2. Informe `DK Softwares`.
3. Informe `https://www.dksoftwares.com.br/`.
4. Selecione busca completa ou profunda.
5. Mantenha DNS e Receita marcados.
6. Inicie.
7. Ao concluir, abra **Ficha completa**.

## Sequência recomendada para produção

1. Sincronizar uma amostra da Receita Federal por UF e CNAE.
2. Revisar empresas e CNPJs.
3. Executar análise profunda nos domínios.
4. Conferir fornecedor e evidências DNS.
5. Revisar funcionalidades transacionais.
6. Ajustar regras de volume e score com o Product Owner.
7. Ampliar a base de forma controlada.
8. Exportar a base e a inteligência.

## Limites metodológicos

- MX identifica recebimento, não necessariamente envio transacional.
- Uma empresa pode utilizar múltiplos fornecedores.
- DKIM depende do conhecimento do seletor; “não localizado” não significa
  ausência de DKIM.
- menção em documentação pública é evidência média, não prova definitiva;
- a estimativa de volume é uma faixa heurística;
- participação na base observada não equivale automaticamente a market share;
- funcionalidades são identificadas passivamente; o sistema não cria contas,
  não solicita senhas e não aciona OTPs em terceiros.


## Sincronização mensal automática opcional

O Compose inclui um serviço opcional chamado `rfb-scheduler`. Ele não é iniciado
no uso normal, evitando downloads grandes sem autorização.

Para ativar a sincronização periódica:

```powershell
docker compose --profile scheduler up --build -d
```

Parâmetros no `.env`:

```env
RFB_AUTO_LIMIT=10000
RFB_AUTO_UF=
RFB_AUTO_CNAE_PREFIXES=62,63,47,64,65,66,49,52,53,85,86
RFB_AUTO_INCLUDE_SIMPLES=false
RFB_SYNC_INTERVAL_DAYS=30
```

Para executar apenas uma vez pelo serviço:

```env
RFB_SYNC_RUN_ONCE=true
```

A sincronização usa o mesmo PostgreSQL e o mesmo volume de downloads da
aplicação web.
