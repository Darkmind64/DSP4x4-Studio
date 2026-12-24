# Historique des versions

## 1.6.1
- **Correction : page Diagnostic** — « Lire 0x50 » et « Lire 0x19 » lisaient toujours l'index/adresse par defaut au lieu de la valeur saisie. La valeur du champ est maintenant prise en compte au moment du clic.
- **Correction : page Mesure** — le balayage et le signal de test s'arretent desormais en quittant la page et a la deconnexion du DSP (avant, le DSP continuait d'emettre en arriere-plan).
- **Robustesse** : defaut mutable supprime dans MeterFrame et VuBridge ; sauvegarde auto differee de 2 s au demarrage pour ne plus retarder les premieres actions ; zip(..., strict=) explicite ; trace de debug sur la lecture des vumetres ; docstring du journal corrigee.
- **Nettoyage du code** : ~80 remontees de l'analyse statique corrigees (imports inutilises, litteraux, annotations, suppressions mortes).
- **Tests** : nouvelle suite 	est_core dans la CI (round-trips dump/JSON/.prs, annuler/refaire, coordination solo/volume, heuristique d'ecoute G/D, verificateur de config, cible perso, export CSV, sauvegarde NAS).

## 1.6.0
- **Verificateur de configuration** : un bouton « Verifier la config » (page Presets) signale les erreurs probables avant livraison — sortie routee mais mutee, EQ bypasse alors que des bandes sont reglees, limiteur au-dessus de 0 dB, phase inversee sur une seule voie d'une paire, entree non routee, delai enorme, niveau tres bas, pleine bande.
- **Courbe cible personnalisee** pour l'auto-EQ : charge une cible maison (frequence/dB), reutilisable (dossier Cibles).
- **Export des mesures en CSV** (mesure / corrige / cible par sortie) ; la fiche PDF contient deja les courbes avant/apres.
- **Sauvegardes copiees sur le NAS** : dossier reseau optionnel dans Reglages, applique aux sauvegardes manuelles et automatiques.
- **Generateur a niveau reglable** depuis la page Mesure (pilote le volume general) et **affichage SPL** apres une calibration en un point (sonometre de reference).

## 1.5.0
- **Version du firmware affichee** : lue a la connexion (commande 0x52) et montree dans Reglages ; la page Diagnostic affiche la build decodee (modele + date) en plus du hexa.
- **Generateur : balayage (sweep)** : un sinus parcourt les frequences tiers d'octave pour reperer les resonances a l'oreille.
- **Sauvegarde complete automatique** (hebdomadaire, optionnelle) du DSP au demarrage, comme filet de securite.
- **Courbe mesuree superposable sur le graphe de la Console** (bouton Mesure), en plus de la page Mesure.
- **Copier une enceinte stereo entiere** (Out1->Out3 et Out2->Out4) en un clic, pour les systemes multivoies.
- **Ecoute d'une bande** : n'apparie les deux voies que si c'est une vraie paire G/D (meme crossover ou liaison active), plus de melange grave/aigu sur un systeme multivoie ; avertit si l'EQ de la sortie est bypasse.
- **Volume general et solo** : mutes des sorties coordonnes (plus de desynchronisation quand on les combine).

## 1.4.3
- **Ecoute d'une bande** : agit desormais sur les deux voies de la paire materielle (Out1+Out2 ou Out3+Out4), que la liaison stereo soit active ou non, pour supprimer le desequilibre gauche/droite pendant le reglage.


## 1.4.2
- **Ecoute d'une bande** : prise en charge du mode stereo. Quand une paire de sorties est liee, l'ecoute accentue la bande et baisse le niveau sur les deux sorties (avant : une seule, l'autre restait forte et masquait l'effet). Sortie seule : comportement inchange.


## 1.4.1
- **Correction de mise en page** de la page Mesure : le panneau de droite ne deborde plus et le texte des champs n'est plus coupe (textes d'aide a la ligne, listes bornees, panneau elargi).


## 1.4.0
- **Etude du firmware officiel** (desassemblage ARM Cortex-M) : carte complete des commandes du DSP dans PROTOCOL.md
  (commandes reconnues, codes ignores, commandes dangereuses). Build du firmware identifiee : 4x4MINI V010 20230511A.
- **Nouvel onglet Diagnostic** (lecture seule) : bloc d'info etendu (0x52, donne la version exacte du firmware),
  octet d'etat indexe (0x50) et visualiseur hexa de la memoire systeme (0x19). Aucune ecriture n'est emise sur l'appareil.

