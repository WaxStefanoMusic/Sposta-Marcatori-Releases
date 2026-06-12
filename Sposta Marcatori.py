#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Sposta Marcatori - Plugin per DaVinci Resolve
=============================================

Permette di selezionare uno, piu' o tutti i marcatori della timeline corrente
e di spostarli all'unisono mantenendo invariata la spaziatura tra loro.

Selezione (modello multi-selezione nativo, come Esplora Risorse):
  - Click           : seleziona quel marcatore
  - Ctrl+click      : aggiunge/toglie dalla selezione
  - Shift+click     : seleziona un intervallo
  - Ctrl+A          : seleziona tutto
  - Pulsanti: "Seleziona tutti", "Deseleziona tutto", "Inverti selezione"

Spostamento:
  - Calcolatore offset: A - B = differenza, scritta automaticamente nel campo
    Offset (utile per dedurre lo spostamento esatto da due timecode noti).
  - Offset esplicito in Frame / Secondi / Timecode, avanti o indietro.
  - Pulsanti "-" / "+" per affinare il valore di offset di 1 unita' alla volta
    (1 frame, 0.1 secondi, oppure 1 frame in Timecode).
  - "↶ Torna indietro": annulla l'ultimo spostamento (stack fino a 20 operazioni).

Dopo ogni spostamento (sia "Avanti ->" / "<- Indietro" che "↶ Torna indietro")
la lista viene ricostruita dalla timeline (riordinata per frame crescente) e
la selezione viene AZZERATA. Per fare un altro spostamento, ri-seleziona i
marcatori. Questa scelta e' voluta: il SelectionModel del Tree di Fusion UI
in questa versione di Resolve si "rompe" silenziosamente quando si modifica
il testo di un item (resta evidenziatura visiva ma la selezione interna e'
persa), e mantenere uno stato coerente "quello che vedi = quello che il
plugin pensa" e' piu' importante della comodita' di non riselezionare.

Limite noto: l'API di scripting di DaVinci Resolve non permette di
agganciarsi al drag-and-drop dei marcatori sul righello della timeline.

Installazione (Windows):
    Copia questo file in:
        %APPDATA%\\Blackmagic Design\\DaVinci Resolve\\Support\\Fusion\\Scripts\\Edit\\

Poi in DaVinci Resolve:
    Workspace -> Scripts -> Edit -> Sposta Marcatori
