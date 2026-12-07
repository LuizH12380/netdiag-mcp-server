## ADDED Requirements

### Requirement: Ferramenta tcp_check
The server SHALL expose a read-only MCP tool named `tcp_check` that receives a `host`, a `port` and an optional `timeout_seconds` (1-10, default 5), attempts a single TCP handshake to the already validated IP address and returns the host, the probed address, the port, a `status` (`open`, `refused`, `timeout` or `unreachable`), the connection time in milliseconds when open and a detail message otherwise. A closed, filtered or unreachable port MUST be reported as a result, not as a tool error.

#### Scenario: Porta aberta
- **WHEN** o agente chama `tcp_check` com `host` = `example.com` e `port` = 443, o resolver devolve `93.184.215.14` e o handshake termina em 30 ms
- **THEN** o resultado não é erro e contém `address` = `93.184.215.14`, `status` = `open` e `elapsed_ms` = 30

#### Scenario: Conexão recusada
- **WHEN** o destino responde ao handshake com recusa (RST)
- **THEN** o resultado não é erro e contém `status` = `refused` e `elapsed_ms` nulo

#### Scenario: Porta filtrada
- **WHEN** o handshake não termina dentro de `timeout_seconds`
- **THEN** o resultado não é erro e contém `status` = `timeout`

#### Scenario: Conexão ao IP validado
- **WHEN** o agente chama `tcp_check` com um nome que resolve para `8.8.8.8`
- **THEN** o conector recebe o endereço `8.8.8.8` (e não o nome), sem nova resolução DNS

#### Scenario: Destino interno bloqueado
- **WHEN** o agente chama `tcp_check` com `host` = `169.254.169.254` e `port` = 80 e `NETDIAG_ALLOW_PRIVATE` não está definida
- **THEN** o resultado tem `isError` verdadeiro, a mensagem cita `NETDIAG_ALLOW_PRIVATE` e nenhuma conexão é tentada

### Requirement: Allowlist de portas TCP
The server MUST refuse `tcp_check` calls whose `port` is not in the allowlist before any DNS resolution or connection, SHALL read the allowlist from the environment variable `NETDIAG_TCP_PORTS` as comma-separated ports and `start-end` ranges between 1 and 65535, SHALL use the default allowlist `22,25,53,80,110,143,443,465,587,993,995,8080,8443` when the variable is unset or empty, and MUST fail to start when the variable is malformed instead of falling back to a wider list.

#### Scenario: Porta fora da allowlist
- **WHEN** o agente chama `tcp_check` com `port` = 3306 e a allowlist padrão está em uso
- **THEN** o resultado tem `isError` verdadeiro, a mensagem lista as portas permitidas e cita `NETDIAG_TCP_PORTS`, e nenhuma resolução ou conexão é feita

#### Scenario: Allowlist com faixa
- **WHEN** `NETDIAG_TCP_PORTS` = `443, 8000-8100` e o agente chama `tcp_check` com `port` = 8050
- **THEN** a conexão é tentada normalmente

#### Scenario: Valor inválido impede a inicialização
- **WHEN** `NETDIAG_TCP_PORTS` = `80,abc` ou contém uma porta fora de 1-65535
- **THEN** o servidor não inicia e informa qual valor é inválido

## MODIFIED Requirements

### Requirement: Descrições e erros orientados ao agente
Each tool SHALL have a description stating what it does, its limits and the blocking policy, SHALL declare the read-only annotation, and every failure MUST be returned as a tool result with `isError` set and an English message explaining the cause and how to fix the call.

#### Scenario: Descoberta de ferramentas
- **WHEN** o cliente MCP lista as ferramentas
- **THEN** recebe `dns_lookup`, `ping`, `tcp_check` e `http_check`, cada uma com descrição não vazia, `inputSchema` com descrição de cada parâmetro e `readOnlyHint` verdadeiro

#### Scenario: Erro acionável
- **WHEN** uma chamada falha por entrada inválida
- **THEN** a mensagem contém um exemplo de valor aceito (por exemplo `example.com` ou `https://example.com`)
