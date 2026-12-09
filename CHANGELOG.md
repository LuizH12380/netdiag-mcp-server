# Changelog

Todas as mudanças relevantes deste projeto são registradas aqui.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto
usa [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Não lançado]

## [0.3.0] - 2026-12-09

### Adicionado

- Ferramenta MCP `tls_certificate_info(host, port, timeout_seconds)`: handshake TLS com
  o IP já validado (SNI = host) e leitura do certificado: sujeito, emissor, número de
  série, validade, dias até vencer, SANs (DNS e IP), versão do TLS e se é confiável,
  com o motivo quando não é. Certificado vencido, autoassinado ou de outro nome é
  resultado, não erro.
- Campo `address` no resultado do `http_check` (IP efetivamente contatado).
- Passo `tls_certificate_info` no roteiro `guided_diagnosis` para alvos HTTPS.
- ADR 0003: `cryptography` para ler certificados TLS (agora dependência direta).

### Alterado

- `http_check` conecta ao IP aprovado pela política, sem segunda resolução DNS
  (elimina a janela de DNS rebinding). O nome continua no `Host`, no SNI e na
  verificação do certificado. O adaptador deixa o `urllib` e usa `http.client`.
- **Mudança de comportamento:** a porta da URL do `http_check` (explícita ou 80/443
  pelo esquema) precisa estar na allowlist `NETDIAG_TCP_PORTS`; antes qualquer porta
  era aceita. A mesma allowlist vale para o `tls_certificate_info`.
- `User-Agent` do `http_check` passa a `netdiag-mcp-server/0.3`.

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

[Não lançado]: https://github.com/LuizH12380/netdiag-mcp-server/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/LuizH12380/netdiag-mcp-server/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/LuizH12380/netdiag-mcp-server/compare/cd791fe...v0.2.0
[0.1.0]: https://github.com/LuizH12380/netdiag-mcp-server/commit/cd791fe