"""

import sys
import os
import json
import ssl
import traceback
import urllib.request


# ---------------------------------------------------------------------------
# Collegamento all'ambiente DaVinci Resolve / Fusion
# ---------------------------------------------------------------------------
try:
    resolve_app = resolve              # noqa: F821
    fusion_app = fusion                # noqa: F821
    bmd_mod = bmd                      # noqa: F821
except NameError:
    try:
        import DaVinciResolveScript as dvr_script
        resolve_app = dvr_script.scriptapp("Resolve")
        fusion_app = resolve_app.Fusion()
        import BlackmagicFusion as bmd_mod
    except Exception as exc:
        print("Impossibile collegarsi a DaVinci Resolve:", exc)
        sys.exit(1)


ui = fusion_app.UIManager
disp = bmd_mod.UIDispatcher(ui)


UNDO_STACK_MAX = 20


# ---------------------------------------------------------------------------
# Versione e aggiornamenti automatici (via GitHub Releases)
# ---------------------------------------------------------------------------
# Questa costante DEVE coincidere con il tag dell'ultima release pubblicata.
# All'avvio il plugin interroga la repo pubblica delle release e, se ne trova
# una piu' recente, mostra il popup "Aggiornamento Disponibile".
__version__ = "1.0.0"

GITHUB_OWNER = "WaxStefanoMusic"
RELEASES_REPO = "Plugin-Sposta-Marcatori-DaVinci"
LATEST_API_URL = "https://api.github.com/repos/%s/%s/releases/latest" % (
    GITHUB_OWNER, RELEASES_REPO)
# Fallback per scaricare il file se la release non avesse un asset .py
# (punta al sorgente reale nella repo, con lo spazio codificato come %20).
RAW_FALLBACK_URL = "https://raw.githubusercontent.com/%s/%s/main/Sposta%%20Marcatori.py" % (
    GITHUB_OWNER, RELEASES_REPO)

# Percorso del file installato (quello da sovrascrivere in auto-update).
_APPDATA = os.environ.get("APPDATA", "")
INSTALL_PATH = os.path.join(
    _APPDATA, "Blackmagic Design", "DaVinci Resolve", "Support",
    "Fusion", "Scripts", "Edit", "Sposta Marcatori.py") if _APPDATA else ""


def _parse_ver(text):
    """Converte 'v1.2.3' o '1.2' in tupla di interi (1,2,3). Robusto a
    suffissi non numerici ('1.2.0-beta')."""
    text = (text or "").strip().lstrip("vV")
    parts = []
    for chunk in text.split("."):
        digits = ""
        for ch in chunk:
            if ch.isdigit():
                digits += ch
            else:
                break
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def _ver_gt(a, b):
    return _parse_ver(a) > _parse_ver(b)


def fetch_latest_release(timeout=2.5):
    """Interroga la release piu' recente della repo pubblica. Ritorna un dict
    {tag, py_url, html_url} oppure None se offline / errore (mai solleva)."""
    try:
        req = urllib.request.Request(
            LATEST_API_URL,
            headers={
                "User-Agent": "SpostaMarcatori/%s" % __version__,
                "Accept": "application/vnd.github+json",
            },
        )
        ctx = ssl.create_default_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        py_url = None
        for asset in data.get("assets", []) or []:
            if str(asset.get("name", "")).lower().endswith(".py"):
                py_url = asset.get("browser_download_url")
                break
        return {
            "tag": data.get("tag_name") or "",
            "py_url": py_url,
            "html_url": data.get("html_url") or "",
        }
    except Exception:
        return None


def perform_self_update(py_url, timeout=20):
    """Scarica il nuovo .py e sovrascrive il file installato. Ritorna il
    percorso aggiornato. Solleva in caso di errore (gestito dal chiamante)."""
    req = urllib.request.Request(
        py_url, headers={"User-Agent": "SpostaMarcatori/%s" % __version__})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        content = resp.read()
    if not content:
        raise IOError("Download vuoto.")

    target = INSTALL_PATH
    if not target:
        # Fallback: sovrascrivi il file in esecuzione, se noto.
        try:
            target = os.path.abspath(__file__)
        except Exception:
            raise IOError("Impossibile determinare il percorso del plugin.")

    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as fh:
        fh.write(content)
    return target


# ---------------------------------------------------------------------------
# Utility timeline / timecode
# ---------------------------------------------------------------------------
def get_timeline():
    pm = resolve_app.GetProjectManager()
    proj = pm.GetCurrentProject() if pm else None
    if not proj:
        return None
    return proj.GetCurrentTimeline()


def get_frame_rate(tl):
    if tl is None:
        return 24.0
    try:
        return float(tl.GetSetting("timelineFrameRate"))
    except Exception:
        return 24.0


def frames_to_tc(frames, fps):
    frames = int(round(frames))
    sign = "-" if frames < 0 else ""
    frames = abs(frames)
    fps_int = max(1, int(round(fps)))
    f = frames % fps_int
    total_sec = frames // fps_int
    s = total_sec % 60
    m = (total_sec // 60) % 60
    h = total_sec // 3600
    return "%s%02d:%02d:%02d:%02d" % (sign, h, m, s, f)


def parse_offset(text, fps, unit):
    text = (text or "").strip()
    if not text:
        return None

    if unit == "Frame":
        try:
            return int(float(text.replace(",", ".")))
        except ValueError:
            return None

    if unit == "Secondi":
        try:
            return int(round(float(text.replace(",", ".")) * fps))
        except ValueError:
            return None

    if unit == "Timecode":
        sign = 1
        if text.startswith("-"):
            sign = -1
            text = text[1:]
        elif text.startswith("+"):
            text = text[1:]
        parts = text.replace(";", ":").split(":")
        try:
            nums = [int(p) for p in parts]
        except ValueError:
            return None
        h = m = s = f = 0
        if len(nums) == 4:
            h, m, s, f = nums
        elif len(nums) == 3:
            m, s, f = nums
        elif len(nums) == 2:
            s, f = nums
        elif len(nums) == 1:
            f = nums[0]
        else:
            return None
        fps_int = max(1, int(round(fps)))
        return sign * (((h * 3600 + m * 60 + s) * fps_int) + f)

    return None


def format_offset(frames_value, fps, unit):
    """Inverso di parse_offset: dato un numero di frame, restituisce la
    stringa formattata nell'unita' richiesta."""
    frames_value = int(frames_value)
    if unit == "Frame":
        return str(frames_value)
    if unit == "Secondi":
        sec = frames_value / float(fps if fps > 0 else 24.0)
        s = ("%.3f" % sec).rstrip("0").rstrip(".")
        return s if s else "0"
    if unit == "Timecode":
        sign = "-" if frames_value < 0 else ""
        return sign + frames_to_tc(abs(frames_value), fps)
    return str(frames_value)


def read_markers(tl):
    if tl is None:
        return []
    raw = tl.GetMarkers() or {}
    items_list = []
    for frame_id, data in raw.items():
        items_list.append({
            "frame": int(frame_id),
            "color": data.get("color", "Blue") or "Blue",
            "name": data.get("name", "") or "",
            "note": data.get("note", "") or "",
            "duration": int(data.get("duration", 1) or 1),
            "customData": data.get("customData", "") or "",
        })
    items_list.sort(key=lambda mk: mk["frame"])
    return items_list


# ---------------------------------------------------------------------------
# Stato condiviso
# ---------------------------------------------------------------------------
state = {
    "markers": [],
    # Stack di annullamento. Ogni voce e' una lista di tuple
    # (old_frame, new_frame, marker_data_dict).
    "undo_stack": [],
    # Cache di selezione: set di frame attualmente "selezionati" secondo il
    # plugin. Manteniamo NOI questo stato perche' il SelectionModel di Qt in
    # questa versione di Fusion UI dimentica la selezione quando un item
    # cambia testo (anche se l'evidenziatura visiva resta).
    "selected_frames": set(),
    # Flag per ignorare gli eventi di selezione del tree mentre eseguiamo
    # operazioni programmate (move, undo, refresh): altrimenti l'evento
    # firerebbe DOPO che Qt ha resettato la selezione e ci cancellerebbe
    # il cache appena aggiornato.
    "_suppress_sel_event": False,
}


# ---------------------------------------------------------------------------
# Costruzione finestra
# ---------------------------------------------------------------------------
WIN_ID = "SpostaMarcatoriWin"

win = disp.AddWindow({
    "ID": WIN_ID,
    "WindowTitle": "Sposta Marcatori",
    "Geometry": [200, 150, 900, 660],
    "Spacing": 8,
},
    ui.VGroup([
        ui.HGroup({"Weight": 0}, [
            ui.Button({"ID": "Refresh", "Text": "Aggiorna lista"}),
            ui.Button({"ID": "SelectAll", "Text": "Seleziona tutti"}),
            ui.Button({"ID": "DeselectAll", "Text": "Deseleziona tutto"}),
            ui.Button({"ID": "InvertSel", "Text": "Inverti selezione"}),
            ui.HGap(0, 1.0),
            ui.Label({
                "ID": "Counter",
                "Text": "0 marcatori",
                "Alignment": {"AlignRight": True, "AlignVCenter": True},
                "Weight": 0,
            }),
        ]),
        ui.Tree({
            "ID": "MarkerTree",
            "SortingEnabled": False,
            "RootIsDecorated": False,
            "AlternatingRowColors": True,
            "SelectionMode": "ExtendedSelection",
            "Events": {
                "ItemSelectionChanged": True,
                "ItemClicked": True,
            },
        }),
        ui.HGroup({"Weight": 0}, [
            ui.Label({"Text": "Calcolatore offset:", "Weight": 0}),
            ui.LineEdit({
                "ID": "CalcA",
                "Text": "",
                "PlaceholderText": "valore piu' alto (es. 00:13:27:04)",
                "MinimumSize": [0, 28],
            }),
            ui.Label({"Text": "  -  ", "Weight": 0,
                      "Alignment": {"AlignHCenter": True, "AlignVCenter": True}}),
            ui.LineEdit({
                "ID": "CalcB",
                "Text": "",
                "PlaceholderText": "valore piu' basso (es. 00:08:26:21)",
                "MinimumSize": [0, 28],
            }),
            ui.Label({"Text": "  =  ", "Weight": 0,
                      "Alignment": {"AlignHCenter": True, "AlignVCenter": True}}),
            ui.Button({"ID": "CalcCompute", "Text": "Calcola → Offset",
                       "MinimumSize": [150, 28], "MaximumSize": [150, 28]}),
        ]),
        ui.HGroup({"Weight": 0}, [
            ui.Label({"Text": "Offset:", "Weight": 0}),
            ui.Button({"ID": "OffsetMinus", "Text": "-",
                       "MinimumSize": [28, 28], "MaximumSize": [28, 28]}),
            ui.LineEdit({
                "ID": "OffsetValue",
                "Text": "00:00:01:00",
                "PlaceholderText": "es. 00:00:05:00  |  24  |  1.5",
                "MinimumSize": [0, 28],
            }),
            ui.Button({"ID": "OffsetPlus", "Text": "+",
                       "MinimumSize": [28, 28], "MaximumSize": [28, 28]}),
            ui.ComboBox({"ID": "OffsetUnit", "Weight": 0,
                         "MinimumSize": [110, 28], "MaximumSize": [110, 28]}),
            ui.Button({"ID": "MoveBack", "Text": "<- Indietro",
                       "MinimumSize": [95, 28], "MaximumSize": [95, 28]}),
            ui.Button({"ID": "MoveFwd",  "Text": "Avanti ->",
                       "MinimumSize": [95, 28], "MaximumSize": [95, 28]}),
            ui.HGap(12, 0),
            ui.Button({"ID": "Undo", "Text": "↶",
                       "Font": ui.Font({"PixelSize": 20}),
                       "MinimumSize": [52, 28], "MaximumSize": [52, 28]}),
        ]),
        ui.Label({
            "ID": "Status",
            "Text": "Pronto. Click = singolo, Ctrl+click = aggiungi, Shift+click = intervallo, Ctrl+A = tutti.",
        }),
    ]),
)

items = win.GetItems()
tree = items["MarkerTree"]
unit_combo = items["OffsetUnit"]
for u in ("Frame", "Secondi", "Timecode"):
    unit_combo.AddItem(u)
unit_combo.CurrentIndex = 2  # Timecode come predefinito

for mode_value in ("ExtendedSelection", 3):
    try:
        tree.SelectionMode = mode_value
        break
    except Exception:
        continue


# ---------------------------------------------------------------------------
# Helper Tree
# ---------------------------------------------------------------------------
def setup_tree_headers():
    tree.ColumnCount = 4
    hdr = tree.NewItem()
    hdr.Text[0] = "Frame"
    hdr.Text[1] = "Timecode"
    hdr.Text[2] = "Colore"
    hdr.Text[3] = "Nome"
    tree.SetHeaderItem(hdr)
    tree.ColumnWidth[0] = 80
    tree.ColumnWidth[1] = 120
    tree.ColumnWidth[2] = 100
    tree.ColumnWidth[3] = 480


def make_item(m, fps):
    it = tree.NewItem()
    it.Text[0] = str(m["frame"])
    it.Text[1] = frames_to_tc(m["frame"], fps)
    it.Text[2] = m["color"]
    it.Text[3] = m["name"]
    return it


def _iter_top_items():
    n = 0
    for attr in ("TopLevelItemCount", "ItemCount"):
        try:
            n = int(getattr(tree, attr))
            if n > 0:
                break
        except Exception:
            continue
    for i in range(n):
        item = None
        for method in ("TopLevelItem", "ItemAt"):
            try:
                item = getattr(tree, method)(i)
                if item is not None:
                    break
            except Exception:
                continue
        if item is not None:
            yield i, item


def set_status(msg):
    items["Status"].Text = msg


def _set_item_selected(it, flag):
    """Imposta lo stato di selezione di un item provando TUTTE le strategie
    note (senza early-return). Diverse versioni di Fusion UI espongono
    metodi diversi, e alcune accettano l'assegnazione di property senza
    errore ma senza effetto visivo: provandole tutte massimizziamo le
    possibilita' che almeno una abbia effetto."""
    target = bool(flag)
    any_call_ok = False

    # Tentativo: property sull'item (potrebbe essere no-op)
    try:
        it.Selected = target
        any_call_ok = True
    except Exception:
        pass

    # Tentativo: metodo sull'item
    try:
        it.SetSelected(target)
        any_call_ok = True
    except Exception:
        pass

    # Tentativo: metodo sul tree (signature Qt classica)
    try:
        tree.SetItemSelected(it, target)
        any_call_ok = True
    except Exception:
        pass

    # Tentativo: API di tree con metodi distinti per select/deselect
    method_name = "SelectItem" if target else "DeselectItem"
    try:
        getattr(tree, method_name)(it)
        any_call_ok = True
    except Exception:
        pass

    return any_call_ok


