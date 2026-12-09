# DeskAwake

[![CI](https://github.com/mhenrique94/deskawake/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mhenrique94/deskawake/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

**Português** · [English](README.en.md)

Mantém a tela acesa e o sistema acordado enquanto você precisa — sem janela convencional, sem barra de tarefas, sem `Alt+Tab`.

Funciona em **Linux Mint 22.3 MATE (X11)** e **Kubuntu 26.04 / KDE Plasma 6.6 (Wayland)**: widget GTK3 no MATE e Plasmoid nativo no Plasma.

> Versão `0.3.0`, licença MIT.

## O que ele faz

- Impede o bloqueio/apagamento da tela e a suspensão **por inatividade** enquanto está ligado.
- Fica na área de trabalho, atrás das janelas e arrastável; no Plasma, tamanho e posição são lembrados pelo próprio Plasma.
- Sempre inicia desligado; `Sair` libera os bloqueios imediatamente.
- Oferece a CLI `deskawake` para terminal, atalhos e diagnóstico.

## O que ele não faz

- **Não** bloqueia o fechamento da tampa nem a suspensão manual (`systemctl suspend` ou o menu do sistema).
- **Não** substitui o bloqueio de tela do sistema; ele só evita a inatividade.
- **Não** adiciona o Plasmoid automaticamente: use “Adicionar widgets”.

## Canais de distribuição

| Canal | Para quem | UI |
|---|---|---|
| `.deb` | MATE/X11 e KDE Plasma | widget GTK no MATE; Plasmoid no KDE |
| `install.sh` | perfil do usuário, sem `sudo` | idem |
| KDE Store | quem usa o daemon via Flatpak | Plasmoid (requer o daemon 0.3.0+) |
| Flatpak | MATE/X11 e KDE Plasma | GTK no MATE; só daemon no KDE |

O Plasmoid é só a interface: ele controla o daemon `br.com.manivasoftware.DeskAwake` pelo D-Bus. O `.deb` e o `install.sh --only-kde/--all` **já instalam o Plasmoid**; não instale outra cópia pela KDE Store. A listagem da KDE Store é para quem usa o daemon via Flatpak (ou quer atualizar o Plasmoid isoladamente) e requer o daemon 0.3.0+.

## Instalação

### Via `.deb` (recomendada)

Baixe o pacote em [Releases](https://github.com/mhenrique94/deskawake/releases/latest) e instale:

```bash
sudo apt install ./deskawake_0.3.0_all.deb
```

`sudo dpkg -i ./deskawake_0.3.0_all.deb` funciona como fallback, mas não resolve dependências; rode `sudo apt install -f` depois.

O pacote instala para todos os usuários em `/usr/lib/deskawake` e `/usr/bin/deskawake` (além de `deskawake-launch`). A configuração (`~/.config/deskawake`) e o estado (`~/.local/state/deskawake`) continuam por usuário e são preservados na remoção.

### Flatpak

O Flatpak entrega o daemon, o widget GTK e a CLI. No MATE/X11 o comando padrão abre o widget; no KDE Plasma ele inicia somente o daemon e o Plasmoid do host controla o app.

```bash
flatpak run br.com.manivasoftware.DeskAwake
```

- Config: `~/.var/app/br.com.manivasoftware.DeskAwake/config/deskawake/`
- Estado/log: `~/.var/app/br.com.manivasoftware.DeskAwake/.local/state/deskawake/`
- Autostart: `~/.config/autostart/deskawake-*.desktop` (no host, via permissão estreita)
- Sem GTK em Wayland não-KDE: o launcher informa que a UI exige X11.

O status da submissão ao Flathub, quando houver, será publicado nas notas do release; por enquanto, use o `.deb` ou `install.sh`.

### Por usuário (sem `sudo`)

```bash
./install.sh
./install.sh --only-mate
./install.sh --only-kde
./install.sh --all
```

- Sem flag, o desktop é detectado automaticamente. `--only-mate` instala daemon + widget GTK; `--only-kde`, daemon + Plasmoid; `--all` instala o que estiver disponível.
- Para ver as dependências e os comandos de instalação: `./install.sh --install-deps`.
- Se `~/.local/bin` não estiver no `PATH`, adicione ao Bash:

  ```bash
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
  source ~/.bashrc
  ```

- No Kubuntu, depois de instalar, adicione o DeskAwake em “Adicionar widgets”.
- O autostart deixou de ser system-wide: ative “Iniciar com o sistema” no menu do widget ou do Plasmoid.
- `kpackagetool6` não existe no Linux Mint 22.3; nesse sistema o alvo KDE fica indisponível.

### Coexistência

As instalações nativas (`.deb` e `install.sh`) não devem coexistir. Rode `./uninstall.sh` antes de instalar o `.deb`. O Flatpak é independente e pode coexistir com o `.deb`; ele usa config/estado próprios no sandbox.

- Com o pacote system-wide presente, `./install.sh` recusa e pede `apt remove deskawake`.
- `./uninstall.sh` apenas avisa que o pacote não é removido por ele.
- `./verify.sh` aceita as duas instalações e avisa se ambas existirem.

### Integridade

Cada release publica o `.deb`, o código-fonte `deskawake-0.3.0.tar.gz`, o pacote da KDE Store `br.com.manivasoftware.deskawake-0.3.0.tar.gz` e o `SHA256SUMS`. Baixe os arquivos e confira no diretório dos downloads:

```bash
sha256sum -c SHA256SUMS
```

O HTTPS e o SHA-256 garantem a integridade; não há assinatura GPG nem repositório APT.

## Uso

```bash
deskawake on       # liga; imprime "on"
deskawake off      # desliga; imprime "off"
deskawake toggle   # alterna
deskawake status   # 0 = on, 1 = off/error, 3 = daemon inacessível
deskawake ui       # abre o widget GTK (recusa Wayland sem --force)
```

No MATE, clique no toggle do widget. O menu oferece `Ativar/Desativar`, `Tema`, `Iniciar com o sistema`, `Sobre o DeskAwake…` e `Sair`.

No Plasma, use o toggle do Plasmoid ou o menu hamburguer com `Ativar/Desativar`, `Iniciar com o sistema` e `Sair`.

A UI sai em inglês por padrão e em português do Brasil quando `LANG=pt_BR.UTF-8` (ou o idioma do sistema for pt-BR).

## Atualização

A atualização é manual: baixe o `.deb` da versão nova e instale por cima com `sudo apt install ./deskawake_<nova>_all.deb`. O upgrade de 0.1.0 para 0.2.0 remove os arquivos `org.local.*` antigos e troca o serviço D-Bus. **Saia e entre na sessão** depois do upgrade para encerrar o daemon antigo (`org.local.*`), que pode continuar até o logout. Config/estado são preservados. Na atualização de 0.2.0 para 0.3.0 não há migração de dados; basta instalar por cima. Não há auto-update nem repositório APT nesta versão.

## Remoção

System-wide:

```bash
sudo apt remove deskawake
```

Por usuário:

```bash
./uninstall.sh
./uninstall.sh --purge
```

`--purge` também remove `~/.config/deskawake`. Sem ele, configuração e estado são preservados. O `uninstall.sh` remove os autostarts criados pelos toggles; para remover manualmente, apague `~/.config/autostart/deskawake-daemon.desktop` e/ou `deskawake-widget.desktop`.

## Diagnóstico

```bash
deskawake status
./verify.sh
systemd-inhibit --list
```

- `./verify.sh` imprime uma linha `[ok]`/`[falha]` por checagem e termina sempre com o DeskAwake **OFF**.
- `systemd-inhibit --list` mostra a inibição `DeskAwake` enquanto o estado é `on`.
- O log fica em `~/.local/state/deskawake/daemon.log`, com rotação para `daemon.log.1` em 256 KB.

## Limitações

- **Tampa e suspensão manual:** continuam funcionando com o DeskAwake ligado. Fechar a tampa ainda suspende o notebook; `systemctl suspend` e o menu do sistema também.
- **Plasmoid:** a adição à área de trabalho é manual, em “Adicionar widgets”. Após remover o pacote, ele some no próximo login.
- **`kpackagetool6`:** ausente no Mint 22.3, então o alvo KDE é indisponível nessa distro.
- **GTK no Wayland:** o widget GTK é bloqueado em Wayland; `--force` é apenas para depuração.
- **`Configurar` do Plasmoid:** abre as configurações nativas do Plasma, sem categorias próprias.
- **Atualização 0.1.0 → 0.2.0:** o daemon antigo (`org.local.*`) pode continuar até o logout; saia e entre na sessão.
- **Remoção com daemon ativo:** após `sudo apt remove deskawake`, um daemon em execução continua até o logout. Saia e entre na sessão para encerrá-lo.
- **Autostart opt-in:** nada sobe no login até você ativar “Iniciar com o sistema”; desative no mesmo menu ou remova `~/.config/autostart/deskawake-*.desktop`.
- **MATE — “Mostrar área de trabalho”:** o Marco pode ocultar o widget; ele volta ao restaurar.

## Contribuição

Contribuições são bem-vindas — inclusive issues e pull requests em inglês. Leia o [CONTRIBUTING.md](CONTRIBUTING.md) para montar o ambiente, rodar os testes e entender o código. O projeto segue o [Código de Conduta](CODE_OF_CONDUCT.md); dúvidas vão para as [Discussions](https://github.com/mhenrique94/deskawake/discussions) e vulnerabilidades devem ser relatadas em privado conforme o [SECURITY.md](SECURITY.md).

## Créditos e licença

Desenvolvido por **Marcelo Silva · Maniva Software** — [https://manivasoftware.com.br](https://manivasoftware.com.br).

Versão `0.3.0`. Licença MIT.

Marcelo Silva, MANIVA SOFTWARE E TECNOLOGIA LTDA - CNPJ 66.739.634/0001-79
