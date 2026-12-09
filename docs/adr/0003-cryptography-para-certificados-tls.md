# ADR 0003 — `cryptography` para ler certificados TLS

- **Status:** Aceito
- **Data:** 2026-12-09

## Contexto

A ferramenta `tls_certificate_info` (change `pin-http-address-and-tls-certificate-info`)
precisa devolver emissor, validade, dias até vencer e SANs do certificado apresentado
pelo servidor, **inclusive quando ele não é confiável** (vencido, autoassinado, emitido
para outro nome). Esses são justamente os casos em que o agente mais precisa do
diagnóstico.

O módulo `ssl` da biblioteca padrão só devolve o certificado decodificado
(`getpeercert()`) quando a verificação passa. Com `CERT_NONE` ele entrega apenas o DER
(`getpeercert(binary_form=True)`), e a única função que decodifica DER é privada
(`ssl._ssl._test_decode_cert`, que ainda exige um arquivo em disco).

## Decisão

Declarar `cryptography` como dependência direta e decodificar o DER com
`cryptography.x509` num módulo puro (`tls.py`), sem rede. O adaptador real faz o
handshake com verificação; se ela falhar, guarda o motivo e repete sem verificação só
para obter o DER.

`cryptography` já era instalada como dependência transitiva do SDK `mcp` (via
`pyjwt[crypto]`), então o ambiente e o `uv.lock` praticamente não mudam; declará-la
evita depender de um detalhe interno do SDK.

## Alternativas consideradas

- **Só `ssl`:** obriga a relatar "certificado inválido" sem dizer quando venceu ou para
  quais nomes foi emitido; perde o valor da ferramenta.
- **`ssl._ssl._test_decode_cert`:** API privada, sem garantia entre versões do Python,
  e exige gravar o certificado em arquivo temporário.
- **Parser ASN.1 próprio:** código de parsing sensível escrito à mão; pior em segurança
  e manutenção.
- **`pyOpenSSL`:** mais uma camada sobre a própria `cryptography`, sem ganho aqui.

## Consequências

- Uma dependência direta a mais, de ampla adoção e com wheels para as plataformas
  suportadas.
- A decodificação fica testável com certificados gerados nos testes (nenhuma chave
  privada versionada).
- O Dependabot passa a acompanhar `cryptography` explicitamente.