def select_all_items():
    for method in ("SelectAll", "SelectAllItems"):
        try:
            getattr(tree, method)()
            return True
        except Exception:
            continue
    any_ok = False
    for _, it in _iter_top_items():
        if _set_item_selected(it, True):
            any_ok = True
    return any_ok


def clear_all_selection():
    for method in ("ClearSelection", "SelectionClear", "DeselectAll"):
        try:
            getattr(tree, method)()
            return True
        except Exception:
            continue
    for _, it in _iter_top_items():
        _set_item_selected(it, False)
    return True


def invert_selection():
    for _, it in _iter_top_items():
        try:
            cur = bool(it.Selected)
        except Exception:
            cur = False
        _set_item_selected(it, not cur)


def _read_tree_selection_frames():
    """Legge l'insieme dei frame attualmente selezionati nel widget Tree.
    Puo' restituire empty anche se l'utente vede righe evidenziate, per via
    del bug del SelectionModel di Qt che si resetta dopo update di Text."""
    frames = set()
    sel_items = None
    try:
        sel_items = tree.SelectedItems()
    except Exception:
        sel_items = None

    if sel_items:
        iter_sel = sel_items.values() if hasattr(sel_items, "values") else sel_items
        for it in iter_sel:
            try:
                f = int(str(it.Text[0]).strip())
                frames.add(f)
            except Exception:
                continue

    # Fallback: itera e legge it.Selected (anche questo puo' essere stale).
    if not frames:
        for _, it in _iter_top_items():
            try:
                if bool(it.Selected):
                    f = int(str(it.Text[0]).strip())
                    frames.add(f)
            except Exception:
                continue

    return frames


