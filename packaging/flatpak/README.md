# Kit do Flatpak

Este diretório prepara a submissão ao Flathub **sem** conter o manifesto: a
política de IA do Flathub exige que o manifesto, o commit, a descrição e as
respostas de revisão sejam escritos pelo mantenedor humano. O agente de IA não
gera o `*.yml`, não abre o PR e não responde aos revisores.

## Runtime e dependências

- Runtime: `org.gnome.Platform//50`
- SDK: `org.gnome.Sdk//50`
- `dbus-python` 1.3.2 empacotado no manifesto a partir do tarball upstream (não existe no runtime).
- Código e assets vêm do tarball do release `v0.3.0`:
  `https://github.com/mhenrique94/deskawake/releases/download/v0.3.0/deskawake-0.3.0.tar.gz`

## Comandos

```bash
# build local (instala o builder do Flathub na primeira vez)
flatpak install --user flathub org.flatpak.Builder
flatpak run --command=flatpak-builder org.flatpak.Builder \
  --user --install --force-clean build-dir \
  packaging/flatpak/br.com.manivasoftware.DeskAwake.yml

# lint (o mesmo usado pelo Flathub)
flatpak run --command=flatpak-builder-lint org.flatpak.Builder \
  manifest packaging/flatpak/br.com.manivasoftware.DeskAwake.yml

# execução
flatpak run br.com.manivasoftware.DeskAwake
```

## Estrutura esperada do manifesto (escrito pelo mantenedor)

- `app-id: br.com.manivasoftware.DeskAwake`
- `runtime: org.gnome.Platform`, `runtime-version: "50"`, `sdk: org.gnome.Sdk`
- `command: deskawake-launch`
- módulo `dbus-python` 1.3.2 (tarball upstream, build com `setup.py`)
- módulo principal com `buildsystem: simple`, copiando:
  - `core/`, `ui_gtk/`, `assets/`, `bin/deskawake`, `bin/deskawake-launch` para `/app/lib/deskawake/`
  - symlinks em `/app/bin/deskawake` e `/app/bin/deskawake-launch`
  - `data/*.desktop`, `data/*.metainfo.xml`, ícone e o catálogo
    `po/pt_BR.po` → `/app/share/locale/pt_BR/LC_MESSAGES/deskawake.mo`
  - serviço D-Bus opcional com o `@EXEC@` renderizado para
    `Exec=/app/bin/deskawake daemon` (o fluxo principal do Flatpak usa o
    launcher, não a ativação D-Bus); **não** copie o template cru
  - **não** instale o Plasmoid dentro do sandbox: ele é um pacote do host
    (KDE Store), fora do escopo do Flatpak
- permissões: ver `permissions.md`

## Checklist de submissão

- [ ] Manifesto escrito pelo mantenedor (sem IA).
- [ ] `flatpak-builder-lint` sem erros.
- [ ] Build e execução validados no MATE/X11 e no KDE Plasma.
- [ ] Permissões justificadas em `permissions.md`.
- [ ] Fork de `flathub/flathub`, branch a partir de `new-pr`, PR contra `new-pr`.
- [ ] Divulgação de material gerado por IA no app/PR, conforme a política.
- [ ] `packaging/flatpak/br.com.manivasoftware.DeskAwake.yml` só é adicionado
      quando o mantenedor escrever o manifesto; o workflow `flatpak.yml` passa
      a rodar nesse momento.

## Teste rápido

`packaging/flatpak/test-flatpak.sh` valida a presença do manifesto, roda o
build e o lint quando `flatpak`/`org.flatpak.Builder` estão disponíveis e
executa o smoke test no MATE/X11 e no KDE. Sem manifesto, o script explica o
que falta e sai com código 0 (nada a testar).
