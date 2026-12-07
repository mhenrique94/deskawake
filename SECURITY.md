# Política de segurança

> **English note:** security reports are welcome in English. Please use the private channels below instead of a public issue.

## Versões suportadas

| Versão | Suporte |
|---|---|
| `0.2.x` | recebe correções de segurança |
| `0.1.x` e anteriores | sem suporte; atualize para `0.2.x` |

O DeskAwake é um app desktop que roda na sessão do usuário, sem serviço de rede próprio e sem repositório APT. O suporte é feito pela última versão publicada nas Releases e pelo código da branch `main`.

## Como relatar

**Não abra issue pública para vulnerabilidades.** Use, em ordem de preferência:

1. **GitHub Private Vulnerability Reporting** (canal principal): [Relatar vulnerabilidade em privado](https://github.com/mhenrique94/deskawake/security/advisories/new). O relato fica visível somente para você e para os mantenedores.
2. **E-mail** (fallback, se o formulário não estiver disponível): [contato@manivasoftware.com.br](mailto:contato@manivasoftware.com.br), com o assunto `DeskAwake security`.

Inclua, quando possível:

- Versão do DeskAwake (`deskawake status`, `dpkg -l deskawake` ou `flatpak info br.com.manivasoftware.DeskAwake`).
- Canal de instalação: `.deb`, `install.sh`, Flatpak ou KDE Store (Plasmoid).
- Distribuição, ambiente gráfico (MATE/KDE), sessão (X11/Wayland) e versão do Plasma quando aplicável.
- Passos para reproduzir, impacto esperado e uma prova de conceito mínima.
- Trechos de log relevantes **sem** dados pessoais, tokens, chaves ou caminhos privados.

## Escopo

São considerados dentro do escopo:

- **Daemon e contrato D-Bus:** `br.com.manivasoftware.DeskAwake` em `core/daemon.py`, incluindo os métodos `SetActive`, `Toggle`, `GetState`, `GetLastError`, `GetDaemonAutostart`, `SetDaemonAutostart` e `Quit`.
- **CLI e launcher:** `deskawake` (`on`, `off`, `toggle`, `status`, `daemon`, `ui`) e `deskawake-launch`.
- **Autostart:** arquivos `~/.config/autostart/deskawake-*.desktop` e o toggle “Iniciar com o sistema”.
- **Empacotamento:** scripts `install.sh`, `uninstall.sh`, `verify.sh`, `packaging/` (`.deb`, KDE Store e kit do Flatpak) e as permissões do sandbox Flatpak.
- **Plasmoid:** QML em `plasmoid/` e a comunicação dele com o daemon.

Fora do escopo:

- Vulnerabilidades em dependências de terceiros (GTK, D-Bus, Plasma, `systemd`): reporte ao projeto upstream; se o DeskAwake precisar de uma mitigação, avise mesmo assim.
- Engenharia social, phishing ou problemas no computador do usuário que não envolvam o DeskAwake.
- Falhas que exigem acesso físico ou privilégios de root já estabelecidos.
- Relatos sobre a política de IA do Flathub ou sobre o processo de revisão do Flathub; esses assuntos seguem os canais do próprio Flathub.

## Processo

- Confirmamos o recebimento pelo canal usado no relato.
- Investigamos, pedimos informações adicionais se necessário e combinamos um prazo de correção conforme a gravidade e a disponibilidade do mantenedor.
- **Não há SLA rígido** nem recompensa financeira. O compromisso é analisar de boa-fé e divulgar a correção de forma coordenada.
- Pedimos que você não publique detalhes exploráveis antes de uma correção ou de um prazo combinado.
- Se desejar, damos crédito no aviso de segurança ou nas notas da release.

Obrigado por ajudar a manter o DeskAwake seguro.
