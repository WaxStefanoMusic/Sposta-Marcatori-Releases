# Sposta Marcatori — Plugin per DaVinci Resolve

Plugin che permette di **selezionare uno, più o tutti i marcatori** della
timeline corrente e **spostarli all'unisono** mantenendo invariata la
spaziatura tra loro — cosa che DaVinci Resolve non consente nativamente.

## Funzioni principali

- Selezione multipla in stile Esplora Risorse (click, Ctrl+click, Shift+click, Ctrl+A).
- Spostamento in blocco per offset in **Frame / Secondi / Timecode**, avanti o indietro.
- Calcolatore offset (A − B) per dedurre lo spostamento da due timecode noti.
- Annullamento (fino a 20 operazioni).
- **Aggiornamento automatico**: all'avvio il plugin controlla se esiste una
  versione più recente e, in caso, mostra il popup *"Aggiornamento Disponibile"*
  con i tasti **Aggiorna ora** / **Più tardi**.

## Installazione

### Con l'installer (consigliato)
Scarica l'ultimo `SpostaMarcatori-Installer.exe` dalla pagina delle release
pubbliche e segui la procedura guidata. L'installer copia il plugin nella
cartella corretta di DaVinci Resolve.

> Repository (codice + release): `WaxStefanoMusic/Plugin-Sposta-Marcatori-DaVinci`

### Manuale
Copia `Sposta Marcatori.py` in:

```
%APPDATA%\Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts\Edit\
```

Poi in DaVinci Resolve: **Workspace → Scripts → Edit → Sposta Marcatori**.

## Aggiornamenti

Il plugin confronta la propria versione (`__version__`) con l'ultima release
pubblicata su GitHub. Premendo **Aggiorna ora** scarica e si auto-sostituisce;
poi basta chiudere e riaprire il plugin.

## Build dell'installer

```
cd installer
python build.py
```

Genera `installer/dist/SpostaMarcatori-Installer.exe` (richiede PyInstaller,
installato automaticamente se assente).

## Struttura

| File | Descrizione |
|------|-------------|
| `Sposta Marcatori.py` | Il plugin (con auto-update). |
| `installer/installer.py` | GUI di installazione DPI-aware (adattabile al 4K). |
| `installer/build.py` | Build dell'eseguibile con PyInstaller. |
| `VERSION` | Versione corrente, allineata al tag dell'ultima release. |

## Procedura per pubblicare una nuova versione

### Automatica (consigliata)

```
python rilascia.py 1.0.1 "Cosa è cambiato in questa versione"
```

Lo script `rilascia.py` controlla che la versione sia più alta dell'attuale,
aggiorna `VERSION` e `__version__`, ricompila l'installer, fa commit+push del
codice e crea la release con gli asset corretti (codice e release stanno nella
stessa repository). Aggiungi `-y` per saltare la richiesta di conferma.

### Manuale

1. Aggiorna `VERSION` e `__version__` in `Sposta Marcatori.py` (stesso numero).
2. `cd installer && python build.py`.
3. Crea una release con tag `vX.Y.Z` nella repo pubblica, allegando:
   - `SpostaMarcatori-Installer.exe`
   - `Sposta_Marcatori.py` (copia del plugin, usata dall'auto-update).
