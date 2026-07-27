# Matriz de atendimento

| Requisito | Situação no MVP |
|---|---|
| Importação CSV/XLSX | Implementado |
| Normalização de CNPJ | Implementado |
| Validação de DV | Implementado |
| Normalização de razão social, UF, município, CNAE e domínio | Implementado |
| Deduplicação forte por CNPJ | Implementado por upsert/índice único |
| Deduplicação fraca | Implementado com similaridade e bloqueio |
| Log de deduplicação | Implementado |
| Mapeamento CNAE → setor | Implementado |
| Aprovação do mapeamento pelo PO | Campo e tela implementados |
| Classificação de setor | Implementado com hierarquia simplificada |
| Porte estimado | Implementado com regras iniciais |
| Score de maturidade | Implementado com pesos do documento |
| Rastreabilidade | Implementado |
| Dashboard de qualidade | Implementado |
| Definition of Rejection | Implementado |
| CSV | Implementado |
| Excel | Implementado |
| SQL/SQLite | Implementado |
| MongoDB JSONL | Implementado |
| Qdrant JSONL | Implementado |
| Envio direto ao Qdrant | Implementado quando configurado |
| Scrapers de todas as fontes | Depende de APIs, arquivos, autorização e termos de uso |
| Captcha/autenticação | Não contornado |
| Homologação de regras | Depende do PO |
