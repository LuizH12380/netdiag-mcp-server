# mcp-network-tools Specification

## Purpose

Oferecer a agentes de IA, via MCP, ferramentas somente-leitura de diagnóstico de rede (`dns_lookup`, `ping`, `http_check`) com saída estruturada, validação estrita de entrada, limites de custo, bloqueio por padrão de destinos não públicos e mensagens de erro acionáveis.

## Requirements

### Requirement: Ferramenta dns_lookup
The server SHALL expose a read-only MCP tool named `dns_lookup` that receives a `host` and returns the host and the list of resolved IPv4/IPv6 addresses, without duplicates and in resolver order.

#### Scenario: Nome resolvido com sucesso
- **WHEN** o agente chama `dns_lookup` com `host` = `example.com` e o resolver devolve `93.184.215.14` e `2606:2800:21f:cb07:6820:80da:af6b:8b2c`
- **THEN** o resultado estruturado contém `host` = `example.com` e `addresses` com os dois endereços nessa ordem

#### Scenario: Nome inexistente
- **WHEN** o agente chama `dns_lookup` com um nome que o resolver não consegue resolver
- **THEN** o resultado tem `isError` verdadeiro e a mensagem começa com `Could not resolve host`

### Requirement: Ferramenta ping
The server SHALL expose a read-only MCP tool named `ping` that receives a `host` and an optional `count` (default 4) and returns the probed address, packets transmitted and received, packet loss percentage and round-trip times (min/avg/max in milliseconds, null when no reply was received).

#### Scenario: Host responde
- **WHEN** o agente chama `ping` com `host` = `8.8.8.8` e `count` = 3 e o `ping` do sistema relata 3 transmitidos, 3 recebidos e rtt `10.1/12.5/15.0`
- **THEN** o resultado contém `transmitted` = 3, `received` = 3, `packet_loss_percent` = 0 e `rtt_avg_ms` = 12.5

#### Scenario: Host não responde
- **WHEN** o `ping` do sistema relata 4 transmitidos e 0 recebidos
- **THEN** o resultado não é erro e contém `packet_loss_percent` = 100 e latências nulas

#### Scenario: Binário ping ausente
- **WHEN** o executável `ping` não existe no sistema
- **THEN** o resultado tem `isError` verdadeiro e a mensagem explica que o comando `ping` não está disponível no servidor

### Requirement: Ferramenta http_check
The server SHALL expose a read-only MCP tool named `http_check` that receives an `url` and an optional `timeout_seconds` (default 5), performs a single GET request without following redirects and returns the status code, reason, elapsed time in milliseconds and the redirect location when present.

#### Scenario: Site no ar
- **WHEN** o agente chama `http_check` com `url` = `https://example.com/` e o servidor responde 200 em 120 ms
- **THEN** o resultado contém `status_code` = 200 e `elapsed_ms` = 120

#### Scenario: Erro HTTP é resultado, não falha
- **WHEN** o servidor remoto responde 503
- **THEN** o resultado não é erro e contém `status_code` = 503

#### Scenario: Redirecionamento não é seguido
- **WHEN** o servidor remoto responde 301 com `Location: https://www.example.com/`
- **THEN** o resultado contém `status_code` = 301 e `redirect_location` = `https://www.example.com/` e nenhuma segunda requisição é feita

#### Scenario: Tempo esgotado
- **WHEN** a requisição não termina dentro de `timeout_seconds`
- **THEN** o resultado tem `isError` verdadeiro e a mensagem informa que a verificação HTTP expirou

### Requirement: Validação de host e URL
The server MUST reject any `host` that is not an ASCII hostname (labels of letters, digits and hyphens, not starting or ending with a hyphen, at most 253 characters) or a valid IPv4/IPv6 literal, and MUST reject any `url` that does not use the `http` or `https` scheme, contains user credentials, has an invalid host or exceeds 2048 characters, before any network access.

#### Scenario: Tentativa de injeção de comando
- **WHEN** o agente chama `ping` com `host` = `example.com; rm -rf ~`
- **THEN** o resultado tem `isError` verdadeiro, a mensagem começa com `Invalid host` e nenhum processo é executado

#### Scenario: Host começando com hífen
- **WHEN** o agente chama `ping` com `host` = `-f`
- **THEN** o resultado tem `isError` verdadeiro e nenhum processo é executado

