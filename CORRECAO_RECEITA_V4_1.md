# Correção da Receita Federal — v4.1

- valida a competência no formato AAAA-MM;
- impede que um CNPJ seja usado como pasta mensal;
- renomeia o campo para Competência mensal e usa input do tipo month;
- adiciona tentativas automáticas para HTTP 429/500/502/503/504;
- descobre a última competência mesmo quando a listagem do diretório falha;
- usa URLs diretas dos ZIPs oficiais quando a página de índice retorna erro;
- verifica a integridade dos ZIPs antes do processamento;
- mostra mensagem clara quando o servidor oficial estiver temporariamente indisponível;
- preserva os dados e downloads existentes em toda falha.
