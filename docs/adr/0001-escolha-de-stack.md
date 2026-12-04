# ADR 0001 — Escolha de stack e núcleo de diagnóstico próprio

- **Status:** Aceito
- **Data:** 2026-12-04

## Contexto

O `netdiag-mcp-server` é um servidor MCP (Model Context Protocol) de exemplo que dá
a agentes de IA três ferramentas de diagnóstico de rede: `dns_lookup`, `ping` e
`http_check`. O foco do projeto é exercitar integração com IA, desenho de ferramentas
para agentes (descrições claras, schemas tipados, erros acionáveis) e segurança
(validação de entrada, ausência de injeção de comando, bloqueio de SSRF para a rede
interna).

Precisamos de uma stack que:

- tenha SDK MCP oficial e mantido, com transporte stdio (o mais usado por clientes
  como Claude Code, Claude Desktop, Cursor e VS Code);
- gere o JSON Schema das ferramentas a partir de tipos, evitando divergência entre
  código e contrato;
- permita testar o servidor de ponta a ponta sem rede (cliente in-memory);
- seja fácil de instalar com um único comando (`uvx`).

Existe um repositório irmão, `netdiag-cli`
(<https://github.com/LuizH12380/netdiag-cli>), sendo criado em paralelo com uma API
Python reutilizável de diagnóstico. Ele ainda pode não estar publicado nem estável.

## Decisão

- **Python ≥ 3.12** com **uv** para ambiente, lockfile, build (`uv_build`) e execução
  (`uvx`).
- **SDK oficial `mcp` 2.x** usando `MCPServer` (sucessor do antigo `FastMCP`):
  ferramentas declaradas com type hints + `pydantic.Field`, saída estruturada via
  modelos Pydantic, `ToolError` para erros que o agente consegue corrigir e
  `ToolAnnotations` (`read_only_hint`, `open_world_hint`).
- **Transporte stdio** como único transporte nesta versão.
- **pytest** para testes (incluindo `mcp.Client(server)` in-memory) e **ruff** para
  lint/format (com regras `S`/bandit habilitadas).
- **Núcleo próprio mínimo** (`validation`, `policy`, `probes`) dentro deste repo, sem
  depender do `netdiag-cli`. Todo efeito colateral (resolver DNS, executor de
  subprocess, cliente HTTP, relógio) é injetável.
- **Plano:** quando o `netdiag-cli` publicar uma API estável (versão marcada), abrir
  uma change OpenSpec (ex.: `reuse-netdiag-cli-core`) para substituir as sondas do
  núcleo pela biblioteca do `netdiag-cli`, mantendo neste repo a camada MCP e a
  política de segurança (validação + bloqueio de destinos), que são específicas do
  uso por agentes.

## Alternativas consideradas

- **TypeScript + `@modelcontextprotocol/sdk`:** SDK de referência e maduro, mas o
  ecossistema de diagnóstico e o projeto irmão estão em Python; manteria duas stacks.
- **FastMCP 2.x/3.x (pacote `fastmcp` independente):** mais recursos, porém é uma
  dependência de terceiros; o SDK oficial já cobre o necessário.
- **Depender do `netdiag-cli` já nesta versão:** reduziria duplicação, mas acopla o
  lançamento a um repo que ainda pode não existir; adiado para uma próxima change.
- **Transporte Streamable HTTP:** útil para uso remoto, mas exigiria autenticação e
  amplia a superfície de ataque; fora do escopo inicial.
- **`httpx`/`dnspython`/`icmplib`:** bibliotecas melhores para cada sonda, mas a
  biblioteca padrão (`socket`, `urllib`, `subprocess` + `ping` do sistema) basta para
  a fatia mínima e mantém zero dependências além do SDK.

## Consequências

- Instalação com um comando (`uvx --from git+... netdiag-mcp`) e schemas gerados
  automaticamente a partir dos tipos.
- O `ping` depende do binário `ping` do sistema (iputils/BSD); a saída é parseada e
  o erro é claro quando o binário não existe.
- Há duplicação temporária de lógica de diagnóstico com o `netdiag-cli`, aceita
  conscientemente e com plano de remoção.
- O SDK `mcp` 2.x ainda evolui; a dependência é fixada em `>=2.3,<3` e o `uv.lock`
  garante builds reprodutíveis.
