# Atualização para a versão 2.1

## Objetivo

Melhorar o fluxo após uma busca e tornar a revisão dos e-mails mais segura e
profissional.

## Como atualizar preservando o banco

Execute na pasta atual do sistema:

```powershell
docker compose down
```

Extraia os arquivos desta versão sobre a pasta atual. Depois execute:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f web
```

Não use `docker compose down -v`, pois esse comando remove os volumes.

## Principais alterações

- botões de navegação na conclusão da busca;
- abertura direta da empresa pesquisada;
- ficha detalhada da empresa;
- repetição da busca com 8, 15 ou 25 páginas;
- prevenção de duplicidade por CNPJ, domínio e nome;
- lista de páginas examinadas;
- mensagem específica quando nenhum e-mail é encontrado;
- fonte exata de cada endereço;
- confiança limitada a 85, sem comunicar certeza absoluta;
- supressão com motivo e possibilidade de restauração;
- filtros na listagem de empresas;
- atalhos para resultados existentes.
