# Permissões do Flatpak

Permissões candidatas para o manifesto do DeskAwake. Aplique apenas as que os
testes exigirem; cada linha traz a justificativa e o que acontece sem ela.

| Permissão | Necessária? | Justificativa / efeito sem ela |
|---|---|---|
| `--socket=x11` | Sim no MATE/X11 | A UI GTK é X11. No KDE o launcher não abre GTK, mas o daemon e o Flatpak continuam válidos. Sem ela, a UI não abre. |
| `--share=ipc` | Sim no MATE/X11 | Necessária para GTK/X11 compartilhar memória com o servidor X. Sem ela, a UI falha ou fica lenta. |
| `--filesystem=xdg-config/autostart:create` | Sim para autostart | O login lê `~/.config/autostart` do host, não o sandbox. Sem ela, “Start with the system” não persiste. |
| `--talk-name=org.freedesktop.portal.Desktop` | Condicional | Inibição pelo portal `Inhibit`. Sem ela, o daemon cai para logind/telas. |
| `--system-talk-name=org.freedesktop.login1` | Condicional | Fallback de inibição via logind quando o portal não existe. Sem ela, cai para a cadeia de telas. |
| `--talk-name=org.freedesktop.ScreenSaver` | Condicional | Último fallback da cadeia de telas (`org.mate.ScreenSaver`/`org.gnome.SessionManager`). |
| `--talk-name=org.mate.ScreenSaver` | Condicional | Fallback específico do MATE. |
| `--talk-name=org.gnome.SessionManager` | Condicional | Fallback GSM. |
| `--talk-name=org.kde.Solid.PowerManagement` | Condicional | Confirmação do backend FDO no Plasma. |
| `--socket=session-bus` | Nunca | O acesso padrão ao barramento de sessão já cobre o daemon; não ampliar. |
| `--filesystem=home` | Nunca | Amplo demais; o autostart usa apenas `xdg-config/autostart:create`. |
| `--share=network` | Nunca | O app não usa rede. |
| `--socket=wayland` | Nunca | Não há UI Wayland nesta versão; o launcher recusa fora do KDE. |
| `--device=all` | Nunca | Não há acesso a dispositivos. |

## Observações

- A cadeia de inibição no Flatpak é portal → logind → telas; a flag usada é
  sempre 8 (`idle`). A flag 4 (`suspend`) nunca é usada.
- O autostart grava em `~/.config/autostart` do host; usuários com
  `XDG_CONFIG_HOME` customizado ficam no caminho padrão nesta rodada.
- Se o lint reclamar de permissões não usadas, remova as condicionais que os
  testes não exercitarem.
