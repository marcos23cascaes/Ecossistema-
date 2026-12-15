"""
Gravador de Tela Simples
- Grava a tela e o som
- Mostra um timer durante a gravação
- Permite agendar: começa num horário e termina em outro (ex.: 09:00 às 11:00)
- Salva os vídeos no próprio computador

Requisitos: Python 3 e FFmpeg instalado (comando "ffmpeg" disponível no terminal).
Uso: python gravador_tela.py
"""

import os
import re
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, ttk

SISTEMA = sys.platform  # "win32", "darwin" ou "linux"
SEM_AUDIO = "(sem áudio)"


def achar_ffmpeg():
    """Usa o ffmpeg embutido no .exe (se houver); senão, o do PATH."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    nome = "ffmpeg.exe" if SISTEMA == "win32" else "ffmpeg"
    local = os.path.join(base, nome)
    return local if os.path.exists(local) else (shutil.which("ffmpeg") or "ffmpeg")


FFMPEG = achar_ffmpeg()


# ----------------------------------------------------------------- Telas ----

TODAS_TELAS = "Todas as telas"


def listar_telas():
    """Retorna {nome: (x, y, largura, altura)} de cada monitor. None = todas as telas."""
    telas = {}
    try:
        if SISTEMA == "win32":
            import ctypes
            from ctypes import wintypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)   # coordenadas em pixels reais
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                            ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

            monitores = []
            Callback = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                                          ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

            def cb(hmon, hdc, rect, data):
                info = MONITORINFO()
                info.cbSize = ctypes.sizeof(MONITORINFO)
                ctypes.windll.user32.GetMonitorInfoW(hmon, ctypes.byref(info))
                r = info.rcMonitor
                monitores.append((r.left, r.top, r.right - r.left, r.bottom - r.top, info.dwFlags & 1))
                return 1

            ctypes.windll.user32.EnumDisplayMonitors(None, None, Callback(cb), 0)
            for i, (x, y, w, h, principal) in enumerate(monitores, 1):
                nome = f"Tela {i} ({w}x{h})" + (" - principal" if principal else "")
                telas[nome] = (x, y, w, h)
        elif SISTEMA == "darwin":
            r = subprocess.run([FFMPEG, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                               capture_output=True, text=True, errors="ignore")
            video = r.stderr.split("audio devices:")[0]
            for idx, n in re.findall(r"\[(\d+)\] Capture screen (\d+)", video):
                telas[f"Tela {int(n) + 1}"] = idx
        else:
            r = subprocess.run(["xrandr", "--listmonitors"], capture_output=True, text=True)
            for i, (w, h, x, y) in enumerate(re.findall(r"(\d+)/\d+x(\d+)/\d+\+(\d+)\+(\d+)", r.stdout), 1):
                telas[f"Tela {i} ({w}x{h})"] = (int(x), int(y), int(w), int(h))
    except Exception:
        pass
    telas[TODAS_TELAS] = None
    return telas


# ---------------------------------------------------------------- FFmpeg ----

def listar_dispositivos_audio():
    """Retorna a lista de dispositivos de áudio disponíveis para gravar."""
    try:
        if SISTEMA == "win32":
            r = subprocess.run(
                [FFMPEG, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                capture_output=True, text=True, encoding="utf-8", errors="ignore",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            nomes = re.findall(r'"([^"]+)"\s*\(audio\)', r.stderr)
            return nomes
        if SISTEMA == "darwin":
            r = subprocess.run(
                [FFMPEG, "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                capture_output=True, text=True, errors="ignore",
            )
            parte = r.stderr.split("audio devices:")[-1]
            return re.findall(r"\[(\d+\] .+)", parte)
        # Linux (PulseAudio / PipeWire)
        return ["default"]
    except FileNotFoundError:
        return []


def montar_comando(arquivo, audio, tela=None, fps=30):
    cmd = [FFMPEG, "-hide_banner", "-y"]
    if SISTEMA == "win32":
        cmd += ["-f", "gdigrab", "-framerate", str(fps)]
        if tela:
            x, y, w, h = tela
            cmd += ["-offset_x", str(x), "-offset_y", str(y), "-video_size", f"{w}x{h}"]
        cmd += ["-i", "desktop"]
        if audio != SEM_AUDIO:
            cmd += ["-f", "dshow", "-i", f"audio={audio}"]
    elif SISTEMA == "darwin":
        idx_audio = audio.split("]")[0] if audio != SEM_AUDIO else "none"
        cmd += ["-f", "avfoundation", "-framerate", str(fps),
                "-capture_cursor", "1", "-i", f"{tela or 1}:{idx_audio}"]
    else:
        display = os.environ.get("DISPLAY", ":0")
        cmd += ["-f", "x11grab", "-framerate", str(fps)]
        if tela:
            x, y, w, h = tela
            cmd += ["-video_size", f"{w}x{h}", "-i", f"{display}+{x},{y}"]
        else:
            cmd += ["-i", display]
        if audio != SEM_AUDIO:
            cmd += ["-f", "pulse", "-i", audio]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2"]
    if audio != SEM_AUDIO:
        cmd += ["-c:a", "aac", "-b:a", "160k"]
    cmd.append(arquivo)
    return cmd


# ------------------------------------------------------------------- App ----

class GravadorApp:
    def __init__(self, root):
        self.root = root
        root.title("Gravador de Tela")
        root.resizable(False, False)

        self.processo = None
        self.inicio_gravacao = None
        self.fim_agendado = None
        self.inicio_agendado = None
        self.arquivo_atual = None

        pad = {"padx": 8, "pady": 4}

        # Pasta de destino
        tk.Label(root, text="Salvar em:").grid(row=0, column=0, sticky="w", **pad)
        self.pasta = tk.StringVar(value=os.path.join(os.path.expanduser("~"), "Videos", "Gravacoes"))
        tk.Entry(root, textvariable=self.pasta, width=40).grid(row=0, column=1, columnspan=2, **pad)
        tk.Button(root, text="...", command=self.escolher_pasta).grid(row=0, column=3, **pad)

        # Áudio
        tk.Label(root, text="Áudio:").grid(row=1, column=0, sticky="w", **pad)
        self.audio = tk.StringVar()
        self.combo_audio = ttk.Combobox(root, textvariable=self.audio, width=37, state="readonly")
        self.combo_audio.grid(row=1, column=1, columnspan=2, **pad)
        tk.Button(root, text="↻", command=self.carregar_audios).grid(row=1, column=3, **pad)

        # Tela
        tk.Label(root, text="Tela:").grid(row=2, column=0, sticky="w", **pad)
        self.tela = tk.StringVar()
        self.combo_tela = ttk.Combobox(root, textvariable=self.tela, width=37, state="readonly")
        self.combo_tela.grid(row=2, column=1, columnspan=2, **pad)
        tk.Button(root, text="↻", command=self.carregar_telas).grid(row=2, column=3, **pad)

        # Agendamento
        tk.Label(root, text="Início (HH:MM):").grid(row=3, column=0, sticky="w", **pad)
        self.hora_inicio = tk.StringVar(value="09:00")
        tk.Entry(root, textvariable=self.hora_inicio, width=8).grid(row=3, column=1, sticky="w", **pad)
        tk.Label(root, text="Fim (HH:MM):").grid(row=4, column=0, sticky="w", **pad)
        self.hora_fim = tk.StringVar(value="11:00")
        tk.Entry(root, textvariable=self.hora_fim, width=8).grid(row=4, column=1, sticky="w", **pad)

        # Botões
        botoes = tk.Frame(root)
        botoes.grid(row=5, column=0, columnspan=4, pady=8)
        self.bt_agendar = tk.Button(botoes, text="⏰ Agendar", width=12, command=self.agendar)
        self.bt_agendar.pack(side="left", padx=4)
        self.bt_gravar = tk.Button(botoes, text="● Gravar agora", width=12, fg="red", command=self.gravar_agora)
        self.bt_gravar.pack(side="left", padx=4)
        self.bt_parar = tk.Button(botoes, text="■ Parar", width=12, state="disabled", command=self.parar)
        self.bt_parar.pack(side="left", padx=4)

        # Timer e status
        self.timer = tk.Label(root, text="00:00:00", font=("Consolas", 32, "bold"))
        self.timer.grid(row=6, column=0, columnspan=4)
        self.status = tk.Label(root, text="Pronto.", fg="gray")
        self.status.grid(row=7, column=0, columnspan=4, pady=(0, 10))

        root.protocol("WM_DELETE_WINDOW", self.fechar)

        if not (os.path.exists(FFMPEG) or shutil.which(FFMPEG)):
            messagebox.showerror("FFmpeg não encontrado",
                                 "Instale o FFmpeg e deixe o comando 'ffmpeg' disponível no PATH.")
        self.carregar_audios()
        self.carregar_telas()
        self.tick()

    # ----------------------------------------------------------- interface --

    def escolher_pasta(self):
        p = filedialog.askdirectory(initialdir=self.pasta.get())
        if p:
            self.pasta.set(p)

    def carregar_audios(self):
        opcoes = listar_dispositivos_audio() + [SEM_AUDIO]
        self.combo_audio["values"] = opcoes
        self.audio.set(opcoes[0])

    def carregar_telas(self):
        self.telas = listar_telas()
        self.combo_tela["values"] = list(self.telas)
        self.tela.set(next(iter(self.telas)))

    def ler_hora(self, texto):
        h, m = texto.strip().split(":")
        agora = datetime.now()
        return agora.replace(hour=int(h), minute=int(m), second=0, microsecond=0)

    # ------------------------------------------------------------ gravação --

    def agendar(self):
        try:
            inicio = self.ler_hora(self.hora_inicio.get())
            fim = self.ler_hora(self.hora_fim.get())
        except Exception:
            messagebox.showerror("Horário inválido", "Use o formato HH:MM, ex.: 09:00")
            return
        if fim <= inicio:
            fim += timedelta(days=1)            # ex.: 23:00 às 01:00
        if datetime.now() >= fim:               # horário de hoje já passou -> amanhã
            inicio += timedelta(days=1)
            fim += timedelta(days=1)
        self.inicio_agendado = inicio
        self.fim_agendado = fim
        self.bt_agendar.config(state="disabled")
        self.bt_gravar.config(state="disabled")
        self.bt_parar.config(state="normal", text="✖ Cancelar")
        self.status.config(text=f"Agendado: {inicio:%d/%m %H:%M} até {fim:%d/%m %H:%M}", fg="blue")

    def gravar_agora(self):
        self.fim_agendado = None
        self.iniciar_gravacao()

    def iniciar_gravacao(self):
        pasta = self.pasta.get()
        os.makedirs(pasta, exist_ok=True)
        self.arquivo_atual = os.path.join(pasta, f"gravacao_{datetime.now():%Y-%m-%d_%H-%M-%S}.mp4")
        cmd = montar_comando(self.arquivo_atual, self.audio.get(), self.telas.get(self.tela.get()))
        kwargs = {"stdin": subprocess.PIPE, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if SISTEMA == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        try:
            self.processo = subprocess.Popen(cmd, **kwargs)
        except FileNotFoundError:
            messagebox.showerror("Erro", "FFmpeg não encontrado.")
            return
        self.inicio_gravacao = datetime.now()
        self.inicio_agendado = None
        self.bt_agendar.config(state="disabled")
        self.bt_gravar.config(state="disabled")
        self.bt_parar.config(state="normal", text="■ Parar")
        fim = f" (termina às {self.fim_agendado:%H:%M})" if self.fim_agendado else ""
        self.status.config(text=f"Gravando...{fim}", fg="red")

    def parar(self):
        if self.processo:
            proc, arquivo = self.processo, self.arquivo_atual
            self.processo = None

            def finalizar():
                try:
                    proc.stdin.write(b"q")      # pede ao ffmpeg para fechar o arquivo corretamente
                    proc.stdin.flush()
                    proc.wait(timeout=15)
                except Exception:
                    proc.kill()
            threading.Thread(target=finalizar, daemon=True).start()
            self.status.config(text=f"Salvo em: {arquivo}", fg="green")
        else:
            self.status.config(text="Agendamento cancelado.", fg="gray")
        self.inicio_gravacao = None
        self.inicio_agendado = None
        self.fim_agendado = None
        self.timer.config(text="00:00:00")
        self.bt_agendar.config(state="normal")
        self.bt_gravar.config(state="normal")
        self.bt_parar.config(state="disabled", text="■ Parar")

    # --------------------------------------------------------------- timer --

    def tick(self):
        agora = datetime.now()
        if self.inicio_agendado and agora >= self.inicio_agendado:
            self.iniciar_gravacao()
        elif self.inicio_agendado:
            falta = self.inicio_agendado - agora
            self.timer.config(text="-" + self.formatar(falta), fg="blue")

        if self.processo:
            if self.processo.poll() is not None:       # ffmpeg parou sozinho (erro)
                self.processo = None
                self.parar()
                self.status.config(text="A gravação parou inesperadamente. Verifique o áudio/FFmpeg.", fg="orange")
            else:
                self.timer.config(text=self.formatar(agora - self.inicio_gravacao), fg="red")
                if self.fim_agendado and agora >= self.fim_agendado:
                    self.parar()
        self.root.after(500, self.tick)

    @staticmethod
    def formatar(delta):
        s = int(delta.total_seconds())
        return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"

    def fechar(self):
        if self.processo or self.inicio_agendado:
            if not messagebox.askyesno("Sair", "Há gravação/agendamento ativo. Parar e sair?"):
                return
            self.parar()
        self.root.after(1500, self.root.destroy)


if __name__ == "__main__":
    root = tk.Tk()
    GravadorApp(root)
    root.mainloop()
