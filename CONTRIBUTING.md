# Contribuindo com o DeskAwake

> **English note:** you are welcome to open issues and pull requests in English. The project documents are written in Brazilian Portuguese, but maintainers will review and answer English contributions normally.

Obrigado pelo interesse em contribuir. O DeskAwake é um app desktop Linux (Python + GTK3 + Plasmoid do KDE + empacotamento `.deb`/Flatpak). Este guia cobre ambiente, testes, mapa do código, fluxo de PR e as regras que mantêm as instalações previsíveis.

Antes de começar, leia o [Código de Conduta](CODE_OF_CONDUCT.md). Vulnerabilidades **não** devem ser relatadas em issue pública: use o [relato privado](SECURITY.md).

## Formas de contribuir

- Relate bugs com o template de bug e os dados de ambiente pedidos.
- Proponha funcionalidades pelo template de feature.
- Registre problemas de compatibilidade (distro, ambiente gráfico, X11/Wayland) pelo template próprio.
- Envie correções e melhorias por pull request.
- Melhore traduções e documentação.
- Responda dúvidas nas [Discussions](https://github.com/mhenrique94/deskawake/discussions).

Se você está começando, procure as issues com [`good first issue`](https://github.com/mhenrique94/deskawake/labels/good%20first%20issue) e [`help wanted`](https://github.com/mhenrique94/deskawake/labels/help%20wanted). Os nomes desses labels ficam em inglês por convenção do GitHub, mas as descrições e o atendimento são em português.

## Requisitos de desenvolvimento

O alvo oficial é Linux Mint 22.3 MATE (X11) e Kubuntu 26.04 / KDE Plasma 6.6 (Wayland), mas o desenvolvimento funciona em qualquer Ubuntu/Debian recente com X11 para o widget GTK.

| Dependência | Para quê | Observação |
|---|---|---|
| Linux com `apt` | ambiente suportado | Mint, Kubuntu ou Ubuntu |
| Python 3.10+ | runtime, testes e scripts | o CI usa o Python do `ubuntu-latest` |
| `python3-venv` | criar o `.venv` local | pode já vir instalado no Mint/Kubuntu |
| `python3-gi` | PyGObject (GTK/GLib) | vem do sistema, não do PyPI |
| `python3-dbus` | D-Bus no daemon, CLI e testes | vem do sistema, não do PyPI |
| `gir1.2-gtk-3.0` | widget GTK3 do MATE | — |
| `libglib2.0-bin` | ferramentas GLib usadas pelo runtime/testes | — |
| `dbus-x11` | `dbus-run-session` | isolamento do barramento nos testes |
| `gettext` | `msgfmt`, `msgattrib`, `xgettext` | obrigatório para i18n e build |
| `desktop-file-utils` | `desktop-file-validate` | validação do `.desktop` |
| `appstream` | `appstreamcli` | validação do metainfo |
| `systemd` | `systemd-inhibit` | backstop de inibição nativo |
| `pyyaml` (pip) | validar a sintaxe das Issue Forms | instalado no setup abaixo; o teste é pulado sem ele |
| `kpackagetool6` | empacotar/instalar o Plasmoid | opcional; ausente no Mint 22.3 |
| `docker` ou `podman` | `packaging/test-deb.sh` | opcional; o script usa `ubuntu:24.04` |
| sessão X11 | abrir o widget GTK | o GTK é bloqueado em Wayland fora do KDE |

Instalação dos pacotes no Mint/Kubuntu:

```bash
sudo apt update
sudo apt install -y --no-install-recommends \
  python3 python3-venv python3-gi python3-dbus gir1.2-gtk-3.0 \
  libglib2.0-bin dbus-x11 gettext desktop-file-utils appstream systemd
```

No Kubuntu, instale também `kpackagetool6` se for testar o Plasmoid. Para o smoke test do `.deb`, instale `docker.io` ou `podman`.

## Setup do ambiente

```bash
git clone https://github.com/mhenrique94/deskawake.git
cd deskawake
python3 -m venv --system-site-packages .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install pytest pyyaml
```

`pyyaml` é usado apenas por `tests/unit/test_community.py` para validar a sintaxe das Issue Forms; sem ele, esse teste é pulado.

Não é necessário `pip install -e .`: os executáveis em `bin/` adicionam a raiz do repositório ao `sys.path` por conta própria.

> **Não rode `uv sync` padrão.** Apesar de `uv.lock` existir na raiz, o `uv sync` cria um `.venv` **sem** `--system-site-packages`; com isso, `import gi` e `import dbus` quebram porque esses módulos vêm dos pacotes de sistema (`python3-gi`, `python3-dbus`). Se você já criou esse venv, remova `.venv/` e recrie com o comando acima.

## Executando localmente

```bash
bin/deskawake daemon    # daemon em primeiro plano (logs em ~/.local/state/deskawake/daemon.log)
bin/deskawake status    # 0 = on, 1 = off/error, 3 = daemon inacessível
bin/deskawake on        # liga
bin/deskawake off       # desliga
bin/deskawake ui        # abre o widget GTK (X11; recusa Wayland sem --force)
bin/deskawake-launch    # entrada universal: UI no X11, só daemon no KDE
```

O widget GTK exige X11. Em Wayland, `bin/deskawake ui` termina com erro instrutivo; `--force` é apenas para depuração. O Plasmoid é testado no Plasma 6.

**Conflito de nome D-Bus:** o daemon publica `br.com.manivasoftware.DeskAwake`. Se você tiver uma instalação nativa (`sudo apt install ./deskawake_*.deb` ou `./install.sh`) ativa na mesma sessão, o daemon de desenvolvimento perde o nome para o daemon instalado e sai com a mensagem `instance already active on the bus`; a CLI passa a falar com a instalação instalada. Para evitar:

1. Encerre o daemon instalado pelo menu `Sair`/`Quit` do widget ou do Plasmoid; ou
2. rode o desenvolvimento dentro de um barramento isolado: `dbus-run-session -- bash` e então inicie o daemon/CLI nesse shell; ou
3. chame `Quit` diretamente:

   ```bash
   gdbus call --session \
     --dest br.com.manivasoftware.DeskAwake \
     --object-path /br/com/manivasoftware/DeskAwake \
     --method br.com.manivasoftware.DeskAwake.Quit
   ```

Não use `pkill -f deskawake` como rotina: ele pode derrubar o daemon instalado e esconder o conflito.

## Testes

Suíte completa, do jeito que o CI roda (barramento D-Bus isolado):

```bash
dbus-run-session -- .venv/bin/python -m pytest -q
```

Suíte rápida (somente testes unitários, sem integração):

```bash
.venv/bin/python -m pytest tests/unit -q
```

Testes opt-in de ciclo real (debounce e verificação de ~5–6 s):

```bash
.venv/bin/python -m pytest -m slow -q
```

> **Aviso:** `-m slow` usa o **barramento D-Bus real da sessão** (veja `tests/conftest.py`) e aciona inibições reais por alguns segundos. Rode em uma sessão de teste, de preferência sem o DeskAwake de produção ativo.

Os testes padrão usam um barramento privado configurado em `tests/dbus-session.conf`; assim, `mate-screensaver` e PowerDevil do host não vazam para a suíte. `DESKAWAKE_TEST_REAL_BUS=1` força o barramento real sem depender de `-m slow`.

## Validações e build

```bash
desktop-file-validate data/br.com.manivasoftware.DeskAwake.desktop
appstreamcli validate --no-net data/br.com.manivasoftware.DeskAwake.metainfo.xml

packaging/check-po.sh po/pt_BR.po
packaging/check-po.sh po/plasma_applet_br.com.manivasoftware.deskawake.po
packaging/check-version.sh

packaging/build-all.sh --output dist --allow-dirty
(cd dist && sha256sum -c SHA256SUMS)

packaging/test-deb.sh
```

- `packaging/build-all.sh` gera o `.deb`, o tarball do código e o pacote da KDE Store, e atualiza o `SHA256SUMS`. Ele recusa uma árvore suja; use `--allow-dirty` enquanto houver arquivos não rastreados (o tarball continua sendo do commit `HEAD`).
- O diretório `docs/` é transitório e fica fora do commit. Para manter o `git status` limpo sem esconder a pasta no editor, adicione-a ao exclude **local**:

  ```bash
  printf 'docs/\n' >> .git/info/exclude
  ```

  Não adicione `docs/` ao `.gitignore`: a política do projeto é não versionar esse material, nem escondê-lo globalmente.
- `packaging/test-deb.sh` instala e remove o `.deb` em um container `ubuntu:24.04`; precisa de `docker` ou `podman`.

### Traduções

- Strings visíveis da UI e mensagens de erro usam `gettext` (`_()`).
- Logs do daemon ficam **sempre em inglês** (sem `_()`); o teste `test_daemon_log_lines_are_english` protege isso.
- Depois de criar ou alterar strings, rode `packaging/update-po.sh` (requer `xgettext` e `msgmerge`), traduza as entradas novas em `po/pt_BR.po` e valide com `packaging/check-po.sh`.
- O catálogo do Plasmoid é separado (`po/plasma_applet_br.com.manivasoftware.deskawake.po`) e **não** é atualizado por `update-po.sh`; edite-o à mão e valide com `check-po.sh`.
- O CI falha com entradas fuzzy ou não traduzidas.

## Mapa do projeto

| Caminho | Conteúdo |
|---|---|
| `bin/deskawake`, `bin/deskawake-launch` | executáveis de entrada (adicionam a raiz ao `sys.path`) |
| `core/identity.py` | fonte única de identidade (`APP_ID`, nomes D-Bus, IDs do Plasmoid) |
| `core/environment.py` | detecção de desktop, sessão, backends e ferramentas |
| `core/inhibitors.py` | cadeias de inibição nativa e Flatpak |
| `core/state.py` | máquina de estados `off`/`on`/`error` e verificação |
| `core/daemon.py` | serviço D-Bus, logging, sinais e ciclo do daemon |
| `core/cli.py` | comandos `on`, `off`, `toggle`, `status`, `daemon`, `ui` |
| `core/launcher.py` | escolha entre widget GTK, daemon-only, erro de Wayland e onboarding |
| `core/onboarding.py` | planos e flags de onboarding do primeiro uso |
| `core/autostart.py` | arquivos de autostart opt-in |
| `core/i18n.py`, `core/notify.py`, `core/paths.py`, `core/config.py` | apoio de tradução, notificação, XDG e configuração |
| `ui_gtk/` | widget GTK3 e temas |
| `plasmoid/` | applet do Plasma (QML + `metadata.json`) |
| `data/` | templates `.desktop`, `.service` e metainfo AppStream |
| `po/` | catálogos de tradução (`pt_BR` e Plasmoid) |
| `tests/unit/` | testes estáticos e unitários |
| `tests/integration/` | contrato D-Bus, ciclo de vida e fakes |
| `tests/dbus_contract.py` | constantes do contrato D-Bus usadas pelos testes |
| `tests/integration/fakes/` | `mate-screensaver`, GSM, PowerDevil, portal e logind falsos |
| `packaging/` | scripts de build, `.deb`, Plasmoid, kit do Flatpak e changelog |
| `install.sh`, `uninstall.sh`, `verify.sh` | instalação per-user, remoção e diagnóstico |

### Onde mexer

| Você quer mudar… | Comece por |
|---|---|
| estado ligado/desligado, erros e verificação | `core/state.py` e `core/daemon.py` |
| detecção de ambiente ou um backend de inibição | `core/environment.py` e `core/inhibitors.py` |
| comportamento da CLI | `core/cli.py` e `tests/unit/test_cli.py` |
| widget do MATE | `ui_gtk/` e `tests/unit/test_ui_assets.py` |
| Plasmoid do KDE | `plasmoid/` e `po/plasma_applet_*.po` |
| instalação, `.deb`, Flatpak ou release | `packaging/` e `packaging/TESTING.md` |
| tradução | `po/` e `packaging/update-po.sh` |

## Guia: novo backend de inibição

Existem **duas cadeias**, escolhidas em tempo de execução pelo modo Flatpak. Entenda qual delas o seu backend atende antes de mexer.

### Modo nativo (`.deb`, `install.sh`, desenvolvimento)

`ScreenSaverInhibit` tenta, nesta ordem, `fdo → mate → gsm`, e `SystemdInhibit` mantém o backstop `systemd-inhibit --what=idle`.

- `core/environment.py`: `BACKEND_BUS_NAMES` registra o nome de barramento de cada backend; `detect_environment` consulta quem tem dono.
- `core/inhibitors.py`: `BACKEND_SPECS` descreve path, interface, argumentos de `Inhibit` e membro de liberação; `ScreenSaverInhibit` implementa a cadeia e as confirmações (`GetInhibitors`, `IsInhibited`, `ActiveInhibitions`).
- `core/daemon.py`: escolhe a cadeia nativa ou Flatpak e liga os sinais de `NameOwnerChanged`.
- `tests/integration/fakes/`: fakes de `mate-screensaver`, GSM e PowerDevil.
- Testes: `tests/unit/test_environment.py`, `tests/unit/test_inhibitors.py`, `tests/integration/test_backend_chain.py` e `tests/integration/test_backend_liveness.py`.

### Modo Flatpak

`FlatpakInhibit` tenta o portal `org.freedesktop.portal.Inhibit` com a flag `8` (`idle`), depois `org.freedesktop.login1.Manager.Inhibit` e, por último, a cadeia de telas.

- `core/inhibitors.py`: `PortalInhibit`, `Login1Inhibit` e `FlatpakInhibit`.
- `core/daemon.py`: monta a cadeia quando `is_flatpak()` é verdadeiro e passa o barramento de sistema.
- `tests/integration/fakes/fake_portal.py`, `fake_logind.py` e `fake_screensaver.py`.
- Testes: `tests/unit/test_flatpak_inhibitors.py`, `tests/integration/test_flatpak_daemon.py` e `tests/integration/test_kde_optimistic.py`.
- Permissões: `packaging/flatpak/permissions.md` lista o que o manifesto pode pedir. **Não** crie `packaging/flatpak/*.yml`: o manifesto é responsabilidade do mantenedor e a política de IA do Flathub se aplica (veja `AGENTS.md`).

### Invariantes da inibição

- Iniba **apenas `idle`** (flag `8`). Nunca use a flag `4` (`suspend`), nunca bloqueie o fechamento da tampa e nunca impeça `systemctl suspend`/o menu do sistema.
- Libere sempre o cookie/fd ao desligar, ao sair e quando o serviço dono desaparecer.
- Um backend indisponível não pode derrubar a detecção ou a cadeia inteira; registre o motivo e siga para o próximo.
- Atualize `tests/dbus_contract.py` e os fakes junto com o código de produção.
- Rode a suíte completa e, se possível, o ciclo real com `-m slow`.

## Padrões e fluxo de contribuição

### Estilo de código

- Python 3.10+, biblioteca padrão primeiro; evite dependências novas sem necessidade.
- Siga o estilo do arquivo ao redor: 4 espaços, type hints quando o módulo já usa e nomes de código no padrão do módulo (a maioria é em inglês). Comentários e docstrings seguem em português; testes usam nomes descritivos em inglês, como o restante da suíte.
- Logs do daemon em inglês; strings de UI/erro via `gettext`.
- Não deixe `__pycache__`, `.pyc`, artefatos de `dist/` ou arquivos locais no diff.

### Commits

Use [Conventional Commits](https://www.conventionalcommits.org/pt-br/v1.0.0/) em português ou inglês, com escopo opcional:

```text
feat(plasmoid): adiciona atalho para iniciar com o sistema
fix(daemon): libera o cookie quando o backend desaparece
docs: documenta o guia de contribuição
test(i18n): cobre o catálogo do Plasmoid
ci: valida as Issue Forms
chore: atualiza o kit do Flatpak
```

### Branches e pull requests

- **Nunca** commite direto na `main`. Crie uma branch a partir da `main` (ou da branch base indicada na issue/PR empilhado): `feat/<nome>`, `fix/<nome>`, `docs/<nome>`, `test/<nome>`, `ci/<nome>`.
- PRs empilhados são bem-vindos: use `Refs #<issue>` no PR de cima e deixe `Closes #<issue>` no PR que for mergeado para a `main`.
- A `main` exige PR, uma aprovação, resolução de threads, branch atualizada e os checks `test` e `flatpak` verdes.
- No PR, preencha o template, cole a saída dos testes e explique o comportamento antes/depois.
- Se o seu PR altera o empacotamento ou a versão, rode `packaging/check-version.sh`, `packaging/build-all.sh --output dist --allow-dirty` e o smoke test quando possível.

### Checklist de segredos

Antes de commitar:

```bash
git diff --cached
git status --short
```

- Nenhuma chave, token, senha, `TS_OAUTH_*`, `COOLIFY_TOKEN`, `GHCR_PAT` ou caminho local da sua máquina.
- Nenhum `~/.ssh`, `.env` ou log com variáveis de ambiente no diff.
- Se um segredo for exposto, não reescreva o histórico por conta própria: avise o mantenedor e rotacione a credencial.

## Dúvidas e material transitório

- Dúvidas de uso e desenho: [Discussions](https://github.com/mhenrique94/deskawake/discussions).
- Segurança: [relato privado](SECURITY.md), nunca issue pública.
- O diretório `docs/` guarda specs, designs, planos e artefatos de trabalho do mantenedor. Ele é **transitório**: não é commitado, não entra em PR e não é adicionado ao `.gitignore`. Se quiser mantê-lo fora do `git status`, use `.git/info/exclude` (local).

Obrigado por contribuir.
