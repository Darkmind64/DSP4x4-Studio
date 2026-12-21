# DSP4x4 Studio

Logiciel Windows moderne de pilotage du **the t.racks DSP 4x4 Mini** (USB), qui remplace l'éditeur d'origine.

![Console](docs/console.png)

**Téléchargement :** installeur Windows dans les [Releases](../../releases).

## Fonctions
- **Console** : 8 tranches (fader, vumètre, mute, phase, solo logiciel) et égaliseur graphique interactif de la sortie choisie
  (points déplaçables, molette = Q, double-clic = 0 dB, clic droit = bypass), vue phase, superposition et somme des sorties.
- **Sorties** : crossover HPF/LPF (Butterworth, Bessel, Linkwitz-Riley 6 à 24 dB/oct), compresseur/limiteur avec courbe de
  transfert, délai en ms ou en mètres (jusqu'à 680 ms), sources (matrice), gain, phase, nom.
- **Entrées** : noise gate (seuil, attaque, maintien, relâchement), gain, mute, phase, vumètres.
- **Routage** : matrice 4×4, paires stéréo liées (un réglage est reproduit sur le canal voisin), copie de canal.
- **Presets** : 30 emplacements du DSP (rappel / enregistrement), bibliothèque sur le PC, import/export `.prs` de
  l'éditeur d'origine, sauvegarde/restauration complète du DSP.
- **Assistants** : crossover en un clic (2.1, stéréo 2 voies, stéréo + 2 caissons, 3 voies + caisson) avec aperçu,
  alignement temporel par distance, calcul du limiteur de protection des haut-parleurs.
- **Mesure** : générateur du DSP (bruit rose/blanc, sinus), analyseur temps réel 1/3 d'octave avec micro (ex. Steinberg UR22),
  calibration micro, **égalisation automatique** vers une courbe cible.
- Annuler / rétablir (Ctrl+Z / Ctrl+Y), comparaison A/B, 5 thèmes (Nocturne, Braise, Aurore, Forêt, Studio clair).
- **Volume général** (décale les 4 sorties ensemble) pilotable au **bouton USB** (encodeur + clic = mute).
- **Home Assistant** via MQTT (découverte automatique) : Volume, Mute, Preset.

## Lancer depuis les sources
```
python -m venv .venv
.venv\Scripts\pip install PySide6 numpy hidapi sounddevice paho-mqtt
.venv\Scripts\python main.py
```
Fermer l'éditeur d'origine avant (un seul logiciel à la fois sur l'USB).

## Construire l'exécutable et l'installeur
```
.venv\Scripts\pip install pyinstaller
.venv\Scripts\python -m PyInstaller --noconfirm --windowed --name "DSP4x4 Studio" --icon icon.ico main.py
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer.iss
```

## Protocole
Le protocole USB (HID, VID 0x0168 / PID 0x0821) a été décodé : voir `PROTOCOL.md` et le paquet `dsp4x4/`
(utilisable seul en Python pour scripter le DSP).

```python
from dsp4x4 import DSP4x4, protocol as P
d = DSP4x4(); d.open()
d.set_gain(4, P.db_to_gain(-6))      # Out1 à -6 dB
d.set_mute(7, True)                  # mute Out4
```

## Avertissement
Projet indépendant, sans lien avec Thomann ni the t.racks. Protocole obtenu par observation des échanges USB de l'éditeur d'origine. Utilisation à vos risques : baissez le volume de l'ampli avant d'expérimenter.