def collect_selected_indices():
    """Restituisce gli indici (relativi a state['markers']) dei marcatori
    selezionati. Strategia:
      1) Legge la selezione dal Tree (tree.SelectedItems()).
      2) Se non e' vuota -> aggiorna il cache state['selected_frames'].
      3) Se e' vuota -> usa il cache (la selezione visibile potrebbe essere
         "fantasma" perche' Qt ha perso lo stato).
    Questo permette di concatenare operazioni sugli stessi marcatori anche
    dopo che il SelectionModel di Qt e' stato resettato dall'update di Text.
    """
    fresh = _read_tree_selection_frames()
    if fresh:
        state["selected_frames"] = fresh
        sel_frames = fresh
    else:
        sel_frames = state["selected_frames"]

    frame_to_idx = {m["frame"]: i for i, m in enumerate(state["markers"])}
    return sorted({frame_to_idx[f] for f in sel_frames if f in frame_to_idx})


def update_counter():
    n_tot = len(state["markers"])
    n_sel = len(collect_selected_indices())
    if n_sel == 0:
        items["Counter"].Text = ("%d marcatore" % n_tot) if n_tot == 1 else ("%d marcatori" % n_tot)
    else:
        items["Counter"].Text = "%d / %d selezionati" % (n_sel, n_tot)


