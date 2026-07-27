# Atualização v3.0

## Novidades

- análise passiva de MX, SPF, DMARC, seletores DKIM e subdomínios de envio;
- detecção probabilística de Amazon SES, SendGrid, Mailgun, Postmark, ZeptoMail,
  Microsoft 365, Google Workspace, Zoho Mail, Mailchimp/Mandrill, Brevo e SparkPost;
- separação entre provedor de recebimento e provedor transacional provável;
- busca em documentação técnica pública, APIs, webhooks, status e segurança;
- detecção de confirmação de e-mail, recuperação de senha, verificação de conta,
  confirmação de compra/pedido, OTP, 2FA, pagamento, entrega, cobrança e alertas;
- score de maturidade de comunicação transacional;
- estimativa de volume em faixa, com método e nível de confiança;
- dashboard de participação estimada na base observada;
- sincronização automática dos Dados Abertos do CNPJ da Receita Federal;
- índice local para enriquecimento seguro por CNPJ, domínio ou nome único;
- ficha da empresa dividida em visão geral, Receita Federal, e-mails, DNS,
  funcionalidades, documentação e histórico.

## Compatibilidade

A v3.0 cria novas tabelas sem remover as tabelas da v2.1. Para preservar os
dados, execute `docker compose down`, substitua os arquivos e suba novamente sem
usar `docker compose down -v`.