## 1.3.1
- **Mise en page vÃ©rifiÃ©e** sur toutes les pages, tous les styles et 3 tailles de fenÃªtre (1180Ã—760, 1440Ã—900, 1920Ã—1080) :
  plus d'Ã©lÃ©ments Ã©crasÃ©s, qui se chevauchent ou dont le texte est coupÃ©.
- Les pages dÃ©filent si la fenÃªtre est trop basse au lieu d'Ãªtre Ã©crasÃ©es ; sur un Ã©cran bas, la Console replie
  la liste des 7 bandes (les bandes restent sur la courbe).
- Barre du haut adaptative : libellÃ©s raccourcis quand la fenÃªtre est Ã©troite (texte complet en info-bulle).
- RÃ©glages rÃ©organisÃ©s en grille, textes longs Ã  la ligne ; flÃ¨ches des listes et compteurs visibles dans tous les styles.
- Bandeaux des styles Grande console et Hi-fi rÃ©tro moins hauts ; dock du style Verre dÃ©poli plus compact.
- Test automatique de mise en page ajoutÃ© (exÃ©cutÃ© aussi sur GitHub).

## 1.3.0
- **VumÃ¨tres corrigÃ©s** : niveau lu sur 24 bits (l'octet fort Ã©tait ignorÃ©) et 0 dB = Ã©crÃªtage rÃ©el du DSP.
  L'alerte saturation se dÃ©clenchait environ 7 dB trop tÃ´t et pouvait manquer un vrai Ã©crÃªtage.
- **Voyants LIMIT** (limiteur en action) et **CLIP** sur les tranches, d'aprÃ¨s les indicateurs du DSP ;
  saturation des entrÃ©es signalÃ©e par l'indicateur dÃ©diÃ©.
- **Home Assistant** : capteurs Â« Limiteur actif Â» et Â« Signal prÃ©sent Â» (coupÃ© aprÃ¨s 60 s de silence,
  pratique pour allumer / Ã©teindre l'ampli).
- **Noms des voies gardÃ©s dans le DSP** (8 caractÃ¨res) : ils suivent le preset et se retrouvent sur un autre PC.
- **UnitÃ© d'affichage du dÃ©lai** (ms, mÃ¨tres, pieds) enregistrÃ©e dans le DSP.
- **Lecture des presets sans les rappeler** (vÃ©rifiÃ© sur l'appareil) : comparaison et sauvegarde complÃ¨te
  sans coupure ni changement de son.
- PROTOCOL.md complÃ©tÃ© (vumÃ¨tres, prÃ©sence de signal, mÃ©moire systÃ¨me, nouvelles commandes).

## 1.2.0
- **Mise Ã  jour automatique** : vÃ©rification au dÃ©marrage (une fois par jour) des releases GitHub, installation silencieuse
  et relance de l'appli ; rÃ©glages et presets conservÃ©s. Case Ã  cocher et bouton Â« VÃ©rifier maintenant Â» dans RÃ©glages.
- **Historique des enregistrements** : chaque Â« Enregistrer dans le DSP Â» est archivÃ©, datÃ©, sur le PC
  (300 derniers) ; on peut le recharger ou le comparer au rÃ©glage actuel.
- **Mesure avant / aprÃ¨s** : aprÃ¨s l'Ã©galisation automatique, la rÃ©ponse mesurÃ©e et la rÃ©ponse calculÃ©e aprÃ¨s correction
  sont affichÃ©es et conservÃ©es, et reprises dans la fiche d'installation PDF.
- **Rapports de plantage** : journal de fonctionnement, rapport dÃ©taillÃ© en cas d'erreur (copie en un clic).
- Installation par utilisateur (plus de demande d'administrateur).
- Tests automatiques et construction de l'installeur sur GitHub Actions.
- Correction : un enregistrement refusÃ© par le DSP n'est plus annoncÃ© comme rÃ©ussi.

## 1.1.0
- 4 styles : Grande console, Verre dÃ©poli, Tactile, Hi-fi rÃ©tro.
- Alignement automatique des haut-parleurs, auto-EQ multi-positions, import REW / Equalizer APO, alerte saturation,
  comparaison de deux rÃ©glages, Ã©coute d'une bande, fiche d'installation PDF.
- Courbes en cache, filtres Bessel exacts, dÃ©marrage plus rapide, installeur allÃ©gÃ©.

## 1.0.1
- Corrections : ordre Ã©critures / tÃ¢ches, sauvegarde complÃ¨te sÃ»re, dÃ©tection du dÃ©branchement, mute gÃ©nÃ©ral, bouton USB,
  historique d'annulation ; tests automatiques.

## 1.0.0
- PremiÃ¨re version.







