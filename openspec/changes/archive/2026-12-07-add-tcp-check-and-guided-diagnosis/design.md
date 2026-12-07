# Design

## Context

Ver proposal.md e ADR 0001. O núcleo segue a sequência validar → resolver → aplicar
política → sondar com limites, com todos os efeitos colaterais injetáveis. A nova
sonda e o roteiro devem seguir o mesmo padrão e não abrir caminho para varredura de
portas ou SSRF contra a rede interna.

## Goals / Non-Goals

**Goals:**
- `tcp_check` com a mesma política de destinos e conexão ao IP validado (sem nova
  resolução DNS entre checagem e uso).
- Allowlist de portas configurável, com padrão seguro e falha segura.
- Prompt e resources que ensinam o agente a encadear as ferramentas e interpretar
  resultados combinados.

**Non-Goals:**
- Varredura de várias portas numa chamada, UDP, banner grabbing, TLS.
- Aplicar a allowlist ao `http_check` (fica para uma change futura, se necessário).
- Usar o `netdiag-cli` como dependência (ADR 0002).

## Decisions

- **Conector injetável:** `Connector = Callable[[str, int, float], None]`; o adaptador
  real (`socket_connect`) abre `socket.create_connection((ip, port), timeout)` e fecha
  em seguida. Sempre recebe o **IP** já validado, nunca o nome. O tempo é medido com o
  relógio injetado.
- **Resultado, não erro:** `ConnectionRefusedError` → `refused`; `TimeoutError` →
  `timeout`; outros `OSError` (rede inalcançável, host inalcançável) → `unreachable`
  com `detail`. Como no `ping` com 100% de perda, isso é informação de diagnóstico,
  não falha da ferramenta. Erros da ferramenta (`isError`) ficam para entrada inválida,
  porta fora da allowlist, destino bloqueado e falha de resolução.
- **Endereço sondado:** o primeiro endereço resolvido (depois de a política aprovar
  **todos**), igual ao `ping`.
- **Allowlist:** `NETDIAG_TCP_PORTS` aceita números e faixas `a-b` separados por
  vírgula (espaços ignorados), portas 1–65535. Variável ausente ou vazia usa o padrão
  `22,25,53,80,110,143,443,465,587,993,995,8080,8443`. Valor malformado levanta
  `ValueError` na criação do servidor (o processo sai com mensagem clara em stderr);
  não há curinga `*` — para liberar tudo é preciso escrever `1-65535`, de forma
  explícita. O schema da ferramenta mantém `port` 1–65535; a allowlist é checada no
  núcleo antes de qualquer resolução, e a mensagem de erro lista as portas permitidas.
- **Timeout:** `timeout_seconds` 1–10 (padrão 5), mesmo limite do `http_check`.
- **Prompt `guided_diagnosis(target)`:** `target` é validado como URL http(s) (se
  tiver `://`) ou como host. Assim, o texto do prompt nunca carrega conteúdo arbitrário
  (mitiga injeção de instruções pelo argumento). Para URL, a porta sugerida vem da URL
  (ou 80/443 pelo esquema); para host, sugere 443 e depois 80. O roteiro diz quando
  parar (destino bloqueado, nome não resolve) e como interpretar combinações (ex.:
  ping 100% de perda + TCP aberto = ICMP filtrado, host no ar).
- **Resources:** `netdiag://guides/diagnosis` (`text/markdown`, mesmo roteiro, sem
  alvo) e `netdiag://policy` (`application/json`, gerado a partir da configuração do
  `NetDiag` em uso). As portas vão em forma compacta (`"22,443,8000-8100"`) para que
  uma allowlist ampla como `1-65535` não gaste o contexto do agente. Texto para o
  agente em inglês, como as descrições das ferramentas.
- **Módulo `guide.py`:** gera o texto do roteiro sem depender do SDK MCP; `server.py`
  só registra prompt e resources.

## Risks / Trade-offs

- **Varredura lenta de portas pelo agente:** mitigada pela allowlist (padrão pequeno)
  e por uma porta por chamada; o custo de cada chamada é limitado pelo timeout.
- **Allowlist só no `tcp_check`:** `http_check` continua aceitando qualquer porta em
  URL pública; registrado como trabalho futuro para não quebrar uso atual.
- **Primeiro endereço apenas:** em hosts com vários IPs, um IP fora do ar pode gerar
  falso negativo; o resultado informa o `address` testado para o agente repetir com
  outro IP literal se quiser.

## Migration Plan

Mudança aditiva. Quem não define `NETDIAG_TCP_PORTS` recebe o padrão. Nenhuma
ferramenta existente muda de contrato.
