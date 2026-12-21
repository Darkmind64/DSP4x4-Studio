# DSP4x4 Studio

![Tests](https://github.com/Darkmind64/DSP4x4-Studio/actions/workflows/ci.yml/badge.svg)

Logiciel moderne de pilotage du **the t.racks DSP 4x4 Mini** (USB), qui remplace l'éditeur d'origine.

## Fonctions
- **Console** : 8 tranches (fader, vumètre, mute, phase, solo logiciel) et égaliseur graphique interactif de la sortie choisie
  (points déplaçables, molette = Q, double-clic = 0 dB, clic droit = bypass), vue phase, superposition et somme des sorties,
  **écoute d'une bande** (accentuation +10 dB pour trouver une résonance, puis « Couper ici »).
- **Sorties** : crossover HPF/LPF (Butterworth, Bessel, Linkwitz-Riley 6 à 24 dB/oct), compresseur/limiteur avec courbe de
  transfert, délai en ms ou en mètres (jusqu'à 680 ms), sources (matrice), gain, phase, nom,
  **import des filtres REW / Equalizer APO**.
- **Entrées** : noise gate (seuil, attaque, maintien, relâchement), gain, mute, phase, vumètres.
- **Routage** : matrice 4×4, paires stéréo liées (un réglage est reproduit sur le canal voisin), copie de canal.
- **Presets** : 30 emplacements du DSP (rappel / enregistrement), bibliothèque sur le PC, import/export `.prs` de
  l'éditeur d'origine, sauvegarde/restauration complète du DSP, **comparaison de deux réglages** (actuel, DSP, PC,
  fichier) et **fiche d'installation PDF** (Davy Eprinchard A.A.M.I).
- **Assistants** : crossover en un clic (2.1, stéréo 2 voies, stéréo + 2 caissons, 3 voies + caisson) avec aperçu,
  alignement temporel par distance, calcul du limiteur de protection des haut-parleurs.
- **Mesure** : générateur du DSP (bruit rose/blanc, sinus), analyseur temps réel 1/3 d'octave avec micro (ex. Steinberg UR22),
  calibration micro, **égalisation automatique** vers une courbe cible (moyenne de plusieurs positions du micro),
  **alignement automatique** des haut-parleurs (délais + polarité, par balayage ou sans câble).
- Annuler / rétablir (Ctrl+Z / Ctrl+Y), comparaison A/B.
- **Styles** : Moderne (5 couleurs : Nocturne, Braise, Aurore, Forêt, Studio clair), Grande console (VU à aiguille,
  boutons à capuchon, faders longue course), Verre dépoli, Tactile (grandes commandes, grand volume), Hi-fi rétro (afficheur VFD).
- **Alerte saturation** (notification Windows + Home Assistant), voyants **LIMIT / CLIP** sur les tranches.
- **Volume général** (décale les 4 sorties ensemble) pilotable au **bouton USB** (encodeur + clic = mute).
- **Home Assistant** via MQTT (découverte automatique) : Volume, Mute, Preset, Saturation, Limiteur actif, Signal présent.
- **Historique** daté de chaque enregistrement dans le DSP, **mesure avant / après** l'auto-EQ (reprise dans la fiche PDF).
- **Mise à jour automatique** depuis les releases GitHub, **rapports de plantage** (dossier des journaux dans Réglages).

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
build.bat
```
`build.bat` exclut les modules Qt inutilisés, embarque les polices (`fonts/`, licence OFL) puis lance Inno Setup.

## Publier une version
Mettre à jour `studio/__init__.py`, `installer.iss` et `CHANGELOG.md`, puis pousser un tag `vX.Y.Z` :
GitHub Actions lance les tests, construit l'installeur et crée la release (que l'appli propose ensuite en mise à jour).

## Protocole
Le protocole USB (HID, VID 0x0168 / PID 0x0821) a été décodé : voir `PROTOCOL.md` et le paquet `dsp4x4/`
(utilisable seul en Python pour scripter le DSP).

```python
from dsp4x4 import DSP4x4, protocol as P
d = DSP4x4(); d.open()
d.set_gain(4, P.db_to_gain(-6))      # Out1 à -6 dB
d.set_mute(7, True)                  # mute Out4
```
