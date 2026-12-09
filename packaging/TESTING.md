# Matriz de testes manuais

Checklist para validar o DeskAwake 0.3.0 antes de publicar. Use uma máquina
limpa ou uma sessão de teste; anote o resultado de cada linha no PR.

## Pré-requisitos

| Item | Como obter |
|---|---|
| `.deb` | artifact `deskawake-pr-<sha>` do CI, ou `packaging/build-all.sh --output dist` |
| Pacote da KDE Store | `dist/br.com.manivasoftware.deskawake-0.3.0.tar.gz` |
| Flatpak | build local com `org.flatpak.Builder` após o manifesto |
| Sessão MATE/X11 | login real no MATE (não usar Xephyr para o gate final) |
| Sessão Plasma 6 | X11 ou Wayland, Plasma 6.4+ |

## 1. Upgrade 0.2.0 → 0.3.0 (MATE/X11)

| Passo | Resultado esperado |
|---|---|
| Instalar o `.deb` 0.2.0 e abrir o widget uma vez | Widget e daemon `br.com.manivasoftware.DeskAwake` ativos |
| `sudo apt install ./deskawake_0.3.0_all.deb` | Instalação sem erro nem maintainer script |
| `dpkg -L deskawake \| grep org.local` | Sem saída |
| `ls /usr/share/dbus-1/services/br.com.manivasoftware.DeskAwake.service` | Arquivo presente |
| `ls /etc/xdg/autostart/deskawake-*` | Sem arquivos |
| `ls ~/.local/state/deskawake/daemon.log` | Log preservado (se existia) |
| Sair e entrar na sessão | Daemon 0.2.0 encerrado; só o 0.3.0 responde |

## 2. Menu e widget (MATE/X11, `.deb`)

| Passo | Resultado esperado |
|---|---|
| Abrir `DeskAwake` no menu | Widget GTK aparece; nenhum daemon duplicado |
| `deskawake status` | `off`, exit 1 |
| Clicar no interruptor | Estado `on`; spinner some; `deskawake status` → `on`, exit 0 |
| `systemd-inhibit --list \| grep -i deskawake` | Linha com `idle` e `DeskAwake active` |
| Fechar a tampa / `systemctl suspend` | Suspensão continua funcionando (não é bloqueada) |
| Clicar de novo | Estado `off`; inibição some |
| `LANG=pt_BR.UTF-8 deskawake --help` | Ajuda em português; nomes de comando em inglês |
| Menu do widget | `Ativar/Desativar`, `Tema`, `Iniciar com o sistema`, `Sobre`, `Sair` em pt-BR |
| Sair | Widget fecha; `deskawake status` → `off`, exit 3 |

## 3. Autostart (MATE/X11)

| Passo | Resultado esperado |
|---|---|
| Ativar “Start with the system” no widget | `~/.config/autostart/deskawake-widget.desktop` criado com `Exec` absoluto do launcher |
| Sair e entrar na sessão | Widget abre automaticamente |
| Desativar o toggle | Arquivo removido |
| Sair e entrar novamente | Widget não abre |
| Ativar via Plasmoid (KDE) | `~/.config/autostart/deskawake-daemon.desktop` criado com `--daemon-only` |

## 4. Plasmoid (Plasma 6)

| Passo | Resultado esperado |
|---|---|
| `kpackagetool6 -t Plasma/Applet -i br.com.manivasoftware.deskawake-0.3.0.tar.gz` | Instala o pacote |
| Adicionar widgets | “DeskAwake” aparece com ícone próprio |
| Abrir o applet | Mostra o estado; liga/desliga pelo interruptor |
| Sem daemon (parar com `pkill -f 'deskawake daemon'`) | Tooltip com a dica de instalação; toggle não chama D-Bus |
| Ligar o autostart no menu | Arquivo em `~/.config/autostart`; desligar remove |
| `LANG=pt_BR.UTF-8` | Menu e tooltip em português |

## 5. KDE nativo (`.deb`)

| Passo | Resultado esperado |
|---|---|
| Abrir `DeskAwake` no menu | Só o daemon inicia; nenhuma janela GTK |
| Usar o Plasmoid | Controla o daemon normalmente |
| `deskawake status` | Reflete o estado do Plasmoid |

## 6. Flatpak — MATE/X11

| Passo | Resultado esperado |
|---|---|
| `flatpak run br.com.manivasoftware.DeskAwake` | Daemon sobe como filho e o widget GTK abre |
| Ligar/desligar | Inibição ativa/desativa; porta e sistema respondem |
| Sair do widget | Daemon filho encerra |
| Autostart pelo widget | `~/.config/autostart/deskawake-widget.desktop` com `flatpak run …` |
| `LANG=pt_BR.UTF-8 flatpak run …` | UI em português |

## 7. Flatpak — KDE Plasma

| Passo | Resultado esperado |
|---|---|
| Primeira execução | Notificação única recomendando o Plasmoid; sem GTK |
| `flatpak ps` | Daemon em execução |
| Plasmoid do host | Controla o daemon do Flatpak |
| Segunda execução | Nenhuma notificação nova |
| `~/.config/autostart/deskawake-daemon.desktop` | `Exec=flatpak run --command=deskawake-launch … --daemon-only` |

## 8. Coexistência `.deb` + Flatpak

| Passo | Resultado esperado |
|---|---|
| Instalar `.deb` e Flatpak | `verify.sh` avisa sobre a coexistência e os caminhos do Flatpak |
| Abrir o menu do Flatpak no KDE | Só daemon; Plasmoid enxerga o daemon Flatpak |
| Remover o `.deb` | Flatpak continua funcionando |

## 9. Wayland não-KDE

| Passo | Resultado esperado |
|---|---|
| Em GNOME Wayland, `deskawake-launch` | Exit 1 com mensagem clara de que a UI GTK exige X11 |
| Nenhum daemon invisível | `pgrep -f 'deskawake daemon'` não mostra processo novo |

## 10. Desinstalação

| Passo | Resultado esperado |
|---|---|
| `./uninstall.sh` (per-user) | Remove código, launchers, serviço, desktop, metainfo, ícone, Plasmoid e autostarts |
| Config/estado | Preservados; `--purge` remove a config e o estado |
| `sudo apt remove deskawake` | Remove os arquivos do `.deb`, sem resíduos `org.local` |

## Registro

Para cada linha, marque `ok`, `falhou` ou `n/a` e anexe a saída relevante no PR.
O gate MATE exige as seções 1–3 e 10 com `ok` antes do merge.
