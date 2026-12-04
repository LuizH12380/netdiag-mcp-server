# Tasks

## 1. Validação e política (TDD)

- [x] 1.1 Escrever testes de `validate_host`, `validate_url`, `validate_count` e `validate_timeout` (válidos, injeção, tamanho, esquema, credenciais) e implementar `validation.py`
- [x] 1.2 Escrever testes de classificação de IPs e da regra "todos os endereços globais" (incluindo IPv4 mapeado em IPv6 e `NETDIAG_ALLOW_PRIVATE`) e implementar `policy.py`

## 2. Sondas do núcleo (TDD, sem rede)

- [x] 2.1 Testar e implementar `dns_lookup` com resolver injetado (sucesso, falha de resolução, destino bloqueado)
- [x] 2.2 Testar e implementar `ping` com executor injetado: argv em lista sem shell, parser iputils/BSD, perda de 100%, binário ausente, timeout
- [x] 2.3 Testar e implementar `http_check` com cliente HTTP e relógio injetados: status, 4xx/5xx, redirecionamento não seguido, timeout, destino bloqueado

## 3. Servidor MCP

- [x] 3.1 Testar com `mcp.Client` in-memory a listagem das ferramentas (nomes, descrições, schemas com limites, anotação somente-leitura) e as chamadas com dublês, incluindo erros com `isError`
- [x] 3.2 Implementar `server.py` (`build_server` + `main` em stdio) e teste de fumaça subindo o servidor via stdio e listando as ferramentas

## 4. Entrega

- [x] 4.1 README em pt-BR com registro no Claude Code e em outros clientes MCP e exemplos de chamadas
- [ ] 4.2 CI (ruff, pytest, `openspec validate --all --strict`) verde no GitHub Actions — pendente: o workflow `.github/workflows/ci.yml` está pronto, mas o push foi recusado porque o token do GitHub não tem o escopo `workflow`; ruff, pytest e `openspec validate --all --strict` passam localmente
