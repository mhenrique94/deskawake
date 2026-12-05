> **English note:** pull requests in English are welcome. Fill in the sections below in Portuguese or English; maintainers will review both.

## Resumo

<!-- O que este PR muda e por quê. Inclua o comportamento antes/depois quando aplicável. -->

## Issue relacionada

<!-- Use Refs #123 para trabalho parcial/empilhado e Closes #123 quando o merge para a main deve fechar a issue. -->

Refs #

## Tipo de mudança

- [ ] Correção de bug (`fix`)
- [ ] Nova funcionalidade (`feat`)
- [ ] Documentação (`docs`)
- [ ] Testes (`test`)
- [ ] CI ou empacotamento (`ci`/`chore`)
- [ ] Refatoração sem mudança de comportamento (`refactor`)

## Checklist

- [ ] Rodei a suíte relevante e colei o resultado abaixo.
- [ ] Se alterei strings visíveis, atualizei os catálogos com `packaging/update-po.sh` e validei com `packaging/check-po.sh`.
- [ ] Se alterei empacotamento/versão, rodei `packaging/check-version.sh` e `packaging/build-all.sh --output dist --allow-dirty`.
- [ ] O diff não inclui `docs/` nem artefatos de `dist/`.
- [ ] Não incluí segredos, tokens, chaves, dados pessoais ou caminhos locais da minha máquina.
- [ ] Atualizei README/CONTRIBUTING/AGENTS quando a mudança afeta o comportamento documentado.

## Testes executados

```text
# Cole aqui a saída (ex.: dbus-run-session -- .venv/bin/python -m pytest -q)
```
