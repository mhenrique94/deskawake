# DeskAwake

O DeskAwake mantém a tela desbloqueada e o sistema acordado enquanto estiver
ativo. Use o interruptor do applet, do widget ou da linha de comando para
ligar e desligar.

O applet é apenas a interface: ele controla o daemon do DeskAwake pelo D-Bus.
Esta listagem é para o daemon via Flatpak (ou para atualizar o applet
isoladamente): instale o Flatpak DeskAwake 0.3.0+ para ter o daemon e o comando
`deskawake`. O `.deb` e o `install.sh` já trazem o Plasmoid; não adicione outra
cópia pela loja. Sem o daemon, o applet mostra uma dica de instalação e não
altera nada.

- Inibe apenas a ociosidade: fechar a tampa ou suspender manualmente continua funcionando.
- Inglês e português do Brasil.
- Licença MIT.
- Código e problemas: https://github.com/mhenrique94/deskawake
