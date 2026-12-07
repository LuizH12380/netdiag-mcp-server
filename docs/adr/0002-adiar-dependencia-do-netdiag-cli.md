# ADR 0002 — Adiar o uso do netdiag-cli como dependência

- **Status:** Aceito
- **Data:** 2026-12-07

## Contexto

O ADR 0001 previu substituir as sondas próprias pela biblioteca do repositório irmão
[`netdiag-cli`](https://github.com/LuizH12380/netdiag-cli) quando ela tivesse uma API
estável. Ao adicionar o `tcp_check` (change `add-tcp-check-and-guided-diagnosis`),
reavaliamos a ideia de declarar o `netdiag-cli` como dependência git
(`netdiag-cli @ git+https://github.com/LuizH12380/netdiag-cli@<ref>`).

Estado observado do `netdiag-cli` em 2026-12-07:

- Tem uma API pública útil (`netdiag.core.resolve_dns`, `ping`, `trace_route`,
  `diagnose`) com dependências injetáveis, zero dependências de runtime e CI próprio.
- Ainda não tem tag/release; o `main` recebe mudanças no mesmo dia (jitter, modo
  watch), então não há uma referência estável para fixar.
- O adaptador TCP (`tcp_connect_time(host, port, timeout)`) recebe o **nome** e resolve
  de novo dentro de `socket.create_connection`. Aqui a conexão tem de ir ao **IP já
  aprovado pela política**, senão uma resposta DNS diferente entre a checagem e a
  conexão (DNS rebinding) leva a sonda para a rede interna.
- Erros são devolvidos como texto em português dentro dos resultados; este servidor
  entrega ao agente mensagens em inglês que dizem como corrigir a chamada.
- O `ping` do CLI faz fallback automático ICMP → TCP; para um agente, a ferramenta
  deve ser previsível e dizer exatamente qual sonda rodou.

## Decisão

Não acoplar agora. O `tcp_check` é implementado no núcleo próprio (`probes.py`), com
conector injetável que sempre recebe o IP validado, seguindo o mesmo padrão das
outras sondas.

Revisitar quando o `netdiag-cli` tiver uma versão marcada (tag `v0.x`) e um ponto de
extensão que aceite endereço já resolvido. Nesse momento, a change
`reuse-netdiag-cli-core` pode trocar apenas parsers e adaptadores puros (por exemplo,
o parser de `ping` e o de `traceroute`), mantendo aqui validação, política de destinos,
limites e mensagens para o agente.

## Alternativas consideradas

- **Dependência git fixada num commit do `main`:** reprodutível via `uv.lock`, mas
  amarra o release deste servidor a um commit sem garantia de API e herda o problema de
  resolução dupla no TCP.
- **Copiar (vendorizar) módulos do `netdiag-cli`:** evita a dependência, mas cria uma
  terceira cópia da lógica e perde o histórico; pior que o estado atual.
- **Pedir mudanças no `netdiag-cli` primeiro:** é o caminho certo a médio prazo, mas é
  outro repositório, com outro ciclo; registrado como próximo passo.

## Consequências

- Continua a duplicação pequena de lógica (resolver, parser do `ping`), agora
  documentada em dois ADRs com critério objetivo para remoção (tag + API por IP).
- O release `v0.2.0` não depende de outro repositório estar estável.
- A política de segurança fica num único lugar e sob testes deste repo.
