# Atualização v4.0

## Objetivo

Transformar a versão 3 em uma arquitetura de múltiplas fontes, sem tornar APIs
comerciais obrigatórias.

## Novidades

- catálogo central de fontes;
- status de chave e disponibilidade;
- Tranco com ranking e geração opcional de leads `.br`;
- conectores oficiais BuiltWith, Wappalyzer, Store Leads e Similarweb;
- importação CSV de exportações licenciadas;
- evidências tecnológicas estruturadas;
- métricas por domínio;
- identificação de fornecedores a partir de APIs;
- estimativa de volume usando tráfego, pageviews, funcionários e Tranco;
- nova aba de tecnologias e métricas na ficha;
- nova tela Fontes;
- exportação enriquecida.

## Compatibilidade

A versão cria tabelas novas por `db.create_all()` e preserva as tabelas
existentes. Não execute `docker compose down -v`.

## Estratégia de acesso

- dados públicos e DNS: coleta própria;
- APIs comerciais: somente com chave;
- interfaces que proíbem robôs: não são raspadas;
- exportações licenciadas: importação por CSV;
- evidência e estimativa permanecem separadas.
