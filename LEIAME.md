# Gravador de Tela

Programa simples que grava **tela + som**, mostra um **timer** e permite **agendar** (ex.: começar às 09:00 e terminar às 11:00). Os vídeos são salvos no seu computador (padrão: `Vídeos/Gravacoes`).

## Instalação
1. Instale o [Python 3](https://www.python.org/downloads/).
2. Instale o [FFmpeg](https://ffmpeg.org/download.html) e deixe o comando `ffmpeg` no PATH.
   - Windows: `winget install ffmpeg`
   - macOS: `brew install ffmpeg`
   - Linux: `sudo apt install ffmpeg`

## Uso
```
python gravador_tela.py
```
- **Gravar agora**: começa na hora.
- **Agendar**: preencha Início e Fim (HH:MM) e clique. O timer mostra a contagem regressiva e depois o tempo gravado. Para no horário de fim sozinho.
- **Parar**: encerra e salva o arquivo `.mp4`.

> O computador precisa ficar ligado e o programa aberto no horário agendado.

## Som do computador (Windows)
Para gravar o som do PC (não só o microfone), ative o dispositivo **"Mixagem estéreo" / "Stereo Mix"** em Configurações de Som → Gravação, e escolha ele na lista "Áudio".
