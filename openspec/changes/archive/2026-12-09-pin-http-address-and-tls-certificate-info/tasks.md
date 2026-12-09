# Tasks

## 1. http_check com IP fixado e allowlist (TDD)

- [x] 1.1 Testar `NetDiag.http_check` com dublês: fetcher recebe o IP validado, `address` no resultado, porta fora da allowlist recusada antes da resolução
- [x] 1.2 Implementar no núcleo e trocar o adaptador real por `pinned_fetch` (`http.client` conectando ao IP); testar contra servidores HTTP e HTTPS locais com nome fictício

## 2. tls_certificate_info (TDD, sem rede externa)

- [x] 2.1 ADR 0003 e dependência direta `cryptography`
- [x] 2.2 Testar a decodificação do certificado (sujeito, emissor, validade, dias até vencer, SANs) com certificados gerados nos testes e implementar `tls.py`
- [x] 2.3 Testar `NetDiag.tls_certificate_info` com dublês (política, allowlist, IP validado, erros) e implementar
- [x] 2.4 Testar o adaptador real contra um servidor TLS local (confiável e não confiável) e implementar

## 3. Servidor MCP

- [x] 3.1 Testar e expor `tls_certificate_info` e o novo `http_check` com `mcp.Client` in-memory e stdio
- [x] 3.2 Roteiro `guided_diagnosis` com o passo de TLS

## 4. Entrega

- [x] 4.1 README, CHANGELOG 0.3.0, versão 0.3.0 e CI verde
