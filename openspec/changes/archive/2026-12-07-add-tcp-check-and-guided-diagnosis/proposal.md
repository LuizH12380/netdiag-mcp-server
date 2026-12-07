# Proposal

## Why

Com `dns_lookup`, `ping` e `http_check` o agente ainda tem um ponto cego: muitos hosts
bloqueiam ICMP (o `ping` dá 100% de perda) e muitos serviços não falam HTTP (SSH,
SMTP, bancos de dados). Sem uma sonda de porta TCP o agente não consegue separar
"o host caiu" de "o ICMP está filtrado" ou "o serviço na porta X está fora". Além
disso, cada agente decide sozinho a ordem das chamadas; um roteiro de diagnóstico
guiado, servido pelo próprio servidor MCP, deixa o resultado mais consistente e mais
barato (menos chamadas inúteis).

## What Changes

- Nova ferramenta MCP somente-leitura `tcp_check(host, port, timeout_seconds)`: tenta
  um handshake TCP com o IP já validado e devolve `status` (`open`, `refused`,
  `timeout`, `unreachable`) e o tempo de conexão em ms. Mesma validação de host e o
  mesmo bloqueio de destinos não públicos das outras ferramentas.
- Allowlist de portas configurável por `NETDIAG_TCP_PORTS` (lista e faixas, ex.:
  `22,80,443,8000-8100`), com padrão conservador de portas de serviços comuns. Valor
  inválido impede o servidor de subir (falha segura, sem abrir tudo por engano).
- Novo **prompt** MCP `guided_diagnosis(target)` que gera a mensagem com o roteiro
  dns → ping → tcp → http para um host ou URL (validados antes de entrar no texto).
- Novos **resources** MCP: `netdiag://guides/diagnosis` (o roteiro em Markdown, para
  clientes que preferem ler resources) e `netdiag://policy` (JSON com a política
  efetiva: destinos privados liberados ou não e portas TCP permitidas).
- Descoberta de ferramentas passa a listar quatro ferramentas.

## Capabilities

### New Capabilities
- `mcp-guided-diagnosis`: prompt e resources MCP que orientam o agente a encadear as
  ferramentas e expõem a política efetiva do servidor.

### Modified Capabilities
- `mcp-network-tools`: adiciona a ferramenta `tcp_check` e a allowlist de portas;
  a descoberta de ferramentas passa a incluir `tcp_check`.

## Impact

- Código em `src/netdiag_mcp_server/` (`validation.py`, `policy.py`, `probes.py`,
  `models.py`, `server.py` e novo `guide.py`) e testes em `tests/`.
- Nova variável de ambiente `NETDIAG_TCP_PORTS` (documentada no README).
- Nenhuma dependência nova. Reaproveitar o `netdiag-cli` foi avaliado e adiado
  (ADR 0002).
- Fora de escopo: varredura de portas (uma porta por chamada), UDP, TLS, aplicar a
  allowlist de portas ao `http_check` (mudaria o comportamento atual).
