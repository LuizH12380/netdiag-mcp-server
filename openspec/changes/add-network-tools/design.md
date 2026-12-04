# Design

## Context

Ver proposal.md (Why) e `docs/adr/0001-escolha-de-stack.md`. O servidor roda localmente
via stdio, iniciado pelo cliente MCP, com os privilégios do usuário. A ameaça principal
é um agente (ou um prompt injetado no contexto do agente) usar as ferramentas para
executar comandos, sondar a rede interna ou travar o processo com parâmetros abusivos.

## Goals / Non-Goals

**Goals:**
- Três ferramentas pequenas, com descrições e schemas que orientem o modelo.
- Saída estruturada (`structuredContent`) além de texto.
- Segurança por padrão: validação, limites, bloqueio de destinos não públicos, sem shell.
- Núcleo testável sem rede: resolver, executor de subprocess, cliente HTTP e relógio
  injetáveis.

**Non-Goals:**
- Transporte HTTP/remoto e autenticação.
- Sondas avançadas (traceroute, TCP connect, TLS, MTR).
- Nomes internacionalizados (IDN).
- Garantia absoluta contra DNS rebinding em `http_check` (ver riscos).

## Decisions

- **Camadas:** `validation.py` (formato de host/URL e limites) → `policy.py`
  (classificação de IPs e regra de bloqueio) → `probes.py` (DNS, ping, HTTP com
  dependências injetáveis) → `server.py` (adaptação para `MCPServer`, conversão de
  `NetdiagError` em `ToolError`). Só `server.py` conhece o SDK MCP.
- **Regra de destino:** um destino é permitido somente se **todos** os endereços
  resolvidos forem globais (`ipaddress.ip_address(...).is_global` e não multicast;
  endereços IPv4 mapeados em IPv6 são avaliados pelo IPv4). Exigir "todos" evita que
  uma resposta DNS mista leve a sonda ao endereço interno. A mesma regra vale para as
  três ferramentas, inclusive `dns_lookup`, para não vazar endereços internos ao agente.
- **Configuração:** `NETDIAG_ALLOW_PRIVATE` aceita `1`, `true`, `yes`, `on`
  (sem diferenciar maiúsculas); qualquer outro valor mantém o bloqueio (falha segura).
- **Ping:** resolve e valida primeiro; executa
  `["ping", "-n", "-c", <count>, "-W", <2>, <ip>]` com `shell=False` e timeout total
  `count + 2 + 5` segundos. Pingar o IP validado (e não o nome) elimina a janela entre
  checagem e uso. Perda de 100% é um resultado válido (não erro).
- **HTTP:** `urllib` da biblioteca padrão, método `GET`, sem seguir redirecionamentos
  (o `Location` é devolvido para o agente decidir a próxima chamada, que passará de novo
  pela política). Corpo não é lido. Status 4xx/5xx são resultados, não erros.
- **Limites:** `count` 1–10 (padrão 4); `timeout_seconds` 1–10 (padrão 5); host até
  253 caracteres; URL até 2048 caracteres. Limites aparecem no JSON Schema
  (`minimum`/`maximum`) e são revalidados no núcleo.
- **Erros:** hierarquia `NetdiagError` → `InvalidInputError`,
  `BlockedDestinationError`, `ResolutionError`, `ProbeError`. O servidor converte em
  `ToolError` (resultado com `isError: true`) com mensagem em inglês que diz o que deu
  errado e como corrigir.

## Risks / Trade-offs

- [DNS rebinding em `http_check`: `urllib` resolve o nome de novo após a checagem] →
  mitigado parcialmente (TTL baixo ainda é possível); documentado; próxima change pode
  fixar o IP na conexão.
- [`ping` depende do binário do sistema e do formato iputils/BSD] → parser cobre os
  dois formatos de resumo; erro claro se o binário não existir.
- [`getaddrinfo` não tem timeout próprio] → aceito nesta versão; o cliente MCP tem
  timeout por chamada.
- [Duplicação com `netdiag-cli`] → plano de reaproveitamento no ADR 0001.
