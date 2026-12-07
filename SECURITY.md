# Política de segurança

## Versões suportadas

Apenas a versão mais recente (branch `main` e o último release) recebe correções.

## Como reportar uma vulnerabilidade

Não abra issue pública. Use o
[reporte privado de vulnerabilidades do GitHub](https://github.com/LuizH12380/netdiag-mcp-server/security/advisories/new)
com: versão ou commit, passos para reproduzir e impacto esperado. A resposta inicial
ocorre em até 7 dias.

## Escopo

Interessam especialmente falhas que permitam a um agente ou a um prompt injetado:

- alcançar destinos não públicos com `NETDIAG_ALLOW_PRIVATE` desligada (SSRF, DNS
  rebinding, codificações alternativas de IP);
- usar `tcp_check` em portas fora de `NETDIAG_TCP_PORTS`;
- executar comandos ou injetar argumentos no `ping`;
- travar o servidor ou exceder os limites de tempo e quantidade.

Fora de escopo: o próprio uso pretendido das ferramentas contra destinos públicos
permitidos.
