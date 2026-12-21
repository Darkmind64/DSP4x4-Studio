# Historique des versions

## 1.3.0
- **Vumètres corrigés** : niveau lu sur 24 bits (l'octet fort était ignoré) et 0 dB = écrêtage réel du DSP.
  L'alerte saturation se déclenchait environ 7 dB trop tôt et pouvait manquer un vrai écrêtage.
- **Voyants LIMIT** (limiteur en action) et **CLIP** sur les tranches, d'après les indicateurs du DSP ;
  saturation des entrées signalée par l'indicateur dédié.
- **Home Assistant** : capteurs « Limiteur actif » et « Signal présent » (coupé après 60 s de silence,
  pratique pour allumer / éteindre l'ampli).
- **Noms des voies gardés dans le DSP** (8 caractères) : ils suivent le preset et se retrouvent sur un autre PC.
- **Unité d'affichage du délai** (ms, mètres, pieds) enregistrée dans le DSP.
- **Lecture des presets sans les rappeler** (vérifié sur l'appareil) : comparaison et sauvegarde complète
  sans coupure ni changement de son.
- PROTOCOL.md complété (vumètres, présence de signal, mémoire système, nouvelles commandes).

## 1.2.0
- **Mise à jour automatique** : vérification au démarrage (une fois par jour) des releases GitHub, installation silencieuse
  et relance de l'appli ; réglages et presets conservés. Case à cocher et bouton « Vérifier maintenant » dans Réglages.
- **Historique des enregistrements** : chaque « Enregistrer dans le DSP » est archivé, daté, sur le PC
  (300 derniers) ; on peut le recharger ou le comparer au réglage actuel.
- **Mesure avant / après** : après l'égalisation automatique, la réponse mesurée et la réponse calculée après correction
  sont affichées et conservées, et reprises dans la fiche d'installation PDF.
- **Rapports de plantage** : journal de fonctionnement, rapport détaillé en cas d'erreur (copie en un clic).
- Installation par utilisateur (plus de demande d'administrateur).
- Tests automatiques et construction de l'installeur sur GitHub Actions.
- Correction : un enregistrement refusé par le DSP n'est plus annoncé comme réussi.

## 1.1.0
- 4 styles : Grande console, Verre dépoli, Tactile, Hi-fi rétro.
- Alignement automatique des haut-parleurs, auto-EQ multi-positions, import REW / Equalizer APO, alerte saturation,
  comparaison de deux réglages, écoute d'une bande, fiche d'installation PDF.
- Courbes en cache, filtres Bessel exacts, démarrage plus rapide, installeur allégé.

## 1.0.1
- Corrections : ordre écritures / tâches, sauvegarde complète sûre, détection du débranchement, mute général, bouton USB,
  historique d'annulation ; tests automatiques.

## 1.0.0
- Première version.
