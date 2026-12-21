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
- Vu-metres (0x40) : 9 triplets ; canal i : niveau lineaire 16 bits = (b0<<8)|b2 sur 32768 ; 9e triplet = etat.

## Carte du dump (450 octets)
- 0..1 entete, 2..15 nom du preset.
- Entree i : base 16+24i : nom[10], gate attack/release/hold/seuil (4 x u16), gain u16 (+18), phase u8 (+20), lien u16 (+22).
- Sortie o : base 112+74o : nom[8], matrice u16 (+8), HPF freq (+10), LPF freq (+12), HPF type (+14), LPF type (+15),
  7 x PEQ a +16+6k (gain u16, freq u16, Q u8, type u8), comp ratio (+58) knee (+59) attack (+60) release (+62) seuil (+64),
  gain (+66), phase (+68), delai u16 (+70), lien u16 (+72).
- 408 : masque mute entrees ; 410 : masque mute sorties ; 412+2o : masque bypass des 7 bandes PEQ de la sortie o ; 428 : masque bypass EQ global des sorties.
- Une commande 0x10 (hello) est necessaire a l'ouverture avant toute autre requete.