def _reselect_frames(frames_set):
    """Riseleziona gli item i cui marcatori si trovano ai frame indicati."""
    if not frames_set:
        return
    clear_all_selection()
    for i, it in _iter_top_items():
        if i < len(state["markers"]) and state["markers"][i]["frame"] in frames_set:
            _set_item_selected(it, True)


def _update_tree_in_place(frame_changes, fps):
    """Aggiorna SOLO i testi delle righe degli item, senza distruggere/
    ricreare nulla. Cosi' la selezione visiva (che vive sugli oggetti item)
    sopravvive nativamente.

    Niente sorting: con SortingEnabled=True, Qt internamente fa take+insert
    di ogni item che cambia testo, e la sua selezione viene persa. Per il
    riordinamento serve premere "Aggiorna lista".

    frame_changes: dict {old_frame: new_frame}
    """
    # Aggiorna i tree items identificandoli dal frame attuale in Text[0].
    for _, it in _iter_top_items():
        try:
            current_frame = int(str(it.Text[0]).strip())
        except Exception:
            continue
        if current_frame in frame_changes:
            new_frame = frame_changes[current_frame]
            try:
                it.Text[0] = str(new_frame)
                it.Text[1] = frames_to_tc(new_frame, fps)
            except Exception:
                pass

    # Aggiorna state["markers"] coerentemente. Mantengo l'ordine corrente
    # (NON ri-ordino per frame) perche' l'ordine di state["markers"] deve
    # rispecchiare l'ordine attuale delle righe nel tree, per il prossimo
    # ciclo di operazioni.
    for m in state["markers"]:
        if m["frame"] in frame_changes:
            m["frame"] = frame_changes[m["frame"]]


# ---------------------------------------------------------------------------
# Refresh
# ---------------------------------------------------------------------------
def refresh(preserve_selected_frames=None):
    state["_suppress_sel_event"] = True
    try:
        tree.Clear()
        tl = get_timeline()
        if tl is None:
            state["markers"] = []
            state["selected_frames"] = set()
            items["Counter"].Text = "0 marcatori"
            set_status("Nessuna timeline attiva: aprine una in Resolve e premi 'Aggiorna lista'.")
            return
        state["markers"] = read_markers(tl)
        fps = get_frame_rate(tl)
        pre_select = set(preserve_selected_frames) if preserve_selected_frames else None

        # Reset del cache di selezione: la lista e' stata ricostruita da zero.
        state["selected_frames"] = set(pre_select) if pre_select else set()

        for m in state["markers"]:
            it = make_item(m, fps)
            if pre_select is not None and m["frame"] in pre_select:
                try:
                    it.Selected = True
                except Exception:
                    pass
            tree.AddTopLevelItem(it)

        if pre_select:
            _reselect_frames(pre_select)

        update_counter()
        n = len(state["markers"])
        set_status(
            "%d marcatori. Click = singolo, Ctrl+click = aggiungi, Shift+click = intervallo." % n
        )
    finally:
        state["_suppress_sel_event"] = False


# ---------------------------------------------------------------------------
# Offset: incremento/decremento del valore nel LineEdit
# ---------------------------------------------------------------------------
def adjust_offset_value(direction):
    """direction = +1 oppure -1. Aggiorna il testo dell'offset di un'unita'
    nel modo opportuno al tipo selezionato (frame, secondi, timecode)."""
    tl = get_timeline()
    fps = get_frame_rate(tl) if tl else 24.0
    unit = unit_combo.CurrentText
    text = (items["OffsetValue"].Text or "").strip()

    if unit == "Frame":
        try:
            v = int(float(text.replace(",", "."))) if text else 0
        except ValueError:
            v = 0
        items["OffsetValue"].Text = str(v + direction)

    elif unit == "Secondi":
        try:
            v = float(text.replace(",", ".")) if text else 0.0
        except ValueError:
            v = 0.0
        new_v = v + (0.1 * direction)
        # Mantieni 2 decimali ma rimuovi zeri inutili.
        formatted = ("%.2f" % new_v).rstrip("0").rstrip(".")
        items["OffsetValue"].Text = formatted if formatted else "0"

    elif unit == "Timecode":
        raw = parse_offset(text, fps, "Timecode") if text else 0
        if raw is None:
            raw = 0
        new_raw = raw + direction
        sign = "-" if new_raw < 0 else ""
        items["OffsetValue"].Text = sign + frames_to_tc(abs(new_raw), fps)


