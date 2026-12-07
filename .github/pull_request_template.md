## O que muda

<!-- Resumo e link da change OpenSpec (openspec/changes/<id>/), se houver. -->

## Checklist

- [ ] Testes escritos antes do código e passando (`uv run pytest`)
- [ ] `uv run ruff check . && uv run ruff format --check .`
- [ ] `openspec validate --all --strict`
- [ ] README/CHANGELOG atualizados quando o comportamento muda
- [ ] Nenhum teste depende de rede externa
