# t.racks DSP 4x4 Mini - protocole USB (retro-ingenierie 2026-12-21)

USB HID VID 0x0168 PID 0x0821 ("Dsp Process" / Musicrown). Rapports de 64 octets (+ ID de rapport 0x00).

## Trame
PC -> DSP : 10 02 | 00 01 | LEN | CMD DATA... | 10 03 | CHK
DSP -> PC : 10 02 | 01 00 | LEN | CMD DATA... | 10 03 | CHK
LEN = octets CMD+DATA ; CHK = XOR(LEN, CMD, DATA...)
ACK d'une ecriture : LEN=01, CMD=01. Associer les reponses par CMD (la file peut contenir des 0x40 en retard).
Canaux : 0-3 = InA..InD, 4-7 = Out1..Out4. u16 = little-endian.

## Lecture / sync
| CMD | Requete | Reponse |
|---|---|---|
| 10 | - | 10 1e (hello) |
| 13 | - | ASCII "4x4MINI V010" |
| 2c | - | 00 27 0f 00 00 00 00 (verrou/mot de passe ?) |
| 22 | - | 30 x 00 (?) |
| 14 | - | index preset courant |
| 29 | n (0..29) | 29 n + nom preset (14 car.) |
| 27 | bloc 0..8 | 24 bloc + 50 octets = config courante complete |
| 12 | - | 01 (fin de sync) |
| 40 | - | 1c octets : niveaux 4 entrees + 4 sorties (vu-metres, poll ~300 ms) |

## Ecriture
| CMD | Donnees | Notes |
|---|---|---|
| 34 | ch, gain u16 | dB = (v-280)/10 (0 dB = 280) |
| 35 | ch, mute u8 | |
| 36 | ch, phase u8 | 1 = inverse |
| 38 | ch, delay u16 | echantillons a 48 kHz |
| 3a | out, masque u8 | matrice : bit0=InA .. bit3=InD |
| 3c | ch, u8 | bypass global EQ |
| 3e | ch, attack u16, release u16, hold u16, seuil u16 | Gate. temps = ms-1, seuil dB = v*0.5-90 |
| 30 | ch, ratio u8, knee u8, attack u16, release u16, seuil u16 | Compresseur, meme echelle seuil |
| 31 | ch, freq u16, type u8 | Passe-bas |
| 32 | ch, freq u16, type u8 | Passe-haut |
| 33 | ch, bande 0-6, gain u16, freq u16, Q u8, type u8, bypass u8 | PEQ. gain dB=(v-120)/10 |

Freq (PEQ/HP/LP) : f = 19.7 Hz * 2^(idx/30), idx 0..300.
Q : index (0x19 = 1.70).
Type PEQ : 0 Peak, 1 Low Shelf, 2 High Shelf, 3 Low Pass, 4 High Pass, 5 Allpass1, 6 Allpass2.
Type HP/LP : 0 = bypass, 1 BW-6, 2 BL-6, 3 BW-12, 4 BL-12, 5 LK-12, 6 BW-18, 7 BL-18, 8 BW-24, 9 BL-24, 10 LK-24.

## Presets / systeme
| CMD | Donnees | Notes |
|---|---|---|
| 26 | nom 14 car. (ASCII, padding espaces) | nom du preset a stocker (reponse 01 + nom) |
| 21 | slot | Store : ecrit la config courante dans le slot (0 = F00, 1..29 = U01..U29) |
| 20 | slot | Recall : charge le slot (relire ensuite 27/12) |
| 12 | - | fin de transaction / resync |
| 2a | src, dst | copie integrale d'un canal (menu Copy, et Link a la creation) |
| 3b | ch, masque | groupe de liaison (In : bit0..3 = InA..InD ; Out : bit0..3 = Out1..Out4). Masque = bit du canal seul quand non lie, 0 pour un esclave |
| 39 | mode, freq | Test Tone. mode 0 = entree analogique, 1 = bruit rose, 2 = bruit blanc, 3 = sinus. freq = index 1/3 d'octave ISO (0 = 20 Hz, 7 = 100 Hz...) |

