# Tasks

## 1. Allowlist de portas (TDD)

- [x] 1.1 Testar `parse_port_allowlist` (padrão, lista, faixas, espaços, valores inválidos) e `validate_port`, e implementar em `policy.py`/`validation.py`

## 2. Sonda tcp_check (TDD, sem rede)

- [x] 2.1 Testar `NetDiag.tcp_check` com conector e relógio injetados: `open`, `refused`, `timeout`, `unreachable`, porta fora da allowlist, destino bloqueado e conexão ao IP validado
- [x] 2.2 Implementar `TcpCheckResult`, `socket_connect` e `NetDiag.tcp_check`; testar o adaptador real contra um socket local em `127.0.0.1`

## 3. Servidor MCP

- [x] 3.1 Testar com `mcp.Client` in-memory a ferramenta `tcp_check` (schema, anotações, chamadas) e implementar em `server.py`
- [x] 3.2 Testar e implementar o prompt `guided_diagnosis` (host, URL, alvo inválido) e os resources `netdiag://guides/diagnosis` e `netdiag://policy`
- [x] 3.3 Teste de fumaça stdio com `NETDIAG_TCP_PORTS` e falha segura com valor inválido

## 4. Entrega

- [x] 4.1 ADR 0002 sobre reaproveitar o `netdiag-cli`
- [x] 4.2 README atualizado (nova ferramenta, configuração, exemplo de conversa) e CI verde
