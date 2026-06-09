#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Installer "Sposta Marcatori" per DaVinci Resolve
================================================

GUI di installazione DPI-aware: si adatta a monitor 4K e a qualunque
risoluzione/scaling di Windows. Copia il plugin nella cartella Scripts/Edit
di DaVinci Resolve in modo che compaia in Workspace -> Scripts -> Edit.

Il file del plugin viene impacchettato dentro l'eseguibile a build time
(vedi build.py) come 'plugin_payload.py'. In esecuzione da sorgente, in
mancanza del payload, l'installer prova a usare il plugin nella cartella
superiore.
"""

import os
import sys
import ctypes
import shutil
import subprocess
import traceback

import tkinter as tk
from tkinter import ttk, filedialog


PLUGIN_INSTALL_NAME = "Sposta Marcatori.py"
APP_TITLE = "Installazione Sposta Marcatori"

# Palette (look piatto e moderno)
COL_BG = "#1e2126"
COL_CARD = "#262a31"
COL_FG = "#e8eaed"
COL_SUB = "#9aa0a6"
COL_ACCENT = "#3d7eff"
COL_ACCENT_HOVER = "#5a92ff"
COL_OK = "#34c759"
COL_ERR = "#ff5c5c"
COL_BORDER = "#3a3f48"


# ---------------------------------------------------------------------------
# DPI awareness (prima di creare qualunque finestra)
# ---------------------------------------------------------------------------
def enable_dpi_awareness():
    """Rende il processo DPI-aware su Windows per evitare il blur e ottenere
    le dimensioni reali dei pixel su schermi 4K / ad alto scaling."""
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE = 2
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Percorsi
# ---------------------------------------------------------------------------
def resource_path(rel):
    """Percorso di una risorsa, sia da sorgente che da exe PyInstaller."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def find_payload():
    """Trova il sorgente del plugin da installare.
    1) plugin_payload.py impacchettato nell'exe;
    2) '../Sposta Marcatori.py' quando si esegue da sorgente."""
    bundled = resource_path("plugin_payload.py")
    if os.path.isfile(bundled):
        return bundled
    here = os.path.dirname(os.path.abspath(__file__))
    candidate = os.path.join(here, "..", PLUGIN_INSTALL_NAME)
    if os.path.isfile(candidate):
        return os.path.abspath(candidate)
    return None


def default_target_dir():
    appdata = os.environ.get("APPDATA", "")
    return os.path.join(
        appdata, "Blackmagic Design", "DaVinci Resolve", "Support",
        "Fusion", "Scripts", "Edit")


