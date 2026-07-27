# Arquitetura proposta

## Escopo correto

O documento de aceite descreve uma plataforma de **engenharia e inteligência de
dados para o mercado de e-mail transacional**. Não se trata de um servidor de
disparo de e-mails.

## Componentes

1. **Adaptadores de fonte**
   - arquivos públicos da Receita Federal;
   - arquivos ou APIs públicas de PNCP/Compras.gov;
   - bases do Banco Central;
   - sinais de sites corporativos;
   - arquivos autorizados de portais de vagas e reputação.

2. **Pipeline de dados**
   - captura;
   - normalização;
   - validação;
   - upsert por CNPJ;
   - classificação;
   - enriquecimento;
   - deduplicação;
   - qualidade;
   - exportação.

3. **Aplicação Flask**
   - painel operacional;
   - importações;
   - consulta da base;
   - mapeamento CNAE → setor;
   - qualidade e critérios de rejeição;
   - exportações.

4. **Persistência**
   - SQLite para desenvolvimento;
   - PostgreSQL para produção;
   - Qdrant para similaridade;
   - arquivos de entrega CSV/XLSX/SQLite/JSONL.

## Pipeline lógico

```text
Fonte pública/autorizada
          |
          v
     Adaptador
          |
          v
  Área de entrada bruta
          |
          v
Normalização e validação
          |
          +----> Log de erros
          |
          v
   Upsert por CNPJ
          |
          v
CNAE + NLP + sinais digitais
          |
          v
Setor, porte e maturidade
          |
          v
 Deduplicação e revisão
          |
          v
 Qualidade / aceite
          |
          v
CSV | XLSX | SQL | MongoDB | Qdrant
```
