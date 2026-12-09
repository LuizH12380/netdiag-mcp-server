## ADDED Requirements

### Requirement: Conexão HTTP ao IP validado
The `http_check` tool MUST open its connection to the IP address already approved by the destination policy, without resolving the host name again, and SHALL keep the requested host name in the `Host` header, in the TLS SNI and in the certificate hostname verification.

#### Scenario: Fetcher recebe o IP aprovado
- **WHEN** o agente chama `http_check` com `url` = `https://example.com/` e o resolver devolve `93.184.215.14`
- **THEN** o adaptador HTTP recebe a URL original e o endereço `93.184.215.14`, e o resolver é consultado uma única vez

#### Scenario: HTTPS mantém SNI e Host
- **WHEN** o adaptador real conecta ao IP `127.0.0.1` para a URL `https://pinned.test:<porta>/`
- **THEN** o servidor recebe o SNI `pinned.test` e o cabeçalho `Host` `pinned.test:<porta>`, e o certificado é verificado para `pinned.test`

### Requirement: Ferramenta tls_certificate_info
The server SHALL expose a read-only MCP tool named `tls_certificate_info` that receives a `host`, an optional `port` (default 443) and an optional `timeout_seconds` (1-10, default 5), performs a TLS handshake with the already validated IP address using the host as SNI, and returns the probed address, subject, issuer, serial number, `not_before`, `not_after`, `days_until_expiry`, `expired`, DNS and IP SANs, TLS version, `trusted` and `verification_error`.

#### Scenario: Certificado válido
- **WHEN** o agente chama `tls_certificate_info` com `host` = `example.com`, o resolver devolve `93.184.215.14` e o servidor apresenta um certificado confiável que vence em 30 dias
- **THEN** o resultado não é erro e contém `address` = `93.184.215.14`, `port` = 443, `trusted` = true, `expired` = false, `days_until_expiry` = 30 e os SANs do certificado

### Requirement: Certificado inválido é resultado
An untrusted, expired or hostname-mismatched certificate MUST be reported by `tls_certificate_info` as a result with `trusted` = false and the reason in `verification_error`; connection failures and services that do not speak TLS MUST be tool errors.

#### Scenario: Certificado vencido é resultado
- **WHEN** o servidor apresenta um certificado vencido há 3 dias
- **THEN** o resultado não é erro e contém `expired` = true, `days_until_expiry` = -3, `trusted` = false e `verification_error` com o motivo

#### Scenario: Porta sem TLS
- **WHEN** o handshake TLS falha porque o serviço não fala TLS ou a conexão é recusada
- **THEN** o resultado tem `isError` verdadeiro e a mensagem sugere usar `tcp_check` para verificar a porta

#### Scenario: Destino interno bloqueado
- **WHEN** o agente chama `tls_certificate_info` com `host` = `169.254.169.254` e `NETDIAG_ALLOW_PRIVATE` não está definida
- **THEN** o resultado tem `isError` verdadeiro, a mensagem cita `NETDIAG_ALLOW_PRIVATE` e nenhuma conexão é tentada

### Requirement: Allowlist de portas no http_check e no tls_certificate_info
The server MUST apply the `NETDIAG_TCP_PORTS` allowlist to `http_check` and `tls_certificate_info` before any DNS resolution or connection; for `http_check` the checked port is the explicit URL port or 80/443 according to the scheme.

#### Scenario: URL em porta fora da allowlist
- **WHEN** o agente chama `http_check` com `url` = `http://example.com:6379/` e a allowlist padrão está em uso
- **THEN** o resultado tem `isError` verdadeiro, a mensagem cita `NETDIAG_TCP_PORTS`, e nenhuma resolução ou requisição é feita

#### Scenario: Porta padrão do esquema
- **WHEN** a allowlist é `443` e o agente chama `http_check` com `url` = `http://example.com/`
- **THEN** a chamada é recusada porque a porta efetiva é 80

#### Scenario: TLS em porta fora da allowlist
- **WHEN** o agente chama `tls_certificate_info` com `port` = 3306 e a allowlist padrão está em uso
- **THEN** o resultado tem `isError` verdadeiro e nenhuma conexão é feita

## MODIFIED Requirements

### Requirement: Ferramenta http_check
The server SHALL expose a read-only MCP tool named `http_check` that receives an `url` and an optional `timeout_seconds` (default 5), performs a single GET request without following redirects and returns the URL, the IP address that was contacted, the status code, reason, elapsed time in milliseconds and the redirect location when present.

#### Scenario: Site no ar
- **WHEN** o agente chama `http_check` com `url` = `https://example.com/`, o resolver devolve `93.184.215.14` e o servidor responde 200 em 120 ms
- **THEN** o resultado contém `address` = `93.184.215.14`, `status_code` = 200 e `elapsed_ms` = 120

#### Scenario: Erro HTTP é resultado, não falha
- **WHEN** o servidor remoto responde 503
- **THEN** o resultado não é erro e contém `status_code` = 503

#### Scenario: Redirecionamento não é seguido
- **WHEN** o servidor remoto responde 301 com `Location: https://www.example.com/`
- **THEN** o resultado contém `status_code` = 301 e `redirect_location` = `https://www.example.com/` e nenhuma segunda requisição é feita

#### Scenario: Tempo esgotado
- **WHEN** a requisição não termina dentro de `timeout_seconds`
- **THEN** o resultado tem `isError` verdadeiro e a mensagem informa que a verificação HTTP expirou

### Requirement: Descrições e erros orientados ao agente
Each tool SHALL have a description stating what it does, its limits and the blocking policy, SHALL declare the read-only annotation, and every failure MUST be returned as a tool result with `isError` set and an English message explaining the cause and how to fix the call.

#### Scenario: Descoberta de ferramentas
- **WHEN** o cliente MCP lista as ferramentas
- **THEN** recebe `dns_lookup`, `ping`, `tcp_check`, `http_check` e `tls_certificate_info`, cada uma com descrição não vazia, `inputSchema` com descrição de cada parâmetro e `readOnlyHint` verdadeiro

#### Scenario: Erro acionável
- **WHEN** uma chamada falha por entrada inválida
- **THEN** a mensagem contém um exemplo de valor aceito (por exemplo `example.com` ou `https://example.com`)
