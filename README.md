# netdiag-mcp-server

[![CI](https://github.com/LuizH12380/netdiag-mcp-server/actions/workflows/ci.yml/badge.svg)](https://github.com/LuizH12380/netdiag-mcp-server/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/LuizH12380/netdiag-mcp-server)](https://github.com/LuizH12380/netdiag-mcp-server/releases)
![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)
![MCP](https://img.shields.io/badge/MCP-stdio-purple)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

Servidor **MCP (Model Context Protocol)** que dá a agentes de IA (Claude Code, Claude
Desktop, Cursor, VS Code etc.) ferramentas de **diagnóstico de rede seguras** e um
**roteiro de diagnóstico guiado**.

## Destaques

- **4 ferramentas somente-leitura** com saída estruturada: `dns_lookup`, `ping`,
  `tcp_check` e `http_check`.
- **Prompt `guided_diagnosis` + resources MCP** que ensinam o agente a encadear
  dns → ping → tcp → http e a interpretar o resultado combinado.
- **Segurança por padrão:** bloqueio de destinos internos (SSRF), allowlist de portas
  TCP, nada de `shell=True`, limites de tempo e quantidade, conexão sempre ao IP já
  validado.
- **Desenvolvido com SDD + TDD:** requisitos em [OpenSpec](openspec/specs/) com cenários
  testáveis, decisões em [ADRs](docs/adr/README.md), testes sem rede externa e CI com
  ruff, pytest (Python 3.12 e 3.13) e `openspec validate --strict`.

| Ferramenta | O que faz | Parâmetros |
| --- | --- | --- |
| `dns_lookup` | Resolve um nome para endereços IPv4/IPv6 | `host` |
| `ping` | Pacotes enviados/recebidos, perda (%) e latência min/média/máx | `host`, `count` (1–10, padrão 4) |
| `tcp_check` | Handshake TCP: `open`, `refused`, `timeout` ou `unreachable` e tempo de conexão | `host`, `port` (allowlist), `timeout_seconds` (1–10, padrão 5) |
| `http_check` | Status HTTP, motivo, tempo de resposta e redirecionamento (sem segui-lo) | `url`, `timeout_seconds` (1–10, padrão 5) |

| Prompt / resource | Conteúdo |
| --- | --- |
| prompt `guided_diagnosis(target)` | Roteiro para um host, IP ou URL: ordem das chamadas, quando parar e como interpretar combinações (ex.: ping 100% de perda + TCP aberto = ICMP filtrado) |
| `netdiag://guides/diagnosis` | O mesmo roteiro em Markdown, sem alvo fixo |
| `netdiag://policy` | Política efetiva em JSON: destinos privados liberados? quais portas TCP? |

## Arquitetura

```mermaid
flowchart LR
    Agent["Agente de IA<br/>(Claude Code, Desktop, Cursor...)"] -- "MCP via stdio" --> Server

    subgraph Server["netdiag-mcp-server"]
        direction LR
        S["server.py<br/>ferramentas, prompt, resources<br/>(MCPServer)"] --> G["guide.py<br/>roteiro dns→ping→tcp→http"]
        S --> N["probes.py<br/>NetDiag"]
        N --> V["validation.py<br/>host, URL, porta, limites"]
        N --> P["policy.py<br/>destinos públicos + allowlist de portas"]
        N --> A["adaptadores injetáveis<br/>getaddrinfo · ping · socket · urllib · relógio"]
    end

    A -- "somente IPs aprovados" --> Internet(("Internet"))
```

Cada chamada segue a mesma sequência: **validar entrada → checar allowlist de portas →
resolver → aplicar a política de destinos → sondar o IP aprovado com timeout**. Só
`server.py` conhece o SDK MCP; o núcleo é Python puro e testado com dublês.

## Por que existe

Projeto de portfólio para exercitar três práticas:

1. **Integração com IA via MCP** com o SDK oficial `mcp` 2.x (`MCPServer`), transporte
   stdio, saída estruturada (`structuredContent` + `outputSchema`), **prompts** e
   **resources**.
2. **Desenho de ferramentas para agentes:** descrições que dizem o que a ferramenta faz,
   seus limites e sua política; schemas com `minimum`/`maximum` gerados dos tipos;
   anotação `readOnlyHint`; erros com `isError` e mensagens em inglês que dizem **como
   corrigir** a chamada; resultados "negativos" (porta fechada, 100% de perda, HTTP 503)
   tratados como dados, não como falha.
3. **Segurança por padrão** contra o que um agente (ou um prompt injetado) poderia fazer:
   - validação estrita de host/URL/porta antes de qualquer acesso à rede;
   - **nunca** `shell=True`: o `ping` roda com argumentos em lista, contra o IP validado;
   - **bloqueio de destinos não públicos** (privados, loopback, link-local como
     `169.254.169.254`, multicast, reservados, IPv4 mapeado em IPv6…), liberável só com
     `NETDIAG_ALLOW_PRIVATE=1`;
   - `tcp_check` só em portas da allowlist (`NETDIAG_TCP_PORTS`) e conectando ao IP já
     aprovado (sem segunda resolução DNS);
   - o alvo do prompt `guided_diagnosis` é validado antes de entrar no texto, para não
     servir de canal de injeção de instruções;
   - `http_check` não segue redirecionamentos e recusa credenciais na URL e esquemas
     diferentes de `http`/`https`.

## Instalação e configuração em clientes MCP

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e, para a ferramenta `ping`, o comando
`ping` do sistema (pacote `iputils-ping` no Debian/Ubuntu). Testado em Linux.

### Claude Code

Direto do GitHub (sem clonar):

```bash
claude mcp add netdiag -- uvx --from git+https://github.com/LuizH12380/netdiag-mcp-server netdiag-mcp
```

`uvx` é o atalho de `uv tool run`; se o seu `uv` não instalou o `uvx`, troque
`uvx` por `uv tool run` no comando.

A partir de um clone local, com `uv run` (útil durante o desenvolvimento):

```bash
git clone https://github.com/LuizH12380/netdiag-mcp-server ~/netdiag-mcp-server
claude mcp add netdiag -- uv run --directory ~/netdiag-mcp-server netdiag-mcp
```

Com variáveis de configuração (ex.: diagnosticar o roteador de casa e liberar a porta
do SSH alternativo):

```bash
claude mcp add netdiag \
  -e NETDIAG_ALLOW_PRIVATE=1 -e NETDIAG_TCP_PORTS=22,80,443,2222 \
  -- uv run --directory ~/netdiag-mcp-server netdiag-mcp
```

Depois, `claude mcp list` mostra `netdiag` conectado, `/mcp` lista as ferramentas e o
prompt vira o comando `/mcp__netdiag__guided_diagnosis example.com`.

### Claude Desktop (e outros clientes com `mcpServers`)

No `claude_desktop_config.json` (Cursor: `.cursor/mcp.json`). Este é o arquivo usado no
teste da [conversa de exemplo](#exemplo-de-conversa) abaixo, trocando o caminho pelo do
seu clone (caminho absoluto):

```json
{
  "mcpServers": {
    "netdiag": {
      "command": "uv",
      "args": ["run", "--directory", "/home/voce/netdiag-mcp-server", "netdiag-mcp"],
      "env": {
        "NETDIAG_ALLOW_PRIVATE": "0",
        "NETDIAG_TCP_PORTS": "22,25,53,80,110,143,443,465,587,993,995,8080,8443"
      }
    }
  }
}
```

Sem clone, use `"command": "uvx"` e
`"args": ["--from", "git+https://github.com/LuizH12380/netdiag-mcp-server", "netdiag-mcp"]`.
No VS Code (`.vscode/mcp.json`) a chave é `servers` e cada servidor leva
`"type": "stdio"` com os mesmos `command`/`args`.

Para testar o mesmo arquivo sem alterar a configuração global do Claude Code:

```bash
claude -p "O example.com está no ar?" --mcp-config mcp.json --strict-mcp-config \
  --allowedTools mcp__netdiag__dns_lookup mcp__netdiag__ping mcp__netdiag__tcp_check mcp__netdiag__http_check
```

Para inspecionar ferramentas, prompt e resources interativamente:

```bash
npx @modelcontextprotocol/inspector uv run --directory ~/netdiag-mcp-server netdiag-mcp
```

### Variáveis de ambiente

| Variável | Padrão | Efeito |
| --- | --- | --- |
| `NETDIAG_ALLOW_PRIVATE` | desligada | `1`, `true`, `yes` ou `on` liberam destinos não públicos. Qualquer outro valor mantém o bloqueio (falha segura). |
| `NETDIAG_TCP_PORTS` | `22,25,53,80,110,143,443,465,587,993,995,8080,8443` | Portas e faixas permitidas no `tcp_check` (ex.: `22,443,8000-8100`). Não há curinga: para liberar tudo, escreva `1-65535`. Valor inválido impede o servidor de subir, com mensagem clara. |

## Exemplo de conversa

Conversa real com o Claude Code (`claude -p` com o `mcp.json` acima), em 2026-12-07,
numa conexão doméstica lenta no momento do teste:

> **Usuário:** O example.com está no ar? Use o diagnóstico guiado do netdiag: chame
> dns_lookup, ping, tcp_check e http_check nessa ordem e me dê o veredito.

Chamadas feitas pelo agente e resultados devolvidos pelo servidor:

```jsonc
// dns_lookup {"host": "example.com"}
{"host":"example.com","addresses":["2606:4700:10::6814:179a","2606:4700:10::ac42:93f3","172.66.147.243","104.20.23.154"]}
// ping {"host": "example.com"}
{"host":"example.com","address":"2606:4700:10::6814:179a","transmitted":4,"received":4,"packet_loss_percent":0,"rtt_min_ms":106.543,"rtt_avg_ms":554.103,"rtt_max_ms":1112.227}
// tcp_check {"host": "example.com", "port": 443}
{"host":"example.com","address":"2606:4700:10::ac42:93f3","port":443,"status":"open","elapsed_ms":1527.1,"detail":null}
// http_check {"url": "https://example.com/"}
{"url":"https://example.com/","status_code":200,"reason":"OK","elapsed_ms":839.8,"redirect_location":null}
```

> **Claude:** **Veredito: o example.com está no ar.** Ele responde, mas a latência está
> alta e varia bastante.
>
> | Etapa | Resultado |
> |---|---|
> | `dns_lookup` | Resolve para 2 IPv4 e 2 IPv6 (Cloudflare) |
> | `ping` | 4/4 pacotes, 0% de perda, RTT de 106 a 1112 ms (média de 554 ms) |
> | `tcp_check` :443 | Porta aberta, conexão em 1527 ms |
> | `http_check` | `200 OK` em 840 ms, sem redirecionamento |
>
> O site funciona. A lentidão deve estar no seu caminho de rede ou na rota IPv6, porque o
> ping e a conexão saíram pelo IPv6, e não no servidor. Se quiser confirmar, rode o ping de
> novo usando o IPv4 (`104.20.23.154`) e compare.

No modo `-p` o Claude Code não invoca prompts MCP; no modo interativo, use
`/mcp__netdiag__guided_diagnosis example.com` para carregar o roteiro completo.

## Exemplos de uso (cliente Python, saída real)

Script com o cliente oficial do SDK, subindo o servidor com `uv run netdiag-mcp`:

```python
import anyio
from mcp import Client
from mcp.client.stdio import StdioServerParameters


async def main():
    params = StdioServerParameters(command="uv", args=["run", "netdiag-mcp"])
    async with Client(params) as client:
        result = await client.call_tool("tcp_check", {"host": "example.com", "port": 443})
        print(result.structured_content)


anyio.run(main)
```

Saída real de uma execução em 2026-12-07 (mesma rede lenta do exemplo acima):

```jsonc
// tcp_check {"host": "example.com", "port": 443}
{"host": "example.com", "address": "2606:4700:10::6814:179a", "port": 443, "status": "open", "elapsed_ms": 597.0, "detail": null}

// tcp_check {"host": "example.com", "port": 22, "timeout_seconds": 2}
{"host": "example.com", "address": "2606:4700:10::6814:179a", "port": 22, "status": "timeout", "elapsed_ms": null, "detail": "No answer within 2s (port filtered or host down)."}

// ping {"host": "1.1.1.1", "count": 3}
{"host": "1.1.1.1", "address": "1.1.1.1", "transmitted": 3, "received": 2, "packet_loss_percent": 33.3333, "rtt_min_ms": 1473.653, "rtt_avg_ms": 1984.665, "rtt_max_ms": 2495.677}

// resource netdiag://policy
{"allow_private": false, "tcp_ports": "22,25,53,80,110,143,443,465,587,993,995,8080,8443"}
```

E erros acionáveis (resultado com `isError: true`), também copiados da execução:

```text
// tcp_check {"host": "example.com", "port": 3306}
Error executing tool tcp_check: TCP port 3306 is not allowed by this server. Allowed ports:
22,25,53,80,110,143,443,465,587,993,995,8080,8443. Pick one of them; the server operator can
change the list with NETDIAG_TCP_PORTS (e.g. '22,443,8000-8100').

// tcp_check {"host": "169.254.169.254", "port": 80}
Error executing tool tcp_check: Destination '169.254.169.254' is blocked: it resolves to
non-public address 169.254.169.254 (link-local). This server only probes public Internet
addresses by default; the server operator can set NETDIAG_ALLOW_PRIVATE=1 to allow private,
loopback and link-local targets.
```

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

Os testes seguem TDD e usam dublês para resolver DNS, executor de subprocess, conector
TCP, cliente HTTP e relógio. O servidor é testado de ponta a ponta com o cliente oficial
do SDK (`mcp.Client`) **in-memory** e via **stdio** (subprocesso real, só com IPs
literais e sockets locais). Os adaptadores reais (`urllib`, `subprocess`, `socket`) são
testados contra servidores em `127.0.0.1`.

## Estrutura

```text
.
├── src/netdiag_mcp_server/
│   ├── validation.py   # formato de host/URL/porta e limites (sem rede)
│   ├── policy.py       # destinos públicos e allowlist de portas TCP
│   ├── probes.py       # NetDiag: DNS, ping, TCP e HTTP com dependências injetáveis
│   ├── guide.py        # roteiro de diagnóstico guiado (prompt e resource)
│   ├── models.py       # resultados estruturados (Pydantic -> outputSchema)
│   ├── errors.py       # hierarquia de erros com mensagens para o agente
│   ├── server.py       # MCPServer: ferramentas, prompt, resources, ToolError
│   └── __main__.py     # python -m netdiag_mcp_server
├── tests/              # unidade, adaptadores locais, servidor in-memory e stdio
├── openspec/           # specs vivas e changes arquivadas (SDD com OpenSpec)
├── docs/adr/           # decisões de arquitetura
└── .github/            # CI, Dependabot e templates de issue/PR
```

## Documentação de decisões

- ADRs: [`docs/adr/`](docs/adr/README.md) — [0001 — Escolha de stack e núcleo
  próprio](docs/adr/0001-escolha-de-stack.md) e [0002 — Adiar o uso do netdiag-cli como
  dependência](docs/adr/0002-adiar-dependencia-do-netdiag-cli.md).
- OpenSpec: specs vivas em [`openspec/specs/`](openspec/specs/)
  (`mcp-network-tools` e `mcp-guided-diagnosis`) e histórico em
  [`openspec/changes/archive/`](openspec/changes/archive/).
- Mudanças por versão: [`CHANGELOG.md`](CHANGELOG.md).

## Roadmap

- [x] `dns_lookup`, `ping` e `http_check` com política de destinos (v0.1.0).
- [x] `tcp_check` com allowlist de portas, prompt `guided_diagnosis` e resources (v0.2.0).
- [ ] Fixar o IP validado na conexão HTTP para eliminar a janela de DNS rebinding no
  `http_check` e aplicar a allowlist de portas também a ele.
- [ ] Reaproveitar parsers do [`netdiag-cli`](https://github.com/LuizH12380/netdiag-cli)
  quando houver versão marcada e API por IP (ver ADR 0002).
- [ ] Novas ferramentas: `tls_certificate_info` e `traceroute`.
- [ ] Suporte a macOS/Windows no `ping` e publicação no PyPI.

## Licença

[MIT](LICENSE) © 2026 Luiz Henrique de Jesus