# ---------------------------------------------------------------------------
# Operazione di spostamento
# ---------------------------------------------------------------------------
def _do_move(offset_frames):
    if offset_frames == 0:
        set_status("Offset uguale a zero: nessuna operazione.")
        return

    tl = get_timeline()
    if tl is None:
        set_status("Nessuna timeline attiva.")
        return

    sel_idx = collect_selected_indices()
    if not sel_idx:
        set_status("Nessun marcatore selezionato. Usa Click / Ctrl+Click / Shift+Click o 'Seleziona tutti'.")
        return

    current_markers = read_markers(tl)
    if (len(current_markers) != len(state["markers"]) or
            any(a["frame"] != b["frame"]
                for a, b in zip(current_markers, state["markers"]))):
        set_status("La timeline e' cambiata fuori dal plugin: premi 'Aggiorna lista' e riprova.")
        return

    selected_markers = [state["markers"][i] for i in sel_idx]
    selected_frames = {m["frame"] for m in selected_markers}
    all_frames = {m["frame"] for m in state["markers"]}
    non_selected_frames = all_frames - selected_frames

    new_positions = []
    for m in selected_markers:
        nf = m["frame"] + offset_frames
        if nf < 0:
            set_status(
                "Annullato: il marcatore al frame %d andrebbe a %d (posizione negativa)."
                % (m["frame"], nf)
            )
            return
        new_positions.append((m, nf))

    new_frames_set = {nf for _, nf in new_positions}
    if len(new_frames_set) != len(new_positions):
        set_status("Errore: due marcatori selezionati finirebbero sullo stesso frame.")
        return

    collisions = new_frames_set & non_selected_frames
    if collisions:
        set_status(
            "Collisione con marcatori NON selezionati ai frame %s. Operazione annullata."
            % sorted(collisions)
        )
        return

    # Snapshot dei dati pre-spostamento, per l'undo.
    undo_entry = [(m["frame"], nf, dict(m)) for m, nf in new_positions]

    # Step 1: rimuovi dalle posizioni originali.
    for m in selected_markers:
        tl.DeleteMarkerAtFrame(m["frame"])

    # Step 2: ri-crea nelle nuove posizioni.
    errors = []
    for m, nf in new_positions:
        ok = tl.AddMarker(nf, m["color"], m["name"], m["note"],
                          m["duration"], m["customData"])
        if not ok:
            errors.append(nf)

    fps = get_frame_rate(tl)
    sign = "+" if offset_frames > 0 else ""

    # Push sullo stack di annullamento (solo se non ci sono errori).
    if not errors:
        state["undo_stack"].append(undo_entry)
        while len(state["undo_stack"]) > UNDO_STACK_MAX:
            state["undo_stack"].pop(0)

    # Refresh completo: ricostruisce la lista dalla timeline (riordinata) e
    # AZZERA la selezione. L'utente dovra' riselezionare i marcatori per
    # un'eventuale operazione successiva. Scelta voluta per garantire che
    # quello che vedi sia esattamente quello che il plugin sa.
    refresh()

    if errors:
        set_status("Spostati %d/%d. Falliti ai frame: %s"
                   % (len(new_positions) - len(errors), len(new_positions), errors))
    else:
        set_status("OK: spostati %d marcatori di %s%d frame (%s). "
                   "Annullabili: %d. Lista aggiornata, selezione azzerata."
                   % (len(new_positions), sign, offset_frames,
                      frames_to_tc(offset_frames, fps), len(state["undo_stack"])))


def compute_offset_from_calculator():
    """Legge i due campi del calcolatore (A e B) nell'unita' selezionata,
    calcola A - B in frame e scrive il risultato nel campo Offset."""
    tl = get_timeline()
    fps = get_frame_rate(tl) if tl else 24.0
    unit = unit_combo.CurrentText

    a_text = (items["CalcA"].Text or "").strip()
    b_text = (items["CalcB"].Text or "").strip()
    if not a_text or not b_text:
        set_status("Calcolatore: inserisci entrambi i valori (A e B).")
        return

    a = parse_offset(a_text, fps, unit)
    b = parse_offset(b_text, fps, unit)
    if a is None or b is None:
        set_status("Calcolatore: uno dei due valori non e' valido per l'unita' '%s'." % unit)
        return

    diff = a - b
    items["OffsetValue"].Text = format_offset(abs(diff), fps, unit)

    sign_text = "negativa" if diff < 0 else ("nulla" if diff == 0 else "positiva")
    set_status("Calcolato: %s - %s = %s frame (%s). Offset aggiornato. "
               "Usa 'Avanti ->' o '<- Indietro' a seconda della direzione."
               % (a_text, b_text, diff, sign_text))


