# Variantes envisagées par élément

Pour chaque élément : les variantes, celle retenue et pourquoi, et des pistes
concrètes pour modifier le code soi-même. Les options CLI citées permettent de
comparer les variantes sans toucher au code (`python3 tvid.py --help`).

---

## 1. Modifs mpeg2dec : flags, frame_period, progressive_sequence (A.4, A.8, B.5)

**Variante A — sidecar `flags.log` via une option `-l <fichier>`** (retenue)
Une ligne `clé=valeur` par image *affichée*, écrite au même endroit que l'appel
`output->draw` : la ligne N correspond donc à `N.pgm`. Tout vient de
`mpeg2_info_t` (déjà exposé par libmpeg2), aucune modif du parsing bas niveau.
+ alignement image ↔ flags garanti, lisible à l'œil, `grep`/`awk` friendly
− un fichier de plus à transporter avec les pgm
```c
if (info->display_fbuf) {
    log_frame_flags (info);   /* lit info->display_picture->flags,
                                 info->sequence->frame_period / ->flags */
    output->draw (...);
}
```

**Variante B — `fprintf(stderr, ...)` puis parsing de la sortie**
+ 3 lignes de C − mélangé aux autres messages de mpeg2dec, il faut rediriger
et filtrer ; facile de perdre l'alignement si un message s'intercale.

**Variante C — encoder les flags dans le nom du pgm** (`12_p0_t1_r0.pgm`)
+ aucun fichier annexe − modifie `video_out_pgm.c` (autre module), le parser
devient fragile, et `frame_period` / `progressive_sequence` n'ont rien à faire
dans chaque nom de fichier.

**Pourquoi A** : le plus simple à lire et à exploiter, et la modif reste isolée
dans `src/mpeg2dec.c` (une fonction `log_frame_flags` + une option).

Point vérifié : `frame_period` vaut bien 27e6/ips (1080000 à 25 ips, 1125000 à
24, 900900 à 29.97) sur des flux générés par ffmpeg.

**Pistes pour le modifier**
- Journaliser aussi `display_picture_2nd` (field pictures) et le
  `temporal_reference` : `log_frame_flags` dans `tools/mpeg2dec/src/mpeg2dec.c`.
- Ajouter les infos du GOP (`info->gop`, `GOP_FLAG_CLOSED_GOP`,
  `GOP_FLAG_BROKEN_LINK`) — utile pour repérer les coupures de montage (partie C).
- Journaliser `SEQ_MASK_VIDEO_FORMAT` et la colour description
  (`seq->colour_primaries`, `matrix_coefficients`) pour choisir la matrice
  YUV→RGB automatiquement (`tvid/flags.py` + `tvid/color.py`).

---

## 2. Parsing du .pgm et extraction Y, U, V (A.3, A.5)

