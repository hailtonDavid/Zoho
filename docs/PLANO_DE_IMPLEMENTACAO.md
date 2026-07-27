# Plano de implementação por milestone

## Milestone 1 — Arquitetura e mapeamento

- homologar o schema;
- carregar tabela oficial de CNAEs;
- validar o mapeamento CNAE → setor com o PO;
- definir fontes permitidas e políticas de coleta;
- validar o MVP com uma amostra pequena.

## Milestone 2 — Coleta e conectores

- adaptar o carregador para os arquivos públicos da Receita Federal;
- criar conectores oficiais para PNCP/Compras.gov e Banco Central;
- aplicar coleta responsável de sinais em sites corporativos;
- receber dados autorizados de reputação e vagas;
- consolidar logs de coleta.

## Milestone 3 — Base preliminar

- atingir pelo menos 5.000 empresas únicas;
- revisar Camada 1 e Camada 2;
- gerar CSV, Excel e SQL;
- emitir relatório de qualidade;
- obter aprovação formal do PO.

## Milestone 4 — Refinamento

- ampliar a base;
- revisar classificação;
- calcular maturidade digital;
- revisar manualmente amostra estratificada;
- ajustar pesos e regras com o PO.

## Milestone 5 — Entrega final

- atingir a volumetria homologada;
- gerar todos os formatos;
- publicar coleção no Qdrant;
- entregar documentação, logs e relatório de deduplicação;
- executar homologação conjunta.

## Decisões pendentes antes da coleta em massa

- fonte oficial e versão da tabela CNAE;
- significado e método de obtenção de cada sinal;
- regras de licenciamento e termos de uso;
- modelo de embeddings definitivo;
- política de retenção e atualização;
- meta versus limite mínimo de rejeição.