def apply_offset_from_input(direction):
    tl = get_timeline()
    if tl is None:
        set_status("Nessuna timeline attiva.")
        return
    fps = get_frame_rate(tl)
    raw = parse_offset(items["OffsetValue"].Text, fps, unit_combo.CurrentText)
    if raw is None:
        set_status("Offset non valido. Usa un numero (Frame/Secondi) o HH:MM:SS:FF (Timecode).")
        return
    _do_move(abs(raw) * (1 if direction >= 0 else -1))


# ---------------------------------------------------------------------------
# Undo
# ---------------------------------------------------------------------------
def undo_last_move():
    if not state["undo_stack"]:
        set_status("Niente da annullare.")
        return

    tl = get_timeline()
    if tl is None:
        set_status("Nessuna timeline attiva.")
        return

    entry = state["undo_stack"][-1]  # picco senza pop, popperemo a operazione riuscita

    current_markers = read_markers(tl)
    current_frames = {m["frame"] for m in current_markers}

    # Verifica che i marcatori siano ancora alle loro 'new_frame' attuali.
    moved_new_frames = {new_f for _, new_f, _ in entry}
    missing = moved_new_frames - current_frames
    if missing:
        set_status("Non posso annullare: i marcatori ai frame %s non esistono piu' "
                   "(la timeline e' stata modificata fuori dal plugin)." % sorted(missing))
        return

    # Verifica che le posizioni di destinazione (le 'old_frame') siano libere
    # da marcatori NON appartenenti a questo movimento.
    target_old_frames = {old_f for old_f, _, _ in entry}
    obstacles = (current_frames - moved_new_frames) & target_old_frames
    if obstacles:
        set_status("Non posso annullare: ai frame %s ci sono nuovi marcatori non "
                   "previsti dall'annullamento." % sorted(obstacles))
        return

    # Step 1: rimuovi i marcatori dalle posizioni 'new'.
    for _, new_f, _ in entry:
        tl.DeleteMarkerAtFrame(new_f)

    # Step 2: ri-crea i marcatori alle posizioni 'old' con i dati originali.
    errors = []
    for old_f, _, m_data in entry:
        ok = tl.AddMarker(old_f, m_data["color"], m_data["name"], m_data["note"],
                          m_data["duration"], m_data["customData"])
        if not ok:
            errors.append(old_f)

    # Successo: pop dallo stack.
    state["undo_stack"].pop()

    # Refresh completo: lista aggiornata e selezione azzerata.
    refresh()

    if errors:
        set_status("Annullamento parziale. Falliti ai frame: %s" % errors)
    else:
        set_status("Annullato l'ultimo spostamento: %d marcatori riportati alle "
                   "posizioni originali. Stack: %d rimaste. Selezione azzerata."
                   % (len(entry), len(state["undo_stack"])))


# ---------------------------------------------------------------------------
# Event handlers
# ---------------------------------------------------------------------------
def _safe(fn):
    try:
        fn()
    except Exception:
        set_status("Errore (vedi console di Resolve).")
        traceback.print_exc()


def on_close(ev):
    disp.ExitLoop()


def on_refresh(ev):
    _safe(lambda: refresh())


def on_select_all(ev):
    select_all_items()
    # Aggiorna il cache: tutti i marcatori sono ora "selezionati".
    state["selected_frames"] = {m["frame"] for m in state["markers"]}
    update_counter()
    set_status("Selezionati %d marcatori." % len(state["selected_frames"]))


def on_deselect_all(ev):
    clear_all_selection()
    state["selected_frames"] = set()
    update_counter()
    set_status("Selezione azzerata.")


def on_invert_sel(ev):
    invert_selection()
    # Inverti il cache: tutti i frame che NON erano selezionati lo diventano.
    all_frames = {m["frame"] for m in state["markers"]}
    state["selected_frames"] = all_frames - state["selected_frames"]
    update_counter()
    set_status("Selezione invertita: %d marcatori selezionati."
               % len(state["selected_frames"]))


def on_calc_compute(ev):
    _safe(compute_offset_from_calculator)


def on_offset_minus(ev):
    adjust_offset_value(-1)


def on_offset_plus(ev):
    adjust_offset_value(+1)


def on_move_back(ev):
    _safe(lambda: apply_offset_from_input(-1))


def on_move_fwd(ev):
    _safe(lambda: apply_offset_from_input(+1))


def on_undo(ev):
    _safe(undo_last_move)


def on_tree_sel_changed(ev):
    """Fired quando l'utente cambia la selezione cliccando nel tree.
    Aggiorniamo il cache state['selected_frames'] dal modello visivo.
    Ignoriamo se siamo nel mezzo di un'operazione programmata."""
    if state.get("_suppress_sel_event"):
        return
    fresh = _read_tree_selection_frames()
    state["selected_frames"] = fresh
    update_counter()