def read_version():
    for path in (resource_path("VERSION"),
                 os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "..", "VERSION")):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                v = fh.read().strip()
                if v:
                    return v
        except Exception:
            continue
    return ""


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------
class InstallerApp:
    def __init__(self, root):
        self.root = root
        self.version = read_version()
        self.payload = find_payload()
        self.target_dir = tk.StringVar(value=default_target_dir())

        # --- scaling in base al DPI reale ---
        root.update_idletasks()
        dpi = root.winfo_fpixels("1i")  # pixel per pollice del monitor
        self.scale = max(1.0, dpi / 96.0)
        # tk scaling usa punti da 1/72": allinea i font di default al DPI.
        root.tk.call("tk", "scaling", dpi / 72.0)

        self._build_fonts()
        self._build_window()
        self._build_styles()
        self._build_ui()

    # px scalati in base al DPI
    def s(self, px):
        return int(round(px * self.scale))

    def _build_fonts(self):
        import tkinter.font as tkfont
        # Le size dei font sono in PUNTI: scalano con 'tk scaling'.
        self.f_title = tkfont.Font(family="Segoe UI", size=20, weight="bold")
        self.f_sub = tkfont.Font(family="Segoe UI", size=11)
        self.f_body = tkfont.Font(family="Segoe UI", size=11)
        self.f_small = tkfont.Font(family="Segoe UI", size=9)
        self.f_btn = tkfont.Font(family="Segoe UI", size=12, weight="bold")
        self.f_mono = tkfont.Font(family="Consolas", size=10)

    def _build_window(self):
        self.root.title(APP_TITLE)
        self.root.configure(bg=COL_BG)

        # Dimensione desiderata, ma mai oltre il 90% dello schermo:
        # cosi' resta usabile sia su 4K che su laptop piccoli.
        want_w, want_h = self.s(640), self.s(560)
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        w = min(want_w, int(sw * 0.9))
        h = min(want_h, int(sh * 0.9))
        x = (sw - w) // 2
        y = (sh - h) // 3
        self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
        self.root.minsize(self.s(480), self.s(440))
        try:
            self.root.iconbitmap(default="")
        except Exception:
            pass

    def _build_styles(self):
        self.style = ttk.Style(self.root)
        try:
            self.style.theme_use("clam")
        except Exception:
            pass
        self.style.configure("TFrame", background=COL_BG)
        self.style.configure("Card.TFrame", background=COL_CARD)
        self.style.configure("TLabel", background=COL_BG, foreground=COL_FG,
                             font=self.f_body)
        self.style.configure("Card.TLabel", background=COL_CARD,
                             foreground=COL_FG, font=self.f_body)
        self.style.configure("Sub.TLabel", background=COL_BG, foreground=COL_SUB,
                             font=self.f_sub)
        self.style.configure("Title.TLabel", background=COL_BG, foreground=COL_FG,
                             font=self.f_title)
        self.style.configure("TEntry", fieldbackground=COL_CARD,
                             foreground=COL_FG, bordercolor=COL_BORDER,
                             insertcolor=COL_FG, padding=self.s(6))
        self.style.map("TEntry", fieldbackground=[("focus", COL_CARD)])

        # Progressbar
        self.style.configure("Acc.Horizontal.TProgressbar",
                             background=COL_ACCENT, troughcolor=COL_CARD,
                             bordercolor=COL_CARD, lightcolor=COL_ACCENT,
                             darkcolor=COL_ACCENT)

    def _build_ui(self):
        pad = self.s(28)
        outer = ttk.Frame(self.root, style="TFrame")
        outer.pack(fill="both", expand=True, padx=pad, pady=pad)

        # Header
        title = ttk.Label(outer, text="Sposta Marcatori", style="Title.TLabel")
        title.pack(anchor="w")
        sub_txt = "Plugin per DaVinci Resolve"
        if self.version:
            sub_txt += "   ·   v%s" % self.version
        ttk.Label(outer, text=sub_txt, style="Sub.TLabel").pack(
            anchor="w", pady=(self.s(2), self.s(18)))

        # Descrizione
        desc = ("Questa procedura installa il plugin nella cartella Scripts di "
                "DaVinci Resolve.\nDopo l'installazione lo troverai in "
                "Workspace → Scripts → Edit → Sposta Marcatori.")
        ttk.Label(outer, text=desc, style="Sub.TLabel",
                  font=self.f_body, justify="left").pack(
            anchor="w", pady=(0, self.s(18)))

        # Card percorso
        card = tk.Frame(outer, bg=COL_CARD, highlightbackground=COL_BORDER,
                        highlightthickness=1)
        card.pack(fill="x")
        cpad = self.s(16)
        ttk.Label(card, text="Cartella di installazione", style="Card.TLabel",
                  font=self.f_sub, foreground=COL_SUB).pack(
            anchor="w", padx=cpad, pady=(cpad, self.s(6)))

        row = tk.Frame(card, bg=COL_CARD)
        row.pack(fill="x", padx=cpad, pady=(0, cpad))
        self.path_entry = ttk.Entry(row, textvariable=self.target_dir,
                                    font=self.f_mono)
        self.path_entry.pack(side="left", fill="x", expand=True,
                             ipady=self.s(4))
        browse = self._make_button(row, "Sfoglia…", self._on_browse,
                                   primary=False)
        browse.pack(side="left", padx=(self.s(10), 0))

        # Stato
        self.status = tk.Label(outer, text=self._initial_status(), bg=COL_BG,
                               fg=COL_SUB, font=self.f_small, justify="left",
                               anchor="w", wraplength=self.s(560))
        self.status.pack(anchor="w", fill="x", pady=(self.s(18), self.s(6)))

        # Progressbar
        self.progress = ttk.Progressbar(
            outer, style="Acc.Horizontal.TProgressbar", mode="determinate",
            maximum=100)
        self.progress.pack(fill="x", pady=(0, self.s(18)))

        # Pulsanti
        btns = tk.Frame(outer, bg=COL_BG)
        btns.pack(fill="x", side="bottom")
        self.close_btn = self._make_button(btns, "Chiudi", self._on_close,
                                           primary=False)
        self.close_btn.pack(side="right")
        self.install_btn = self._make_button(btns, "Installa", self._on_install,
                                             primary=True)
        self.install_btn.pack(side="right", padx=(0, self.s(10)))
        self.open_btn = self._make_button(btns, "Apri cartella",
                                          self._on_open_folder, primary=False)
        # mostrato solo dopo l'installazione

        if not self.payload:
            self.install_btn.configure(state="disabled")

    def _make_button(self, parent, text, cmd, primary=True):
        bg = COL_ACCENT if primary else COL_CARD
        hov = COL_ACCENT_HOVER if primary else COL_BORDER
        fg = "#ffffff" if primary else COL_FG
        btn = tk.Button(parent, text=text, command=cmd, font=self.f_btn,
                        bg=bg, fg=fg, activebackground=hov,
                        activeforeground=fg, relief="flat", bd=0,
                        cursor="hand2", padx=self.s(20), pady=self.s(10),
                        highlightthickness=0)
        btn.bind("<Enter>", lambda e: btn.configure(bg=hov))
        btn.bind("<Leave>", lambda e: btn.configure(
            bg=(COL_ACCENT if primary else COL_CARD)))
        return btn

    def _initial_status(self):
        if not self.payload:
            return ("⚠ File del plugin non trovato accanto all'installer. "
                    "Reinstalla scaricando l'eseguibile completo.")
        return "Pronto per l'installazione."

    # --- azioni ---
    def _set_status(self, msg, color=COL_SUB):
        self.status.configure(text=msg, fg=color)
        self.root.update_idletasks()

    def _on_browse(self):
        chosen = filedialog.askdirectory(
            title="Scegli la cartella Scripts/Edit di DaVinci Resolve",
            initialdir=self.target_dir.get())
        if chosen:
            self.target_dir.set(chosen)

    def _on_install(self):
        if not self.payload:
            return
        try:
            self.install_btn.configure(state="disabled")
            self.close_btn.configure(state="disabled")
            self.progress["value"] = 10
            self._set_status("Preparazione…")

            target_dir = self.target_dir.get().strip()
            if not target_dir:
                raise ValueError("Specifica una cartella di installazione.")
            os.makedirs(target_dir, exist_ok=True)
            self.progress["value"] = 45

            dest = os.path.join(target_dir, PLUGIN_INSTALL_NAME)
            shutil.copyfile(self.payload, dest)
            self.progress["value"] = 100

            self._set_status(
                "✓ Installazione completata.\nApri DaVinci Resolve → Workspace "
                "→ Scripts → Edit → Sposta Marcatori.", color=COL_OK)
            self.install_btn.configure(text="Reinstalla", state="normal")
            self.close_btn.configure(state="normal")
            self.last_dest_dir = target_dir
            self.open_btn.pack(side="right", padx=(0, self.s(10)))
        except Exception as exc:
            self.progress["value"] = 0
            self._set_status("Errore: %s" % exc, color=COL_ERR)
            self.install_btn.configure(state="normal")
            self.close_btn.configure(state="normal")
            traceback.print_exc()

    def _on_open_folder(self):
        try:
            os.startfile(getattr(self, "last_dest_dir",
                                 self.target_dir.get()))
        except Exception:
            pass

    def _on_close(self):
        self.root.destroy()


def main():
    enable_dpi_awareness()
    root = tk.Tk()
    InstallerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
