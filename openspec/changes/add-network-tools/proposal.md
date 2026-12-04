# Proposal

## Why

Agentes de IA (Claude Code, Claude Desktop, Cursor etc.) frequentemente precisam
responder perguntas como "esse host resolve?", "esse servidor responde?" ou "esse site
está no ar?". Sem uma ferramenta dedicada, o agente acaba executando comandos de shell
arbitrários, o que é frágil (saída não estruturada) e perigoso (injeção de comando,
acesso à rede interna/SSRF). Precisamos de um servidor MCP com ferramentas de
diagnóstico de rede pequenas, bem descritas, com saída estruturada e seguras por
padrão.

## What Changes

- Novo servidor MCP `netdiag` (transporte stdio, comando `netdiag-mcp`) com três
  ferramentas somente-leitura:
  - `dns_lookup(host)`: endereços IPv4/IPv6 de um nome.
  - `ping(host, count)`: pacotes enviados/recebidos, perda (%) e latência min/média/máx.
  - `http_check(url, timeout_seconds)`: status HTTP, motivo, tempo de resposta e destino
    de redirecionamento (sem seguir redirecionamentos).
- Validação estrita de host e URL, limites de `count` e `timeout_seconds`.
- Bloqueio, por padrão, de destinos não públicos (privados, loopback, link-local,
  reservados, multicast etc.), liberável pela variável de ambiente
  `NETDIAG_ALLOW_PRIVATE=1`.
- Execução do `ping` sem shell, com argumentos em lista e sempre contra o IP já
  validado.
- Mensagens de erro em inglês, claras e acionáveis para o agente (retornadas como
  resultado de ferramenta com `isError`).

## Capabilities

### New Capabilities
- `mcp-network-tools`: ferramentas MCP de diagnóstico de rede (DNS, ping, HTTP) com
  validação de entrada, limites e política de destinos.

### Modified Capabilities
<!-- nenhuma -->

## Impact

- Código novo em `src/netdiag_mcp_server/` e testes em `tests/`.
- Dependência do SDK oficial `mcp` 2.x (ver ADR 0001).
- Depende do binário `ping` do sistema para a ferramenta `ping`.
- Fora de escopo: transporte HTTP, traceroute, portas TCP, IDN (nomes não ASCII),
  reaproveitar o `netdiag-cli` (próxima change).
