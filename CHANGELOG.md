# Changelog

Todas as mudanças relevantes deste projeto são registradas aqui.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto
usa [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [0.2.0] - 2026-12-07

### Adicionado

- Ferramenta MCP `tcp_check(host, port, timeout_seconds)`: handshake TCP com o IP já
  validado, com status `open`, `refused`, `timeout` ou `unreachable` e tempo de conexão.
- Allowlist de portas TCP configurável por `NETDIAG_TCP_PORTS` (portas e faixas), com
  padrão conservador; valor inválido impede o servidor de subir (falha segura).
- Prompt MCP `guided_diagnosis(target)` com o roteiro dns → ping → tcp → http para um
  host, IP ou URL validado.
- Resources MCP `netdiag://guides/diagnosis` (roteiro em Markdown) e `netdiag://policy`
  (política efetiva em JSON).
- ADR 0002: decisão de adiar o uso do `netdiag-cli` como dependência.
- README com destaques, diagrama de arquitetura, configuração testada para Claude Code e
  Claude Desktop e uma conversa real de exemplo.
- `CHANGELOG.md`, `SECURITY.md`, Dependabot e templates de issue/PR.

### Alterado

- As instruções do servidor passam a recomendar a ordem dns → ping → tcp → http.
- `User-Agent` do `http_check` passa a `netdiag-mcp-server/0.2`.

## [0.1.0] - 2026-12-04

### Adicionado

- Servidor MCP `netdiag` (stdio, comando `netdiag-mcp`) com as ferramentas
  `dns_lookup`, `ping` e `http_check`, saída estruturada e anotações somente-leitura.
- Validação estrita de host e URL, limites de `count` e `timeout_seconds`.
- Bloqueio por padrão de destinos não públicos, liberável com `NETDIAG_ALLOW_PRIVATE=1`.
- `ping` executado sem shell, com argumentos em lista, contra o IP validado.
- Spec OpenSpec `mcp-network-tools`, ADR 0001 e CI com ruff, pytest e
  `openspec validate --strict`.

[Não lançado]: https://github.com/LuizH12380/netdiag-mcp-server/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/LuizH12380/netdiag-mcp-server/compare/cd791fe...v0.2.0
[0.1.0]: https://github.com/LuizH12380/netdiag-mcp-server/commit/cd791fe