win.On[WIN_ID].Close = on_close
win.On.Refresh.Clicked = on_refresh
win.On.SelectAll.Clicked = on_select_all
win.On.DeselectAll.Clicked = on_deselect_all
win.On.InvertSel.Clicked = on_invert_sel
win.On.CalcCompute.Clicked = on_calc_compute
win.On.OffsetMinus.Clicked = on_offset_minus
win.On.OffsetPlus.Clicked = on_offset_plus
win.On.MoveBack.Clicked = on_move_back
win.On.MoveFwd.Clicked = on_move_fwd
win.On.Undo.Clicked = on_undo
# Eventi tree: ne wirao piu' di uno per massimizzare le chance che almeno
# uno fire in questa versione di Fusion UI.
try:
    win.On.MarkerTree.ItemSelectionChanged = on_tree_sel_changed
except Exception:
    pass
try:
    win.On.MarkerTree.ItemClicked = on_tree_sel_changed
except Exception:
    pass


# ---------------------------------------------------------------------------
# Popup "Aggiornamento Disponibile"
# ---------------------------------------------------------------------------
UPD_WIN_ID = "SpostaMarcatoriUpdateWin"
_update_win = {"ref": None}


def show_update_window(info):
    """Mostra il popup di aggiornamento con i tasti 'Aggiorna ora' / 'Piu'
    tardi'. Non blocca l'event loop principale: coesiste con la finestra
    del plugin gia' aperta."""
    new_tag = info.get("tag", "")
    new_ver = new_tag.lstrip("vV") or "?"
    py_url = info.get("py_url") or RAW_FALLBACK_URL

    upd = disp.AddWindow({
        "ID": UPD_WIN_ID,
        "WindowTitle": "Aggiornamento Disponibile",
        "Geometry": [320, 260, 460, 220],
        "Spacing": 10,
    },
        ui.VGroup({"Spacing": 12}, [
            ui.Label({
                "ID": "UpdTitle",
                "Text": "Aggiornamento Disponibile",
                "Font": ui.Font({"PixelSize": 20, "Bold": True}),
                "Alignment": {"AlignHCenter": True},
            }),
            ui.Label({
                "ID": "UpdBody",
                "Text": ("È disponibile una nuova versione del plugin.\n\n"
                         "Installata:  v%s\nDisponibile:  v%s" % (__version__, new_ver)),
                "Alignment": {"AlignHCenter": True, "AlignVCenter": True},
                "WordWrap": True,
            }),
            ui.HGroup({"Weight": 0, "Spacing": 10}, [
                ui.HGap(0, 1.0),
                ui.Button({"ID": "UpdLater", "Text": "Più tardi",
                           "MinimumSize": [120, 34]}),
                ui.Button({"ID": "UpdNow", "Text": "Aggiorna ora",
                           "MinimumSize": [140, 34], "Default": True}),
                ui.HGap(0, 1.0),
            ]),
        ]),
    )
    _update_win["ref"] = upd
    upd_items = upd.GetItems()

    def close_update():
        try:
            upd.Hide()
        except Exception:
            pass

    def on_update_now(ev):
        try:
            upd_items["UpdBody"].Text = "Download in corso…"
            upd_items["UpdNow"].Enabled = False
            upd_items["UpdLater"].Enabled = False
            target = perform_self_update(py_url)
            upd_items["UpdBody"].Text = (
                "✓ Aggiornato alla v%s.\n\nChiudi e riapri 'Sposta Marcatori'\n"
                "dal menu Workspace → Scripts per usare la nuova versione." % new_ver)
            upd_items["UpdNow"].Text = "Fatto"
            upd_items["UpdNow"].Enabled = False
            upd_items["UpdLater"].Text = "Chiudi"
            upd_items["UpdLater"].Enabled = True
            try:
                set_status("Plugin aggiornato alla v%s in: %s" % (new_ver, target))
            except Exception:
                pass
        except Exception:
            upd_items["UpdBody"].Text = (
                "Aggiornamento non riuscito.\nScarica manualmente da:\n%s"
                % info.get("html_url", ""))
            upd_items["UpdNow"].Enabled = True
            upd_items["UpdLater"].Enabled = True
            traceback.print_exc()

    def on_update_later(ev):
        close_update()

    upd.On[UPD_WIN_ID].Close = lambda ev: close_update()
    upd.On.UpdNow.Clicked = on_update_now
    upd.On.UpdLater.Clicked = on_update_later
    upd.Show()


def maybe_check_for_update():
    """Controllo non bloccante all'avvio: se c'è una release piu' recente,
    mostra il popup. Qualsiasi errore (offline, ecc.) viene ignorato."""
    info = fetch_latest_release()
    if not info:
        return
    if info.get("tag") and _ver_gt(info["tag"], __version__):
        show_update_window(info)


# ---------------------------------------------------------------------------
# Avvio
# ---------------------------------------------------------------------------
setup_tree_headers()
refresh()
win.Show()
try:
    maybe_check_for_update()
except Exception:
    traceback.print_exc()
disp.RunLoop()
win.Hide()