## Sauvegarde / restauration complete (.unt)
Lecture (menu Upload) : 19 00 00 -> bloc systeme 0x22 octets (contient le code de verrouillage en ASCII, ex. "1234", et le preset courant) ;
puis 24 slot, puis 28 bloc 0..8 (lecture d'un preset stocke), puis 12.
Ecriture (menu Download) : 23 (preparation), 1a + bloc systeme, 25 bloc 09 + 50 octets (x9, ACK 25 n), puis 04 = redemarrage de l'appareil (deconnexion USB ~5 s).

## Structure du dump (9 x 50 = 450 octets, cmd 27/28/25)
[0] slot/flag, [1] ff, [2..15] nom preset, puis 4 structures Entree (nom 10, gate 8, gain 2, mute/phase 2, link 2),
puis 4 structures Sortie (nom 8, matrice 2, mute/phase 2, LP freq 2 + type 2, HP freq 2 + type 2, 7 x PEQ (gain 2, freq 2, Q 1, type 1), comp 8, gain 2, delay 2, link 2).
(offsets exacts a confirmer dans la bibliotheque, par comparaison avec les ecritures unitaires).

## Non capture
- Lock : necessite la saisie d'un code (defaut 1234) - a faire par l'utilisateur sous hook si besoin.
- Factory Default : volontairement non execute (efface les presets).

## Tables et bornes (relevees le 2026-12-21)
- Gain entree/sortie (u16) : 0..400. brut < 80 : dB = -60 + 0.5*brut ; sinon dB = (brut-280)/10. Plage -60..+12 dB.
- PEQ gain : 0..240, dB = (v-120)/10 (+-12 dB). Freq : 0..300, f = 19.7*2^(i/30) (19.7 Hz..20.17 kHz). Q : 0..100, Q = 0.4*2^(i/12) (0.40..128).
- Delai : 0..32640 echantillons (0..680 ms @ 48 kHz).
- Gate : seuil 0..180 (-90..0 dB), attack 0..998 (1..999 ms), hold 9..998 (10..999 ms), release 0..2999 (1..3000 ms).
- Comp : seuil 0..220 (-90..+20 dB), ratio index 0..15 = 1.0,1.1,1.3,1.5,1.7,2,2.5,3,3.5,4,5,6,8,10,20,Limit ; knee 0..12 dB.
- Vu-metres (0x40) : voir la section « Complements 1.3.0 » (niveau sur 24 bits, l'ancienne lecture 16 bits etait fausse).

## Carte du dump (450 octets)
- 0..1 entete, 2..15 nom du preset.
- Entree i : base 16+24i : nom[10], gate attack/release/hold/seuil (4 x u16), gain u16 (+18), phase u8 (+20), lien u16 (+22).
- Sortie o : base 112+74o : nom[8], matrice u16 (+8), HPF freq (+10), LPF freq (+12), HPF type (+14), LPF type (+15),
  7 x PEQ a +16+6k (gain u16, freq u16, Q u8, type u8), comp ratio (+58) knee (+59) attack (+60) release (+62) seuil (+64),
  gain (+66), phase (+68), delai u16 (+70), lien u16 (+72).
- 408 : masque mute entrees ; 410 : masque mute sorties ; 412+2o : masque bypass des 7 bandes PEQ de la sortie o ; 428 : masque bypass EQ global des sorties.
- Une commande 0x10 (hello) est necessaire a l'ouverture avant toute autre requete.


## Complements 1.3.0 (verifies sur l'appareil le 2026-12-21 ; croises avec miniDSP-Linux, openDSP-4x4, DSP408 Console)

### Vu-metres 0x40 (reponse 28 octets : 40 + 8 triplets + 3 octets d'etat)
- Triplet = [moyen][fort][faible] : `niveau24 = faible | moyen<<8 | fort<<16` (ff ff ff = 0).
- Ecretage (LED rouge de l'editeur) : niveau24 >= 74058. DSP4x4 Studio affiche 20*log10(niveau24 / 74058) (0 dB = ecretage).
- Octet 25 : limiteurs en action, bit k = sortie k.
- Octet 26 : presence de signal. Mesure : 1 dans 73 % des lectures avec musique (niveau moyen 2562),
  0 au silence (moyen 163). Utilise comme capteur « Signal present ».
- Octet 27 : saturation d'une entree apres son gain (seuil vers niveau 16 bits 256 = niveau24 65536).
- Etalonnage dBu (miniDSP-Linux, au voltmetre) : 0 dBu ~ niveau24 80*256.

### Lecture d'un preset stocke : 24 slot puis 28 page 0..8
- Ne rappelle PAS le preset : programme actif (0x27) et preset courant (0x14) identiques avant/apres
  (verifie sur U02 alors que U01 etait actif). DSP4x4 Studio verifie quand meme et remet en place si besoin.

### Nouvelles commandes d'ecriture
| CMD | Donnees | Notes |
|---|---|---|
| 3d | voie, 8 octets ASCII (bourrage 00) | nom de voie garde dans le DSP (0-3 entrees, 4-7 sorties) |
| 15 | unite | affichage du delai : 0 = ms, 1 = m, 2 = ft (octet 424 du dump). Le delai reste en echantillons (0x38). |
| 2f | 4 chiffres ASCII | fixe le code de verrouillage ET verrouille aussitot (non utilise : pas de procedure connue si code perdu) |
| 2d | 00 + 4 chiffres | deverrouillage ; reponse 2d 00 01 = bon code, 2d 00 00 = faux |

### Octet 0x10 dans les donnees
- Pas d'echappement necessaire sur le Mini V010 : delai = 16 echantillons (10 00) envoye brut, relu 16.
  (openDSP-4x4 decrit un doublement 10 10 sur le Mini Pro : a verifier si le Pro est pris en charge.)

### Memoire systeme (19 adresse_faible adresse_forte longueur), lecture seule
- 32 Ko (l'adresse 0x8000 revient a 0). Bloc 0x0000 : 01 1e "0000" 00 00 27 0f 00 00 "1234"(code) 00 0a 00 "4x4D Amplifier"(nom).
- Pages non vides (x 256 octets) : 0, 1, 7, 16, 17, 30, 37, 44, 51, 53, 54, 61, 68, 71, 72 : presets stockes
  (ex. 0x1000 : nom de preset puis entree « InA »...). Le reste vaut ff. 1a (ecriture) non explore volontairement.

### 0x2c, 0x22
- 2c : 00 27 0f 00 00 [verrou] 00 : 0x270f = 9999 (compteur, aussi dans l'en-tete .unt), octet 6 = verrouille.
- 22 : ff 00 ... ff ... (table de 30 octets ; marqueur ff = debut de preset ; role exact inconnu).

## Etude du firmware (2026-12-22) — carte complete des opcodes

Firmware officiel Thomann extrait des updaters (`448459_...firmware_1.07.zip`, `555772_firmware_...mini_and_pro_v1.0.exe`).
Image ARM Cortex-M, 0x10E00 octets, signature interne `4x4MINI V010 20230511A` (Mini) / `4x4MINIPRO V010 20230106A` (Pro).
Repartiteur de commandes desassemble a 0x5900 : arbre binaire + deux tables de saut en ligne (plages 0x04-0x2e et 0x30-0x3d).
C'est la liste faisant autorite de ce que l'appareil traite reellement ; tout le reste est ignore (renvoye au gestionnaire d'erreur 0x5bfc).

### Commandes reconnues
- 0x04 reboot, 0x08 **entre en bootloader** (+ efface des presets), 0x09, 0x0f.
- 0x10 hello, 0x11, 0x12 fin de sync, 0x13 ident, 0x14 preset courant, 0x15 unite delai, 0x16, 0x19 lecture systeme, 0x1a ecriture systeme.
- 0x20 recall, 0x21 store, 0x22, 0x23 **factory default**, 0x24 select stored, 0x25 bulk write, 0x26 nom preset,
  0x27 read block, 0x28 read stored, 0x29 nom preset, 0x2a copy, 0x2c lock info, 0x2d unlock, 0x2e **lock PTS**, 0x2f fixe le code.
- 0x30 comp, 0x31 LPF, 0x32 HPF, 0x33 PEQ, 0x34 gain, 0x35 mute, 0x36 phase, 0x38 delay, 0x39 tone, 0x3a matrice,
  0x3b link, 0x3c bypass EQ, 0x3d nom voie, 0x3e gate, 0x3f, 0x40 vumetres.
- **0x50** lecture d'un octet d'etat indexe (handler 0x6360) — non utilise par l'editeur.
- **0x51** (handler 0x5e22).
- **0x52** lecture d'un bloc d'info etendu de 23 octets (handler 0x6118) — non utilise par l'editeur ; l'updater DSP 408 l'appelle « extended version ».
- **0x53** acces adresse sur 16 bits (handler 0x5f10).
- 0x6a comportement au demarrage.
- 0xa2, 0xa8, 0xb0, 0xb8, 0xbb : commandes reseau/service, verrouillees derriere un test `r3==0xFD` + drapeau « reseau active » = 0 sur l'ampli (inertes sur ce modele).

### Codes ignores (no-op, sans effet)
0x05-0x07, 0x0a-0x0e, 0x17, 0x18, 0x1b-0x1f, 0x2b, 0x37, et tout 0x41-0x4f, 0x54-0x69, 0x6b-0xa1, 0xa3-0xa7, 0xa9-0xaf, 0xb1-0xb7, 0xb9, 0xba, 0xbc+.

### Garde d'acces
Avant le switch, le firmware verifie l'etat d'adressage/verrou : quand l'unite n'est pas « adressee », seules 0x10/0x11/0x16 passent.

### Commandes dangereuses (ne jamais envoyer a l'aveugle)
- **0x08** : bascule en bootloader (PID 0x0904) et efface des presets. A l'origine de l'incident du 2026-12-21 ; recuperation par l'updater officiel (« Program OK !! »).
- **0x23** factory default, **0xa2 / 0xa8** service/effacement/ecriture de page, **0x2e / 0x2f** verrou PTS (peut bloquer l'appareil).

### Exploite dans DSP4x4 Studio (onglet Diagnostic, lecture seule)
0x52 (bloc 23 o), 0x50 (octet indexe), 0x19 (memoire systeme). Aucune ecriture n'est emise.
