# Kit da KDE Store

Passo a passo para publicar o Plasmoid do DeskAwake 0.3.0.

## Artefato

- Arquivo: `br.com.manivasoftware.deskawake-0.3.0.tar.gz`
- Gerado por: `packaging/build-plasmoid.sh --output dist`
- ID do pacote: `br.com.manivasoftware.deskawake`
- Categoria: **Plasma 6 Applets → System Information** (utilidade mais próxima)
- Licença: **MIT**
- Site: https://manivasoftware.com.br/deskawake
- Código e bugs: https://github.com/mhenrique94/deskawake

## Dependência do daemon

O Plasmoid é apenas a interface: ele controla o daemon pelo D-Bus
`br.com.manivasoftware.DeskAwake`. A listagem é destinada a quem usa o daemon
via Flatpak (ou quer atualizar o Plasmoid isoladamente). O `.deb` e o
`install.sh --only-kde/--all` já instalam o Plasmoid; a descrição da loja
**precisa** deixar isso claro para evitar duas cópias do mesmo ID. Sem o
daemon, o applet mostra uma dica de instalação e não liga nada.

## Upload

1. Entrar em https://store.kde.org com a conta KDE Identity.
2. Criar o produto em **Plasma 6 Applets**.
3. Preencher nome e descrição em inglês e pt-BR usando os arquivos deste kit.
4. Anexar o `.tar.gz` gerado pelo release `v0.3.0`.
5. Adicionar preview (capturas em `assets/screenshots/`).
6. Publicar e aguardar a revisão.

## Checklist

- [ ] `packaging/build-plasmoid.sh --output dist` termina sem erro.
- [ ] `kpackagetool6 -t Plasma/Applet -i <pacote> --packageroot <tmp>` aceita o pacote.
- [ ] ID e versão conferem com `packaging/check-version.sh`.
- [ ] Descrição cita o daemon 0.3.0+ e os dois canais.
- [ ] Descrição em inglês e pt-BR anexadas.
- [ ] Preview enviado.
- [ ] Instalação por “Obter novos widgets” validada em Plasma 6 limpo.
