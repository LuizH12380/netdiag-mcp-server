## MODIFIED Requirements

### Requirement: Prompt de diagnóstico guiado
The server SHALL expose an MCP prompt named `guided_diagnosis` with a required `target` argument (hostname, IP address or http/https URL) that returns a user message instructing the agent to run `dns_lookup`, `ping`, `tcp_check` and `http_check` in this order, then `tls_certificate_info` for HTTPS targets or certificate errors, to stop on a blocked destination or an unresolvable name, and to explain the combined result.

#### Scenario: Alvo é um host
- **WHEN** o cliente pede o prompt `guided_diagnosis` com `target` = `example.com`
- **THEN** a mensagem cita `example.com` e as ferramentas na ordem `dns_lookup`, `ping`, `tcp_check`, `http_check`, `tls_certificate_info`, sugerindo as portas 443 e 80

#### Scenario: Alvo é uma URL
- **WHEN** o cliente pede o prompt com `target` = `https://example.com:8443/status`
- **THEN** a mensagem usa o host `example.com`, sugere `tcp_check` na porta 8443, `http_check` na URL informada e `tls_certificate_info` na porta 8443
