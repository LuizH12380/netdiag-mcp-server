# Proposal

## Why

O `http_check` valida o destino resolvendo o nome e aplicando a política, mas depois
entrega a URL ao `urllib`, que resolve o nome **de novo** ao conectar. Entre as duas
resoluções existe uma janela de DNS rebinding: um domínio com TTL zero pode responder
um IP público na checagem e `127.0.0.1` ou `169.254.169.254` na conexão, levando a
sonda para a rede interna. O `tcp_check` já conecta ao IP aprovado; o `http_check`
precisa do mesmo cuidado, sem quebrar o HTTPS (o SNI e a verificação do certificado
continuam usando o nome).

Além disso, o `http_check` aceita qualquer porta na URL (`http://example.com:6379/`),
o que contorna a allowlist `NETDIAG_TCP_PORTS` que vale para o `tcp_check`.

Por fim, um diagnóstico comum que o agente ainda não consegue fazer é "o certificado
do site venceu ou está para vencer?". Falta uma ferramenta que leia o certificado TLS
apresentado pelo servidor.

## What Changes

- `http_check` passa a conectar ao **IP já validado** pela política (sem segunda
  resolução DNS), mantendo o nome no cabeçalho `Host`, no SNI e na verificação do
  certificado. O resultado ganha o campo `address` (IP efetivamente usado).
- `http_check` passa a respeitar a allowlist de portas: a porta efetiva da URL (a
  explícita ou 80/443 pelo esquema) precisa estar em `NETDIAG_TCP_PORTS`, checada antes
  de qualquer resolução. **Mudança de comportamento:** URLs em portas fora da lista
  passam a ser recusadas.
- Nova ferramenta MCP somente-leitura `tls_certificate_info(host, port, timeout_seconds)`:
  faz um handshake TLS com o IP validado (SNI = host) e devolve sujeito, emissor,
  validade (`not_before`/`not_after`), dias até vencer, SANs (DNS e IP), versão do TLS,
  se o certificado é confiável para o nome e, se não for, o motivo. Mesma validação,
  política de destinos e allowlist de portas das outras ferramentas.
- O roteiro `guided_diagnosis` ganha um 5º passo opcional com `tls_certificate_info`
  para alvos HTTPS.
- `cryptography` passa a ser dependência direta (já vinha como transitiva do `mcp`)
  para decodificar o certificado mesmo quando ele não é confiável (ADR 0003).

## Capabilities

### New Capabilities

Nenhuma.

### Modified Capabilities

- `mcp-network-tools`: `http_check` com IP fixado e allowlist de portas; nova ferramenta
  `tls_certificate_info`; descoberta de ferramentas passa a listar cinco ferramentas.
- `mcp-guided-diagnosis`: o roteiro sugere `tls_certificate_info` para alvos HTTPS.

## Impact

- Código em `src/netdiag_mcp_server/` (`probes.py`, `models.py`, `server.py`,
  `guide.py`, novo `tls.py`) e testes em `tests/`.
- Assinatura do adaptador HTTP injetável muda de `(url, timeout)` para
  `(url, address, timeout)`; o adaptador real deixa o `urllib` e usa `http.client` com
  conexão ao IP informado.
- Nova dependência direta `cryptography` (ADR 0003).
- Fora de escopo: seguir redirecionamentos, tentar outros IPs quando o primeiro falha,
  cadeia completa de certificados, OCSP/CRL, `traceroute`.