#### Scenario: Esquema não permitido
- **WHEN** o agente chama `http_check` com `url` = `file:///etc/passwd`
- **THEN** o resultado tem `isError` verdadeiro e a mensagem informa que apenas `http` e `https` são aceitos

#### Scenario: URL com credenciais
- **WHEN** o agente chama `http_check` com `url` = `https://user:secret@example.com/`
- **THEN** o resultado tem `isError` verdadeiro e nenhuma requisição é feita

### Requirement: Limites de count e timeout
The server MUST accept `count` only between 1 and 10 and `timeout_seconds` only between 1 and 10, MUST publish these bounds in the tool input schema and MUST bound the total execution time of every probe.

#### Scenario: Count acima do limite
- **WHEN** o agente chama `ping` com `count` = 1000
- **THEN** a chamada é rejeitada com `isError` verdadeiro e nenhum processo é executado

#### Scenario: Limites visíveis no schema
- **WHEN** o cliente lista as ferramentas
- **THEN** o schema de `ping.count` tem `minimum` 1 e `maximum` 10 e o de `http_check.timeout_seconds` tem `minimum` 1 e `maximum` 10

#### Scenario: Ping travado
- **WHEN** o processo `ping` não termina dentro do tempo total calculado
- **THEN** o processo é interrompido e o resultado tem `isError` verdadeiro informando o tempo esgotado

### Requirement: Bloqueio de destinos não públicos
The server MUST, by default, refuse any probe whose target resolves to at least one non-global address (private, loopback, link-local, shared, reserved, documentation, unspecified or multicast, including IPv4-mapped IPv6), and SHALL allow such targets only when the environment variable `NETDIAG_ALLOW_PRIVATE` is set to `1`, `true`, `yes` or `on`.

#### Scenario: Loopback bloqueado por padrão
- **WHEN** o agente chama `http_check` com `url` = `http://127.0.0.1:8080/` e `NETDIAG_ALLOW_PRIVATE` não está definida
- **THEN** o resultado tem `isError` verdadeiro, a mensagem cita o endereço bloqueado e a variável `NETDIAG_ALLOW_PRIVATE`, e nenhuma requisição é feita

#### Scenario: Nome que resolve para rede interna
- **WHEN** o agente chama `ping` com um nome cujo resolver devolve `10.0.0.5`
- **THEN** o resultado tem `isError` verdadeiro e nenhum processo é executado

#### Scenario: Resposta DNS mista
- **WHEN** um nome resolve para `8.8.8.8` e `192.168.1.10`
- **THEN** o destino é bloqueado

#### Scenario: Liberação explícita
- **WHEN** `NETDIAG_ALLOW_PRIVATE` = `1` e o agente chama `ping` com `host` = `192.168.1.1`
- **THEN** o ping é executado normalmente

#### Scenario: Valor inválido mantém bloqueio
- **WHEN** `NETDIAG_ALLOW_PRIVATE` = `talvez`
- **THEN** destinos não públicos continuam bloqueados

### Requirement: Execução de processos sem shell
The server MUST NOT invoke a shell to run external commands; the `ping` command SHALL be executed with an argument list whose target is the already validated IP address.

#### Scenario: Argumentos em lista
- **WHEN** o agente chama `ping` com `host` = `dns.google` resolvido para `8.8.8.8` e `count` = 2
- **THEN** o executor recebe exatamente `["ping", "-n", "-c", "2", "-W", "2", "8.8.8.8"]` sem `shell=True`

### Requirement: Descrições e erros orientados ao agente
Each tool SHALL have a description stating what it does, its limits and the blocking policy, SHALL declare the read-only annotation, and every failure MUST be returned as a tool result with `isError` set and an English message explaining the cause and how to fix the call.

#### Scenario: Descoberta de ferramentas
- **WHEN** o cliente MCP lista as ferramentas
- **THEN** recebe `dns_lookup`, `ping` e `http_check`, cada uma com descrição não vazia, `inputSchema` com descrição de cada parâmetro e `readOnlyHint` verdadeiro

#### Scenario: Erro acionável
- **WHEN** uma chamada falha por entrada inválida
- **THEN** a mensagem contém um exemplo de valor aceito (por exemplo `example.com` ou `https://example.com`)