Disposition vérifiée sur un flux 720x576 (en-tête `P5\n720 864\n255\n`) et
comparée octet à octet avec `ffmpeg -pix_fmt yuv420p` (écart max 1, dû à l'IDCT) :
Y en haut (h lignes), puis U à gauche et V à droite sur `chroma_height` lignes.

**Variante A — parser PGM générique** (blancs + commentaires `#`)
+ lit n'importe quel PGM − ~20 lignes pour un cas que mpeg2dec ne produit pas.

**Variante B — en-tête strict au format de mpeg2dec + assert de taille** (retenue)
```python
HEADER = re.compile(rb"P5\n(\d+) (\d+)\n255\n")
m = HEADER.match(data); w, h = int(m[1]), int(m[2])
assert len(data) == m.end() + w * h          # détecte un pgm tronqué
img = np.frombuffer(data, np.uint8, offset=m.end()).reshape(h, w)
y, u, v = img[:hy], img[hy:, :w//2], img[hy:, w//2:]   # vues, pas de copie
```
+ court, échoue bruyamment si le fichier n'est pas celui attendu
− ne lit que les PGM de mpeg2dec (assumé)

**Variante C — Pillow / imageio**
+ une ligne − dépendance en plus, pas de contrôle de cohérence.

**Pourquoi B** : choix de l'équipe (Thomas). Le seul point délicat est la
hauteur de Y : l'en-tête donne `h + chroma_height`. On lit `chroma_height`
dans `flags.log`, sinon on suppose du 4:2:0 (`h = 2/3` de la hauteur PGM).
Les fichiers sont triés numériquement (`10.pgm` après `9.pgm`).

**Pistes pour le modifier**
- Lire directement la sortie `mpeg2dec -o pgmpipe` (pgm concaténés sur stdout)
  au lieu d'un dossier : boucle sur `HEADER.match` dans `tvid/pgm.py`, et
  `load_stream` dans `tvid/pipeline.py`. Évite d'écrire des Go sur disque.
- Gérer le 4:4:4 (`UUVV` sur deux lignes, cf. commentaire de
  `video_out_pgm.c`) dans `split_planes`.
- Rogner à `display_width/height` (sequence display extension) au lieu de la
  taille codée multiple de 16 : `split_planes`, après avoir journalisé ces
  champs côté mpeg2dec.

---

## 3. Conversion YUV → RGB (A.5)

Paramètres comparables en CLI : `--yuv-matrix bt601|bt709`, `--full-range`,
`--chroma-upsampling dup|interp`.

**Variante A — flottant numpy, matrice paramétrée, chroma interpolée avec le
bon positionnement** (retenue)
```python
y = (Y - 16) * 255/219 ; cb = (U - 128) * 255/224 ; cr = (V - 128) * 255/224
r = y + 2(1-Kr) cr
b = y + 2(1-Kb) cb
g = y - 2Kb(1-Kb)/Kg cb - 2Kr(1-Kr)/Kg cr        # Kg = 1 - Kr - Kb
```
Chroma 4:2:0 → 4:4:4 avec `resample_2x(c, offset, axis)` : l'échantillon k est
à la position `2k + offset` ; offset 0 en horizontal (co-situé avec les colonnes
paires), 0.5 en vertical pour une image progressive, 0.25 / 0.75 pour un field
top / bottom (voir section bob).
+ lisible, une seule fonction de rééchantillonnage sert aussi au bob
− flottant : ~10 ms par image 720x576, largement suffisant

**Variante B — entier virgule fixe** (style libmpeg2 `convert/rgb.c`)
```python
# BT.601 range limité, coefficients * 256
c = Y.astype(np.int32) - 16; d = U - 128; e = V - 128
r = (298*c + 409*e + 128) >> 8
g = (298*c - 100*d - 208*e + 128) >> 8
b = (298*c + 516*d + 128) >> 8
```
+ ce que fait le matériel, exact au bit près − une table par matrice/range,
moins lisible, et l'interpolation chroma doit aussi être faite en entier.

**Variante C — duplication de chroma sans positionnement + matrice fixe BT.601**
+ 5 lignes − couleurs décalées d'une demi-ligne et marches d'escalier sur les
contours colorés ; disponible via `--chroma-upsampling dup` pour comparer.

**Pourquoi A, BT.601, range limité par défaut** : MPEG-2 SD (PAL/NTSC) est en
BT.601 range limité sauf indication contraire dans la sequence display
extension. Testé : sur une mire ffmpeg, BT.601 donne 28.8 dB de PSNR vs la
conversion de ffmpeg, BT.709 23 dB (les écarts restants sont sur les contours
saturés : ffmpeg interpole la chroma autrement).

**Pistes pour le modifier**
- Choisir la matrice automatiquement selon `matrix_coefficients` (à journaliser
  dans mpeg2dec) : `yuv_to_rgb` dans `tvid/color.py`, appelé par `tvid.py`.
- Remplacer l'interpolation linéaire par un filtre plus long (4 taps, Catmull-Rom)
  dans `resample_2x` : comparer sur les contours rouges de Jaggies1.
- Implémenter la variante B en option `--yuv-arith int` et mesurer le gain
  (`time python3 tvid.py ...`).
- Gérer le rapport d'aspect pixel (`pixel_width/height` du sequence header,
  16:9 anamorphique) en redimensionnant à l'affichage.
