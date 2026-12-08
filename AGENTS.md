# AGENTS.md

> **English note:** this file is written in Brazilian Portuguese for maintainers and code agents. Issues and pull requests in English are welcome; see `CONTRIBUTING.md`.

Este arquivo é o mapa técnico e o contrato de governança do DeskAwake para agentes de código. Leia antes de alterar qualquer arquivo. Em caso de conflito, os testes automatizados e o código em `core/` prevalecem sobre este texto; se o texto estiver desatualizado, atualize-o junto com a mudança.

## Visão geral

DeskAwake mantém a tela acesa e o sistema acordado enquanto está ligado, sem janela convencional. Roda em Linux Mint 22.3 MATE (X11) e Kubuntu 26.04 / KDE Plasma 6.6 (Wayland):

- **Daemon** Python + D-Bus (`br.com.manivasoftware.DeskAwake`).
- **CLI** `deskawake` e launcher `deskawake-launch`.
- **Widget GTK3** no MATE (`ui_gtk/`).
- **Plasmoid** no Plasma (`plasmoid/`, ID minúsculo `br.com.manivasoftware.deskawake`).
- **Empacotamento**: `.deb`, `install.sh` per-user, Flatpak e pacote da KDE Store.

Regra de produto: o app inibe **apenas a ociosidade**. Fechar a tampa e a suspensão manual continuam funcionando. Nenhuma mudança pode violar isso.

## Comandos de desenvolvimento

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install pytest pyyaml

