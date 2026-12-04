# netdiag-mcp-server

[![CI](https://github.com/LuizH12380/netdiag-mcp-server/actions/workflows/ci.yml/badge.svg)](https://github.com/LuizH12380/netdiag-mcp-server/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-%E2%89%A53.12-blue)
![MCP](https://img.shields.io/badge/MCP-stdio-purple)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

Servidor **MCP (Model Context Protocol)** de exemplo que dá a agentes de IA
(Claude Code, Claude Desktop, Cursor, VS Code etc.) três ferramentas de **diagnóstico
de rede seguras**:

| Ferramenta | O que faz | Parâmetros |
| --- | --- | --- |
| `dns_lookup` | Resolve um nome para endereços IPv4/IPv6 | `host` |
| `ping` | Pacotes enviados/recebidos, perda (%) e latência min/média/máx | `host`, `count` (1–10, padrão 4) |
| `http_check` | Status HTTP, motivo, tempo de resposta e redirecionamento (sem segui-lo) | `url`, `timeout_seconds` (1–10, padrão 5) |

## Por que existe

É um projeto de portfólio para exercitar três práticas:

1. **Integração com IA via MCP** usando o SDK oficial `mcp` 2.x (`MCPServer`, sucessor do
   FastMCP), transporte stdio e saída estruturada (`structuredContent` + `outputSchema`).
2. **Desenho de ferramentas para agentes**: descrições que dizem o que a ferramenta faz,
   seus limites e sua política; schemas com `minimum`/`maximum`/`description` gerados dos
   tipos; anotações `readOnlyHint`; erros devolvidos como resultado (`isError`) com
   mensagens em inglês que dizem **como corrigir** a chamada.
3. **Segurança por padrão** contra o que um agente (ou um prompt injetado) poderia fazer:
   - validação estrita de host/URL antes de qualquer acesso à rede;
   - **nunca** `shell=True`: o `ping` roda com argumentos em lista, sempre contra o IP já
     validado;
   - limites de `count` e `timeout_seconds` (no schema e no núcleo) e tempo total limitado;
   - **bloqueio de destinos não públicos** (privados, loopback, link-local como
     `169.254.169.254`, multicast, reservados, IPv4 mapeado em IPv6…) para evitar SSRF;
     liberável só com `NETDIAG_ALLOW_PRIVATE=1`;
   - `http_check` não segue redirecionamentos (cada salto passa de novo pela política) e
     recusa URLs com credenciais ou esquemas diferentes de `http`/`https`.

Os requisitos estão escritos como spec OpenSpec com cenários testáveis em
[`openspec/specs/mcp-network-tools/spec.md`](openspec/specs/mcp-network-tools/spec.md).

## Instalação e registro em clientes MCP

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e, para a ferramenta `ping`, o comando
`ping` do sistema (pacote `iputils-ping` no Debian/Ubuntu). Testado em Linux.

### Claude Code

```bash
claude mcp add netdiag -- uvx --from git+https://github.com/LuizH12380/netdiag-mcp-server netdiag-mcp
```

Para permitir destinos da rede local (por exemplo, diagnosticar o roteador de casa):

```bash
claude mcp add netdiag -e NETDIAG_ALLOW_PRIVATE=1 -- uvx --from git+https://github.com/LuizH12380/netdiag-mcp-server netdiag-mcp
```

`uvx` é o atalho de `uv tool run`; se só tiver o `uv`, use
`claude mcp add netdiag -- uv tool run --from git+https://github.com/LuizH12380/netdiag-mcp-server netdiag-mcp`.

Depois, `claude mcp list` deve mostrar `netdiag` conectado, e o `/mcp` dentro do Claude
Code lista as três ferramentas.

### Claude Desktop, Cursor, VS Code e outros clientes

A maioria dos clientes aceita o formato `mcpServers` (Claude Desktop:
`claude_desktop_config.json`; Cursor: `.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "netdiag": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/LuizH12380/netdiag-mcp-server",
        "netdiag-mcp"
      ],
      "env": { "NETDIAG_ALLOW_PRIVATE": "0" }
    }
  }
}
```

No VS Code (`.vscode/mcp.json`) a chave é `servers` e cada servidor leva `"type": "stdio"`
com os mesmos `command`/`args`.

Para inspecionar o servidor interativamente:

```bash
npx @modelcontextprotocol/inspector uvx --from git+https://github.com/LuizH12380/netdiag-mcp-server netdiag-mcp
```

## Exemplos de uso

Peça ao agente em linguagem natural, por exemplo: *"o example.com está no ar? e qual a
latência até 1.1.1.1?"*. O agente chama as ferramentas e recebe resultados estruturados
como estes (valores ilustrativos):

```jsonc
// dns_lookup {"host": "example.com"}
{ "host": "example.com", "addresses": ["93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c"] }

// ping {"host": "1.1.1.1", "count": 2}
{ "host": "1.1.1.1", "address": "1.1.1.1", "transmitted": 2, "received": 2,
  "packet_loss_percent": 0.0, "rtt_min_ms": 22.1, "rtt_avg_ms": 23.5, "rtt_max_ms": 24.8 }

// http_check {"url": "https://example.com/"}
{ "url": "https://example.com/", "status_code": 200, "reason": "OK",
  "elapsed_ms": 87.1, "redirect_location": null }
```

E erros acionáveis (resultado com `isError: true`):

```text
// ping {"host": "example.com; rm -rf ~"}
Invalid host 'example.com; rm -rf ~': expected dot-separated labels of letters, digits and
hyphens (...). Use a hostname like 'example.com' or an IP address like '8.8.8.8'.

// http_check {"url": "http://169.254.169.254/"}
Destination '169.254.169.254' is blocked: it resolves to non-public address 169.254.169.254
(link-local). This server only probes public Internet addresses by default; the server
operator can set NETDIAG_ALLOW_PRIVATE=1 to allow private, loopback and link-local targets.
```

Também dá para usar o cliente do SDK direto em Python:

```python
import anyio
from mcp import Client
from mcp.client.stdio import StdioServerParameters


async def main():
    params = StdioServerParameters(command="uv", args=["run", "netdiag-mcp"])
    async with Client(params) as client:
        result = await client.call_tool("http_check", {"url": "https://example.com/"})
        print(result.structured_content)


anyio.run(main)
```

## Configuração

| Variável | Padrão | Efeito |
| --- | --- | --- |
| `NETDIAG_ALLOW_PRIVATE` | desligada | `1`, `true`, `yes` ou `on` liberam destinos não públicos. Qualquer outro valor mantém o bloqueio (falha segura). |

## Desenvolvimento

```bash
git clone https://github.com/LuizH12380/netdiag-mcp-server
cd netdiag-mcp-server
uv sync                      # cria .venv com dependências de desenvolvimento
uv run pytest                # testes (nenhum acessa a rede externa)
uv run ruff check . && uv run ruff format --check .
uv run netdiag-mcp           # sobe o servidor em stdio (Ctrl+C para sair)
openspec validate --all --strict
```

Os testes seguem TDD e usam dublês para resolver DNS, executor de subprocess, cliente HTTP
e relógio. O servidor é testado de ponta a ponta com o cliente oficial do SDK
(`mcp.Client`) tanto **in-memory** quanto via **stdio** (subprocesso real, usando só IPs
literais). Os adaptadores reais de `urllib`/`subprocess` são testados contra um servidor
HTTP local em `127.0.0.1`.

## Estrutura

```text
.
├── src/netdiag_mcp_server/
│   ├── validation.py   # formato de host/URL e limites (sem rede)
│   ├── policy.py       # classificação de IPs e bloqueio de destinos não públicos
│   ├── probes.py       # NetDiag: DNS, ping e HTTP com dependências injetáveis
│   ├── models.py       # resultados estruturados (Pydantic -> outputSchema)
│   ├── errors.py       # hierarquia de erros com mensagens para o agente
│   ├── server.py       # adaptação para MCPServer (ferramentas, descrições, ToolError)
│   └── __main__.py     # python -m netdiag_mcp_server
├── tests/              # unidade, adaptadores locais, servidor in-memory e stdio
├── openspec/           # specs vivas e changes (SDD com OpenSpec)
├── docs/adr/           # decisões de arquitetura
└── .github/workflows/  # CI: ruff, pytest (3.12/3.13), openspec validate
```

## Documentação de decisões

- ADRs: [`docs/adr/`](docs/adr/README.md) — começando por
  [0001 — Escolha de stack e núcleo próprio](docs/adr/0001-escolha-de-stack.md).
- OpenSpec: [`openspec/`](openspec/) — spec viva em
  [`openspec/specs/mcp-network-tools/`](openspec/specs/mcp-network-tools/spec.md) e
  histórico em [`openspec/changes/archive/`](openspec/changes/archive/).

## Roadmap

- [ ] Reaproveitar a API do [`netdiag-cli`](https://github.com/LuizH12380/netdiag-cli)
  como dependência (ver ADR 0001).
- [ ] Fixar o IP validado na conexão HTTP para eliminar a janela de DNS rebinding.
- [ ] Novas ferramentas: `tcp_port_check`, `tls_certificate_info`, `traceroute`.
- [ ] Suporte a macOS/Windows no `ping` e publicação no PyPI.

## Licença

[MIT](LICENSE) © 2026 Luiz Henrique de Jesus
