# DeskAwake

O DeskAwake mantém a tela desbloqueada e o sistema acordado enquanto estiver
ativo. Use o interruptor do applet, do widget ou da linha de comando para
ligar e desligar.

O applet é apenas a interface: ele controla o daemon do DeskAwake pelo D-Bus.
Instale o daemon pelo pacote `.deb` ou pelo `install.sh` (o suporte via
Flatpak ficará disponível quando publicado) para ter o daemon e o comando
`deskawake`. O `.deb` e o `install.sh` já trazem o Plasmoid; não adicione outra
cópia pela loja — use esta listagem apenas para atualizar o applet
isoladamente ou junto de uma futura instalação Flatpak. Sem o daemon, o applet
mostra uma dica de instalação e não altera nada.

- Inibe apenas a ociosidade: fechar a tampa ou suspender manualmente continua funcionando.
- Inglês e português do Brasil.
- Licença MIT.
- Código e problemas: https://github.com/mhenrique94/deskawake
