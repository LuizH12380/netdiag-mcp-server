# Design

## Context

Ver proposal.md, ADR 0001 e ADR 0002. O núcleo segue validar → checar portas →
resolver → aplicar política → sondar o IP aprovado, com efeitos colaterais injetáveis.
`ping` e `tcp_check` já recebem o IP; o `http_check` ainda entrega o nome ao `urllib`.

## Goals / Non-Goals

**Goals:**
- Nenhuma resolução DNS entre a checagem de política e a conexão no `http_check`.
- HTTPS continua correto: SNI, `Host` e verificação do certificado usam o nome pedido.
- Uma única allowlist de portas para todas as sondas que abrem conexão TCP.
- `tls_certificate_info` útil também quando o certificado é inválido (vencido,
  autoassinado, nome errado), que é justamente quando o agente precisa dele.

**Non-Goals:**
- Seguir redirecionamentos ou tentar o próximo IP quando o primeiro falha.
- Validar a cadeia completa, revogação (OCSP/CRL) ou Certificate Transparency.

## Decisions

- **Adaptador HTTP com IP fixado:** `Fetcher = Callable[[str, str, float], HttpResponse]`
  recebe `(url, address, timeout)`. O adaptador real (`pinned_fetch`) usa
  `http.client.HTTPConnection`/`HTTPSConnection` com `host` = nome da URL (para o
  cabeçalho `Host`) e sobrescreve `connect()` para abrir o socket em
  `(address, porta)`. No HTTPS o socket é embrulhado com
  `SSLContext.wrap_socket(sock, server_hostname=host)`, então SNI e verificação de nome
  continuam iguais ao `urllib`. `http.client` não segue redirecionamentos e o corpo não
  é lido.
- **Endereço usado:** o primeiro endereço resolvido, depois de a política aprovar
  todos (igual a `ping`/`tcp_check`), devolvido em `address`.
- **Allowlist no `http_check`:** porta efetiva = porta explícita da URL ou 80/443 pelo
  esquema; checada antes da resolução, com a mesma mensagem acionável do `tcp_check`.
  Os padrões 80, 443, 8080 e 8443 já estão na lista, então o uso comum não muda.
- **`tls_certificate_info`:** adaptador injetável
  `TlsFetcher = Callable[[str, str, int, float], TlsHandshake]` com
  `(host, address, port, timeout)`. O adaptador real tenta primeiro um handshake com
  verificação (contexto padrão do sistema, `check_hostname`); se falhar com
  `SSLCertVerificationError`, guarda a mensagem e repete **sem** verificação só para ler
  o certificado. Devolve o DER do certificado, a versão do TLS e o erro de verificação
  (ou `None`). A decodificação do DER fica em `tls.py` (função pura) com `cryptography`.
- **Campos do resultado:** `host`, `address`, `port`, `subject`, `issuer` (RFC 4514),
  `serial_number` (hex), `not_before`/`not_after` (ISO 8601 UTC), `days_until_expiry`
  (inteiro, negativo se vencido), `expired`, `san_dns_names`, `san_ip_addresses`,
  `tls_version`, `trusted` e `verification_error`. O "agora" vem de um relógio de parede
  injetável, para testes determinísticos.
- **Erros:** certificado inválido é **resultado** (`trusted` = false). Já recusa,
  timeout ou porta que não fala TLS são erros da ferramenta (`isError`), porque não há
  certificado para relatar; a mensagem sugere `tcp_check` para separar rede de TLS.
- **Dependência:** `cryptography` (ADR 0003). O `ssl` da biblioteca padrão só decodifica
  o certificado quando a verificação passa.

## Risks / Trade-offs

- [Mudança de comportamento no `http_check` com portas incomuns] → documentada no
  CHANGELOG; o operador amplia `NETDIAG_TCP_PORTS`.
- [Segundo handshake quando o certificado é inválido] → no máximo duas conexões ao
  mesmo IP, ambas com o mesmo timeout; nada é enviado além do handshake.
- [Sem fallback para outros IPs] → o agente pode chamar de novo com o IP literal
  retornado por `dns_lookup`.
