#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
rilascia.py — Pubblica una nuova versione del plugin Sposta Marcatori.

Fa tutto in automatico:
  1. controlla che la versione sia valida e PIU' ALTA di quella attuale;
  2. aggiorna VERSION e __version__ nel plugin (stesso numero);
  3. ricompila l'installer .exe (installer/build.py);
  4. commit + push della repo privata;
  5. crea la release pubblica con gli asset (exe + Sposta_Marcatori.py).

Uso:
    python rilascia.py 1.0.1 "Cosa è cambiato in questa versione"
    python rilascia.py 1.0.1 "..." -y        # senza chiedere conferma

Note:
  - La nota di rilascio è opzionale (default generico).
  - Richiede git e gh (GitHub CLI) già autenticati.
"""

import os
import re
import sys
import shutil
import subprocess

# Console Windows: evita crash su accenti/simboli (cp1252 -> utf-8).
for _stream in ("stdout", "stderr"):
    try:
        getattr(sys, _stream).reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION_FILE = os.path.join(HERE, "VERSION")
PLUGIN_FILE = os.path.join(HERE, "Sposta Marcatori.py")
BUILD_SCRIPT = os.path.join(HERE, "installer", "build.py")
DIST_DIR = os.path.join(HERE, "installer", "dist")
EXE_PATH = os.path.join(DIST_DIR, "SpostaMarcatori-Installer.exe")
ASSET_PY = os.path.join(DIST_DIR, "Sposta_Marcatori.py")

RELEASES_REPO = "WaxStefanoMusic/Plugin-Sposta-Marcatori-DaVinci-Releases"


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------
def die(msg):
    print("\n[X] " + msg)
    sys.exit(1)


def step(msg):
    print("\n>> " + msg)


def parse_ver(text):
    text = (text or "").strip().lstrip("vV")
    parts = []
    for chunk in text.split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def run(cmd, **kw):
    print("  $ " + " ".join(cmd))
    subprocess.check_call(cmd, **kw)


def read_current_version():
    try:
        with open(VERSION_FILE, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except Exception:
        return "0.0.0"


# ---------------------------------------------------------------------------
# Passi
# ---------------------------------------------------------------------------
def update_version_files(new_ver):
    # VERSION
    with open(VERSION_FILE, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new_ver + "\n")

    # __version__ nel plugin
    with open(PLUGIN_FILE, "r", encoding="utf-8") as fh:
        src = fh.read()
    new_src, n = re.subn(
        r'(?m)^__version__\s*=\s*["\'].*["\']',
        '__version__ = "%s"' % new_ver, src)
    if n == 0:
        die("Non ho trovato la riga __version__ in 'Sposta Marcatori.py'.")
    with open(PLUGIN_FILE, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(new_src)
    print("  VERSION e __version__ impostati a %s" % new_ver)


def build_exe():
    run([sys.executable, BUILD_SCRIPT])
    if not os.path.isfile(EXE_PATH):
        die("Build fallita: %s non trovato." % EXE_PATH)


def prepare_py_asset():
    shutil.copyfile(PLUGIN_FILE, ASSET_PY)
    print("  Asset plugin: %s" % ASSET_PY)


def git_commit_push(new_ver, notes):
    run(["git", "add", "-A"], cwd=HERE)
    msg = "v%s: %s" % (new_ver, notes)
    # commit può fallire se non ci sono modifiche: lo gestiamo come avviso.
    try:
        run(["git", "commit", "-m", msg], cwd=HERE)
    except subprocess.CalledProcessError:
        print("  (nessuna modifica da committare, proseguo)")
    run(["git", "push"], cwd=HERE)


def create_release(new_ver, notes):
    tag = "v" + new_ver
    run([
        "gh", "release", "create", tag,
        "--repo", RELEASES_REPO,
        "--title", tag,
        "--notes", notes,
        EXE_PATH, ASSET_PY,
    ], cwd=HERE)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    args = [a for a in sys.argv[1:]]
    skip_confirm = False
    for flag in ("-y", "--si", "--yes"):
        if flag in args:
            skip_confirm = True
            args.remove(flag)

    if not args:
        die("Uso: python rilascia.py <versione> [\"nota\"] [-y]\n"
            "   es: python rilascia.py 1.0.1 \"Sistemato il calcolatore\"")

    new_ver = args[0].lstrip("vV").strip()
    notes = args[1].strip() if len(args) > 1 and args[1].strip() else \
        "Aggiornamento alla versione %s." % new_ver

    if not re.match(r'^\d+(\.\d+){0,2}$', new_ver):
        die("Versione non valida: '%s'. Usa il formato X.Y.Z (es. 1.0.1)." % new_ver)

    current = read_current_version()
    if parse_ver(new_ver) <= parse_ver(current):
        die("La nuova versione (%s) deve essere PIU' ALTA di quella attuale (%s)."
            % (new_ver, current))

    # Riepilogo
    print("=" * 60)
    print("  Rilascio Sposta Marcatori")
    print("=" * 60)
    print("  Versione attuale : %s" % current)
    print("  Nuova versione   : %s" % new_ver)
    print("  Nota             : %s" % notes)
    print("  Repo release     : %s" % RELEASES_REPO)
    print("=" * 60)

    if not skip_confirm:
        try:
            ans = input("Procedere con build + push + release? [s/N] ").strip().lower()
        except EOFError:
            ans = ""
        if ans not in ("s", "si", "sì", "y", "yes"):
            die("Annullato.")

    step("1/5  Aggiorno i file di versione")
    update_version_files(new_ver)

    step("2/5  Compilo l'installer .exe")
    build_exe()

    step("3/5  Preparo l'asset del plugin")
    prepare_py_asset()

    step("4/5  Commit + push repo privata")
    git_commit_push(new_ver, notes)

    step("5/5  Creo la release pubblica")
    create_release(new_ver, notes)

    print("\n[OK] Fatto! Release v%s pubblicata." % new_ver)
    print("  Gli utenti con una versione precedente vedranno il popup")
    print("  'Aggiornamento Disponibile' alla riapertura del plugin.")
    print("  https://github.com/%s/releases/tag/v%s" % (RELEASES_REPO, new_ver))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        die("Comando fallito (codice %s). Controlla l'output qui sopra."
            % exc.returncode)
