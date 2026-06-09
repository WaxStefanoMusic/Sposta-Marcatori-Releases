#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Build dell'installer .exe (PyInstaller, onefile, GUI senza console).

Uso:
    python build.py

Produce:
    installer/dist/SpostaMarcatori-Installer.exe

Impacchetta dentro l'exe il plugin corrente ('../Sposta Marcatori.py' copiato
come plugin_payload.py) e il file VERSION, in modo che l'installer sia
completamente autonomo.
"""

import os
import sys
import shutil
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, ".."))

PLUGIN_SRC = os.path.join(REPO, "Sposta Marcatori.py")
VERSION_SRC = os.path.join(REPO, "VERSION")
PAYLOAD = os.path.join(HERE, "plugin_payload.py")
VERSION_LOCAL = os.path.join(HERE, "VERSION")
EXE_NAME = "SpostaMarcatori-Installer"


def ensure_pyinstaller():
    try:
        import PyInstaller  # noqa: F401
        return
    except ImportError:
        print("PyInstaller non presente: lo installo…")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "--quiet", "pyinstaller"])


def main():
    if not os.path.isfile(PLUGIN_SRC):
        raise SystemExit("Plugin non trovato: %s" % PLUGIN_SRC)

    ensure_pyinstaller()

    # Copia le risorse da impacchettare accanto allo script.
    shutil.copyfile(PLUGIN_SRC, PAYLOAD)
    if os.path.isfile(VERSION_SRC):
        shutil.copyfile(VERSION_SRC, VERSION_LOCAL)

    sep = ";" if os.name == "nt" else ":"
    add_data = ["--add-data", "plugin_payload.py%s." % sep]
    if os.path.isfile(VERSION_LOCAL):
        add_data += ["--add-data", "VERSION%s." % sep]

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile", "--noconsole", "--clean", "--noconfirm",
        "--name", EXE_NAME,
        "--distpath", os.path.join(HERE, "dist"),
        "--workpath", os.path.join(HERE, "build"),
        "--specpath", HERE,
    ] + add_data + [os.path.join(HERE, "installer.py")]

    print("Eseguo:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=HERE)

    out = os.path.join(HERE, "dist", EXE_NAME + ".exe")
    print("\nFatto:" if os.path.isfile(out) else "\nATTENZIONE, exe non trovato:",
          out)


if __name__ == "__main__":
    main()