.venv/bin/python -m pytest tests/unit -q
dbus-run-session -- .venv/bin/python -m pytest -q
.venv/bin/python -m pytest -m slow -q
```

- **Nunca** use `uv sync` padrão: `uv.lock` existe, mas o `uv sync` cria `.venv` sem `--system-site-packages` e quebra `gi`/`dbus`. Se o venv foi criado assim, remova e recrie.
- `-m slow` usa o **barramento D-Bus real** da sessão (`tests/conftest.py`) e aciona inibições reais; os testes padrão usam um barramento privado (`tests/dbus-session.conf`).
- A suíte completa no CI roda com `dbus-run-session -- .venv/bin/python -m pytest -q`.

Validações e build:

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

`--allow-dirty` existe para árvores com arquivos não rastreados (por exemplo, `docs/`); o tarball continua sendo do commit `HEAD`.

## Mapa de arquivos

| Caminho | Responsabilidade |
|---|---|
| `core/identity.py` | fonte única de identidade: `APP_ID`, `DBUS_NAME`, `OBJECT_PATH`, `INTERFACE`, `UI_NAME`, `PLASMOID_ID`, nomes de arquivos e autostart |
| `core/environment.py` | detecção de `XDG_CURRENT_DESKTOP`, sessão, Wayland, backends e ferramentas |
| `core/inhibitors.py` | `ScreenSaverInhibit`, `SystemdInhibit`, `PortalInhibit`, `Login1Inhibit` e `FlatpakInhibit` |
| `core/state.py` | máquina de estados e verificação de inibição |
| `core/daemon.py` | serviço D-Bus, logging rotativo, sinais e ciclo de vida |
| `core/cli.py` | `on`, `off`, `toggle`, `status`, `daemon`, `ui` e códigos de saída |
| `core/launcher.py` | escolha entre UI GTK, daemon-only, erro em Wayland não-KDE e onboarding de primeiro uso |
| `core/onboarding.py` | planos e flags de onboarding do primeiro uso, sem D-Bus, GTK ou chamadas de UI |
| `core/autostart.py` | autostart opt-in por usuário |
| `core/i18n.py`, `core/notify.py`, `core/paths.py`, `core/config.py` | tradução, notificação, XDG e configuração |
| `ui_gtk/` | widget GTK3 e temas |
| `plasmoid/` | applet do Plasma |
| `data/` | templates `.desktop`, `.service` e metainfo AppStream |
| `po/` | catálogo principal e catálogo separado do Plasmoid |
| `tests/` | unitários, integração, fakes e contrato D-Bus |
| `packaging/` | `.deb`, Plasmoid, KDE Store, kit do Flatpak e scripts de validação |
| `install.sh`, `uninstall.sh`, `verify.sh` | instalação per-user, remoção e diagnóstico |

## Contrato D-Bus

- Nome: `br.com.manivasoftware.DeskAwake`.
- Objeto: `/br/com/manivasoftware/DeskAwake`.
- Interface: `br.com.manivasoftware.DeskAwake`.
- Interface da UI: `br.com.manivasoftware.DeskAwake.Ui`.
- Serviço: `data/br.com.manivasoftware.DeskAwake.service` (renderizado para `/usr/share/dbus-1/services/` no `.deb` e para o perfil no `install.sh`).

Métodos:

| Método | Assinatura | Retorno |
|---|---|---|
| `SetActive` | `b` | `s` (`on`/`off`/`error`) |
| `Toggle` | — | `s` |
| `GetState` | — | `s` |
| `GetLastError` | — | `s` |
| `GetDaemonAutostart` | — | `b` |
| `SetDaemonAutostart` | `b` | `b` |
| `Quit` | — | — |

Sinal: `StateChanged(s)`.

Os testes de contrato ficam em `tests/integration/test_daemon_contract.py` e as constantes compartilhadas em `tests/dbus_contract.py`. Mudou o contrato? Atualize os dois e o `AGENTS.md`.

## Identidade

`core/identity.py` é a **fonte única**. Não duplique nomes em outros módulos.

- O app, o daemon, o serviço e o objeto usam `br.com.manivasoftware.DeskAwake` (maiúsculas).
- O Plasmoid usa `br.com.manivasoftware.deskawake` (minúsculo, exigência do KDE).
- É proibido reintroduzir resíduos `org.local.*` (identidade antiga da 0.1.0) em código, dados, instaladores ou testes. A única menção aceita em documentação de usuário são as notas de migração 0.1.0 → 0.2.0 dos READMEs. O `.deb` falha se encontrar `org.local` nos artefatos.

## Máquina de estados

- Estados públicos: `off`, `on`, `error`.
- Sempre inicia `off`.
- `on` adquire a inibição de tela e o backstop de ociosidade; `off` libera cookies/fd/processos.
- `error` expõe o motivo em `GetLastError` e tenta recuperar quando a dependência volta.
- `Quit`, sinais, fim de sessão e queda do barramento liberam as inibições antes de encerrar.
- O daemon é dono único do nome D-Bus; uma segunda instância sai com `instance already active on the bus`.

## Cadeias de inibição

### Nativo (`.deb`, `install.sh`, desenvolvimento)

1. `ScreenSaverInhibit`: tenta `fdo` → `mate` → `gsm`, confirmando com `GetInhibitors`, `IsInhibited` e `ActiveInhibitions` quando disponíveis.
2. `SystemdInhibit`: backstop `systemd-inhibit --what=idle --mode=block ... sleep infinity`.

Arquivos: `core/environment.py`, `core/inhibitors.py`, `core/daemon.py`, `tests/unit/test_inhibitors.py`, `tests/integration/test_backend_chain.py`, `tests/integration/fakes/`.

### Flatpak

1. Portal `org.freedesktop.portal.Inhibit` com flag `8` (`idle`).
2. `org.freedesktop.login1.Manager.Inhibit("idle", ..., "block")`.
3. Cadeia de telas (`fdo` → `mate` → `gsm`).

Arquivos: `core/inhibitors.py` (`FlatpakInhibit`), `core/daemon.py`, `tests/unit/test_flatpak_inhibitors.py`, `tests/integration/test_flatpak_daemon.py`, `tests/integration/fakes/` (`fake_portal.py`, `fake_logind.py`) e `packaging/flatpak/permissions.md`.

Invariantes:

- Use **somente** a flag `8` (`idle`). Nunca a flag `4` (`suspend`).
- Nunca bloqueie tampa, `systemctl suspend` ou o menu de suspensão.
- Sempre libere o recurso no desligamento; um backend que desaparece não pode deixar cookie órfão.
- Falha de um backend não pode derrubar a detecção nem a cadeia inteira.

## Invariantes de governança

### Política de IA do Flathub

- Agentes **nunca** geram `packaging/flatpak/*.yml` (manifesto).
- Agentes **nunca** abrem PR no Flathub.
- Agentes **nunca** respondem revisores do Flathub.
- O teste `tests/unit/test_packaging.py::test_flatpak_kit_has_no_manifest` garante que o kit não contém manifesto.

### Sem marcadores de spec em `packaging/`

`tests/unit/test_packaging.py` define `SPEC_MARKERS` e falha se qualquer arquivo em `packaging/` contiver `docs/`, `spec.md`, `AC-`, `T-<n>`, `DELIVERY_MAP` ou termos equivalentes de planejamento. Mantenha specs, designs e planos fora do empacotamento.

### Contrato do `.deb`

- Sem maintainer scripts (`postinst`, `prerm`, `postrm`): `test_no_maintainer_scripts`.
- Sem arquivos em `/etc/xdg/autostart/`: o autostart é opt-in em `~/.config/autostart`.
- Symlinks `/usr/bin/deskawake` e `/usr/bin/deskawake-launch` apontam para `/usr/lib/deskawake/bin/`.
- O `.deb` não pode conter `tests/`, `docs`, `__pycache__`, `*.pyc`, `screenshots` ou `org.local`.

### Logs e i18n

- Logs do daemon **sempre em inglês**; sem `_()` nos logs. Protegido por `test_daemon_log_lines_are_english`.
- Strings de UI e mensagens de erro usam `gettext` (`_()`).
- Catálogo principal: `po/pt_BR.po`, regenerado por `packaging/update-po.sh`.
- Catálogo do Plasmoid: `po/plasma_applet_br.com.manivasoftware.deskawake.po`, **separado** e não regenerado por `update-po.sh`.
- `packaging/check-po.sh` falha com fuzzy ou não traduzido; o CI roda nos dois catálogos.

## Quirks conhecidos

- **Pacotes de sistema no venv:** `--system-site-packages` é obrigatório; `gi` e `dbus` vêm de `python3-gi`/`python3-dbus`, não do PyPI. Cuidado com `uv.lock`/`uv sync`.
- **Barramento dos testes:** padrão isolado (`tests/dbus-session.conf`); `-m slow` ou `DESKAWAKE_TEST_REAL_BUS=1` usam o barramento real da sessão.
- **Isolamento de XDG:** os testes de integração definem `HOME`, `XDG_CONFIG_HOME` e `XDG_STATE_HOME` temporários; não grave em `~` durante testes.
- **Versão sincronizada:** `packaging/check-version.sh` valida `core/__init__.py`, `pyproject.toml`, `plasmoid/metadata.json` e `packaging/debian/changelog`. Referências de release em `README.md`, `README.en.md` e `data/br.com.manivasoftware.DeskAwake.metainfo.xml` não são checadas pelo script e precisam ser atualizadas à mão.
- **`docs/` transitório:** specs, designs e planos ficam em `docs/` **fora do commit** e **fora do `.gitignore`**. Para manter o `git status` limpo, use `.git/info/exclude` (local). Nunca rode `git add -A` sem conferir.
- **Conflito D-Bus local:** se uma instalação nativa estiver ativa, o daemon de desenvolvimento perde o nome D-Bus e a CLI fala com a instalação instalada. Encerre o daemon instalado ou use `dbus-run-session`.
- **`kpackagetool6` ausente no Mint 22.3:** o alvo KDE fica indisponível; não trate como falha de código.
- **GTK em Wayland:** o widget é X11; `--force` é apenas depuração.

## Fluxo de contribuição

- Nunca commite direto na `main`; use `feat/<nome>`, `fix/<nome>`, `docs/<nome>`, `test/<nome>` ou `ci/<nome>`.
- Conventional Commits: `feat:`, `fix:`, `docs:`, `test:`, `ci:`, `chore:`, `refactor:`.
- PRs empilhados: use `Refs #<issue>` no PR de cima e `Closes #<issue>` no PR que será mergeado para a `main`.
- A `main` tem ruleset com PR obrigatório, 1 aprovação, resolução de threads, branch atualizada e checks `test` e `flatpak`; o admin só faz bypass no modo `pull_request`.
- Antes de commitar: rode a suíte relevante, confira `git diff --cached` e garanta que não há segredos nem `docs/` no diff.
- Mudou o comportamento? Atualize testes primeiro (TDD quando possível) e depois a documentação durável.
