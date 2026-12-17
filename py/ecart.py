# -*- coding: utf-8 -*-
"""`harnais ecart AVANT APRES` — ce qui change entre deux captures d'écran, dit en
texte, et seulement les zones qui changent en image.

POURQUOI (mesuré le 16/12/2026 sur un poste, 30 jours) : 3 524 captures relues par
25 agents, environ 6,5 M de jetons versés au contexte (règle publiée : une image
coûte ⌈largeur/28⌉ × ⌈hauteur/28⌉ jetons, 1 716 en médiane, 4 784 au plus). Six sur
dix suivent une autre capture à moins de trois gestes : l'agent prend un rendu,
retouche, reprend un rendu, et compare à l'œil deux images entières.

CE QU'IL FAIT : il compare les deux images pixel à pixel, hors du contexte de
l'agent, et ne rend que :
  - le nombre de pixels qui changent, et les zones où ils sont (rectangles) ;
  - pour chaque zone, une petite image « avant | après » recadrée ;
  - un plan : la page entière en vignette, les zones encadrées.
L'agent n'ouvre que ce dont il a besoin : souvent rien (le texte suffit), sinon un
recadrage de quelques dizaines de jetons au lieu de deux captures de 2 700.

LIMITES : PNG seulement (ce que rendent Chrome, Edge et Playwright), 8 bits, non
entrelacé. La transparence est ignorée. Un écart de couleur sous la tolérance
(8 sur 255 par canal) est tenu pour du lissage et ne compte pas. Deux captures de
tailles différentes sont comparées sur leur partie commune, et l'écart de taille
est dit. Bibliothèque standard seule.

    harnais ecart AVANT.png APRES.png
    harnais ecart AVANT.png APRES.png --sortie DOSSIER --cote 600
    harnais ecart AVANT.png APRES.png --tolerance 0 --zones 10 --json
"""
import json
import os
import struct
import sys
import zlib

TOLERANCE = 8     # écart par canal (sur 255) tenu pour du lissage
TUILE = 16        # grain du regroupement en zones, en pixels
VOISINAGE = 2     # deux tuiles changées à 2 tuiles l'une de l'autre font une même zone
MARGE = 32        # pixels de contexte autour d'une zone recadrée
ZONES = 6         # zones rendues en image, les plus grandes d'abord
COTE = 800        # plus grand côté d'une image de zone
PLAN = 400        # plus grand côté du plan
LISIERE = 4       # bande entre « avant » et « après »
MAGENTA = (255, 0, 255)
SIGNATURE = b"\x89PNG\r\n\x1a\n"


class ImageIllisible(Exception):
    pass


def jetons(l, h):
    """Le coût d'une image au contexte, selon la règle publiée : ⌈l/28⌉ × ⌈h/28⌉,
    après réduction au plus grand côté de 2 576 px, plafonné à 4 784."""
    if max(l, h) > 2576:
        f = 2576.0 / max(l, h)
        l, h = max(1, int(l * f)), max(1, int(h * f))
    return min(-(-l // 28) * -(-h // 28), 4784)


# ── Lecture d'un PNG ───────────────────────────────────────────────────────────

def _masques(n):
    return int.from_bytes(b"\x7f" * n, "big"), int.from_bytes(b"\x80" * n, "big")


def _defiltre(filtre, brut, prec, bpp, masques):
    """Une ligne PNG défiltrée. « Up » (le plus courant chez Chrome) se fait octet à
    octet en une seule addition sur un grand entier, sans retenue entre octets."""
    n = len(brut)
    if filtre == 0:
        return bytes(brut)
    if filtre == 2:
        a, b = int.from_bytes(brut, "big"), int.from_bytes(prec, "big")
        m7, m8 = masques
        return (((a & m7) + (b & m7)) ^ ((a ^ b) & m8)).to_bytes(n, "big")
    ligne = bytearray(brut)
    if filtre == 1:
        for i in range(bpp, n):
            ligne[i] = (ligne[i] + ligne[i - bpp]) & 255
    elif filtre == 3:
        for i in range(n):
            g = ligne[i - bpp] if i >= bpp else 0
            ligne[i] = (ligne[i] + ((g + prec[i]) >> 1)) & 255
    elif filtre == 4:
        for i in range(n):
            if i >= bpp:
                a, c = ligne[i - bpp], prec[i - bpp]
            else:
                a = c = 0
            b = prec[i]
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            if pa <= pb and pa <= pc:
                v = a
            elif pb <= pc:
                v = b
            else:
                v = c
            ligne[i] = (ligne[i] + v) & 255
    else:
        raise ImageIllisible("filtre PNG inconnu (%d)" % filtre)
    return bytes(ligne)


def lit_png(chemin):
    """(largeur, hauteur, [lignes en RVB, 3 octets par pixel])."""
    try:
        with open(chemin, "rb") as f:
            d = f.read()
    except OSError as e:
        raise ImageIllisible("illisible : %s" % e.strerror)
    if d[:8] != SIGNATURE:
        raise ImageIllisible("pas un PNG")
    i, idat, palette, entete = 8, [], None, None
    while i + 8 <= len(d):
        n = struct.unpack(">I", d[i:i + 4])[0]
        t = d[i + 4:i + 8]
        corps = d[i + 8:i + 8 + n]
        if t == b"IHDR":
            entete = struct.unpack(">IIBBBBB", corps[:13])
        elif t == b"PLTE":
            palette = corps
        elif t == b"IDAT":
            idat.append(corps)
        elif t == b"IEND":
            break
        i += 12 + n
    if not entete:
        raise ImageIllisible("PNG sans en-tête")
    l, h, prof, coul, _comp, _filt, entrelace = entete
    if prof != 8:
        raise ImageIllisible("PNG en %d bits : seuls les PNG 8 bits sont lus" % prof)
    if entrelace:
        raise ImageIllisible("PNG entrelacé : non lu")
    canaux = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(coul)
    if not canaux:
        raise ImageIllisible("type de couleur PNG inconnu (%d)" % coul)
    if coul == 3 and not palette:
        raise ImageIllisible("PNG à palette sans palette")
    try:
        brut = zlib.decompress(b"".join(idat))
    except zlib.error:
        raise ImageIllisible("PNG abîmé")
    pas = l * canaux
    if len(brut) < h * (pas + 1):
        raise ImageIllisible("PNG tronqué")
    masques = _masques(pas)
    prec = bytes(pas)
    lignes = []
    if coul == 3:
        tables = [bytes((palette[3 * k + c] if 3 * k + c < len(palette) else 0)
                        for k in range(256)) for c in range(3)]
    for y in range(h):
        o = y * (pas + 1)
        ligne = _defiltre(brut[o], brut[o + 1:o + 1 + pas], prec, canaux, masques)
        prec = ligne
        if coul == 2:
            lignes.append(ligne)
            continue
        rvb = bytearray(l * 3)
        if coul == 6:
            rvb[0::3], rvb[1::3], rvb[2::3] = ligne[0::4], ligne[1::4], ligne[2::4]
        elif coul == 0:
            rvb[0::3] = rvb[1::3] = rvb[2::3] = ligne
        elif coul == 4:
            g = ligne[0::2]
            rvb[0::3] = rvb[1::3] = rvb[2::3] = g
        else:
            rvb[0::3] = ligne.translate(tables[0])
            rvb[1::3] = ligne.translate(tables[1])
            rvb[2::3] = ligne.translate(tables[2])
        lignes.append(bytes(rvb))
    return l, h, lignes


def ecrit_png(chemin, l, h, lignes):
    """Un PNG RVB 8 bits, sans filtre."""
    def bloc(t, corps):
        return struct.pack(">I", len(corps)) + t + corps + struct.pack(
            ">I", zlib.crc32(t + corps) & 0xFFFFFFFF)
    brut = b"".join(b"\x00" + ln for ln in lignes)
    with open(chemin, "wb") as f:
        f.write(SIGNATURE + bloc(b"IHDR", struct.pack(">IIBBBBB", l, h, 8, 2, 0, 0, 0))
                + bloc(b"IDAT", zlib.compress(brut, 6)) + bloc(b"IEND", b""))


# ── Comparaison ────────────────────────────────────────────────────────────────

def compare(A, B, l, h, tolerance=TOLERANCE):
    """{tuile: [x0, y0, x1, y1, pixels]} sur la partie commune (l × h), x1 et y1 inclus.
    Les lignes identiques se sautent d'un coup ; dans une ligne qui change, seule la
    plage entre le premier et le dernier octet différent est parcourue."""
    tuiles = {}
    for y in range(h):
        ra, rb = A[y][:l * 3], B[y][:l * 3]
        if ra == rb:
            continue
        x = int.from_bytes(ra, "big") ^ int.from_bytes(rb, "big")
        n = len(ra)
        debut = n - (x.bit_length() + 7) // 8
        fin = n - 1 - ((x & -x).bit_length() - 1) // 8
        ty = y // TUILE
        for px in range(debut // 3, fin // 3 + 1):
            i = 3 * px
            if (abs(ra[i] - rb[i]) > tolerance or abs(ra[i + 1] - rb[i + 1]) > tolerance
                    or abs(ra[i + 2] - rb[i + 2]) > tolerance):
                k = (px // TUILE, ty)
                t = tuiles.get(k)
                if t is None:
                    tuiles[k] = [px, y, px, y, 1]
                else:
                    if px < t[0]:
                        t[0] = px
                    if px > t[2]:
                        t[2] = px
                    t[3] = y
                    t[4] += 1
    return tuiles


def zones(tuiles):
    """Les tuiles changées, regroupées en zones : [x0, y0, x1, y1, pixels], les plus
    grandes (en pixels changés) d'abord."""
    reste, rendu = set(tuiles), []
    while reste:
        pile = [reste.pop()]
        z = None
        while pile:
            k = pile.pop()
            t = tuiles[k]
            if z is None:
                z = list(t)
            else:
                z[0], z[1] = min(z[0], t[0]), min(z[1], t[1])
                z[2], z[3] = max(z[2], t[2]), max(z[3], t[3])
                z[4] += t[4]
            tx, ty = k
            for dx in range(-VOISINAGE, VOISINAGE + 1):
                for dy in range(-VOISINAGE, VOISINAGE + 1):
                    v = (tx + dx, ty + dy)
                    if v in reste:
                        reste.discard(v)
                        pile.append(v)
        rendu.append(z)
    return sorted(rendu, key=lambda z: (-z[4], z[1], z[0]))


# ── Images rendues ─────────────────────────────────────────────────────────────

def _recadre(lignes, x0, y0, x1, y1):
    return [ln[3 * x0:3 * (x1 + 1)] for ln in lignes[y0:y1 + 1]]


def _reduit(lignes, l, h, cote):
    """Au plus proche voisin, jusqu'à `cote` pixels sur le plus grand côté."""
    if max(l, h) <= cote:
        return l, h, lignes
    f = float(cote) / max(l, h)
    l2, h2 = max(1, int(l * f)), max(1, int(h * f))
    cols = [min(l - 1, int(x / f)) for x in range(l2)]
    rendu = []
    for y in range(h2):
        src = lignes[min(h - 1, int(y / f))]
        out = bytearray(l2 * 3)
        for c in range(3):
            out[c::3] = bytes(src[3 * x + c] for x in cols)
        rendu.append(bytes(out))
    return l2, h2, rendu


def _cadre(lignes, l, h, x0, y0, x1, y1):
    """Un cadre magenta de 2 px, dessiné sur place."""
    px = bytes(MAGENTA)
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(l - 1, x1), min(h - 1, y1)
    for y in range(y0, y1 + 1):
        ln = bytearray(lignes[y])
        if y - y0 < 2 or y1 - y < 2:
            ln[3 * x0:3 * (x1 + 1)] = px * (x1 - x0 + 1)
        else:
            for x in (x0, x0 + 1, x1 - 1, x1):
                if x0 <= x <= x1:
                    ln[3 * x:3 * x + 3] = px
        lignes[y] = bytes(ln)


def taille_de_zone(z, l, h, cote=COTE):
    """La taille de l'image « avant | après » d'une zone, sans la construire."""
    w = min(l - 1, z[2] + MARGE) - max(0, z[0] - MARGE) + 1
    hh = min(h - 1, z[3] + MARGE) - max(0, z[1] - MARGE) + 1
    lt, ht = (2 * w + LISIERE, hh) if w <= hh else (w, 2 * hh + LISIERE)
    if max(lt, ht) <= cote:
        return lt, ht
    f = float(cote) / max(lt, ht)
    return max(1, int(lt * f)), max(1, int(ht * f))


def image_de_zone(A, B, z, l, h, cote=COTE):
    """« avant | après » côte à côte (zone haute) ou l'un sur l'autre (zone large)."""
    x0, y0 = max(0, z[0] - MARGE), max(0, z[1] - MARGE)
    x1, y1 = min(l - 1, z[2] + MARGE), min(h - 1, z[3] + MARGE)
    a, b = _recadre(A, x0, y0, x1, y1), _recadre(B, x0, y0, x1, y1)
    w, hh = x1 - x0 + 1, y1 - y0 + 1
    if w <= hh:
        bande = bytes(MAGENTA) * LISIERE
        lignes = [ra + bande + rb for ra, rb in zip(a, b)]
        lt, ht = 2 * w + LISIERE, hh
    else:
        lignes = a + [bytes(MAGENTA) * w] * LISIERE + b
        lt, ht = w, 2 * hh + LISIERE
    return _reduit(lignes, lt, ht, cote)


def plan(B, l, h, liste, cote=PLAN):
    lp, hp, lignes = _reduit(list(B), l, h, cote)
    lignes = list(lignes)
    f = float(lp) / l
    for z in liste:
        _cadre(lignes, lp, hp, int(z[0] * f) - 2, int(z[1] * f) - 2,
               int(z[2] * f) + 2, int(z[3] * f) + 2)
    return lp, hp, lignes


# ── Commande ───────────────────────────────────────────────────────────────────

def _nombre(n):
    return "{:,}".format(n).replace(",", " ")


def _pour_cent(n, total):
    p = 100.0 * n / total if total else 0.0
    return ("%.2f" % p).replace(".", ",") + " %"


def ecart(avant, apres, sortie=None, tolerance=TOLERANCE, nb_zones=ZONES, cote=COTE):
    """Le rapport (dict). Écrit les images de zone et le plan dans `sortie`."""
    la, ha, A = lit_png(avant)
    lb, hb, B = lit_png(apres)
    l, h = min(la, lb), min(ha, hb)
    liste = zones(compare(A, B, l, h, tolerance))
    total = sum(z[4] for z in liste)
    r = {
        "avant": {"largeur": la, "hauteur": ha},
        "apres": {"largeur": lb, "hauteur": hb},
        "meme_taille": (la, ha) == (lb, hb),
        "compare": {"largeur": l, "hauteur": h},
        "tolerance": tolerance,
        "identiques": not liste and (la, ha) == (lb, hb),
        "pixels": total,
        "sur": l * h,
        "zones": [{"x": z[0], "y": z[1], "largeur": z[2] - z[0] + 1,
                   "hauteur": z[3] - z[1] + 1, "pixels": z[4]} for z in liste],
        "jetons_deux_captures": jetons(la, ha) + jetons(lb, hb),
        "images": [],
    }
    if liste:
        if sortie is None:
            sortie = os.path.splitext(apres)[0] + "-ecart"
        os.makedirs(sortie, exist_ok=True)
        # Mesuré sur de vraies paires : quand l'écart touche la moitié de la page, les
        # recadrages coûtent plus que l'« après » entier. Alors on ne les écrit pas.
        prevu = sum(jetons(*taille_de_zone(z, l, h, cote)) for z in liste[:nb_zones])
        r["jetons_apres"] = jetons(lb, hb)
        surface = sum((z[2] - z[0] + 1) * (z[3] - z[1] + 1) for z in liste)
        r["trop"] = prevu > r["jetons_apres"] // 2 or surface > l * h // 2
        for n, z in enumerate([] if r["trop"] else liste[:nb_zones], 1):
            lz, hz, lignes = image_de_zone(A, B, z, l, h, cote)
            p = os.path.join(sortie, "zone-%d.png" % n)
            ecrit_png(p, lz, hz, lignes)
            r["images"].append({"zone": n, "chemin": p, "largeur": lz, "hauteur": hz,
                                "jetons": jetons(lz, hz)})
        lp, hp, lignes = plan(B[:h], l, h, liste[:nb_zones])
        p = os.path.join(sortie, "plan.png")
        ecrit_png(p, lp, hp, lignes)
        r["images"].append({"zone": 0, "chemin": p, "largeur": lp, "hauteur": hp,
                            "jetons": jetons(lp, hp)})
        r["sortie"] = sortie
    return r


def texte(r):
    l = []
    if not r["meme_taille"]:
        l.append("tailles différentes : %d×%d avant, %d×%d après — comparées sur la partie "
                 "commune, %d×%d" % (r["avant"]["largeur"], r["avant"]["hauteur"],
                                     r["apres"]["largeur"], r["apres"]["hauteur"],
                                     r["compare"]["largeur"], r["compare"]["hauteur"]))
    if not r["zones"]:
        l.append("aucun pixel ne change au-delà de la tolérance (%d sur 255)" % r["tolerance"])
        return "\n".join(l)
    l.append("%d zone(s) changent · %s pixels sur %s (%s)" % (
        len(r["zones"]), _nombre(r["pixels"]), _nombre(r["sur"]),
        _pour_cent(r["pixels"], r["sur"])))
    for n, z in enumerate(r["zones"], 1):
        l.append("  zone %d : x %d–%d, y %d–%d (%d×%d) · %s pixels" % (
            n, z["x"], z["x"] + z["largeur"] - 1, z["y"], z["y"] + z["hauteur"] - 1,
            z["largeur"], z["hauteur"], _nombre(z["pixels"])))
    l.append("images, dans %s :" % r["sortie"])
    for im in r["images"]:
        quoi = ("la page en vignette, zones encadrées" if im["zone"] == 0
                else "zone %d, avant | après" % im["zone"])
        l.append("  %-11s %s, %d×%d → ~%s jetons" % (
            os.path.basename(im["chemin"]), quoi, im["largeur"], im["hauteur"],
            _nombre(im["jetons"])))
    if r.get("trop"):
        l.append("  les zones couvrent trop de la page : leurs images coûteraient plus que la "
                 "moitié de l'après entier (~%s jetons) — ouvrir l'après, si besoin"
                 % _nombre(r["jetons_apres"]))
    elif len(r["zones"]) > len(r["images"]) - 1:
        l.append("  (%d zones en image sur %d : --zones pour plus)" % (
            len(r["images"]) - 1, len(r["zones"])))
    l.append("les deux captures entières auraient coûté ~%s jetons"
             % _nombre(r["jetons_deux_captures"]))
    return "\n".join(l)


USAGE = ("usage : harnais ecart AVANT.png APRES.png [--sortie DOSSIER] [--tolerance N] "
         "[--zones N] [--cote N] [--json]")


def main(args):
    pos, sortie, json_ = [], None, False
    reglages = {"--tolerance": TOLERANCE, "--zones": ZONES, "--cote": COTE}
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-h", "--aide", "--help"):
            print(__doc__.strip())
            return 0
        if a in reglages:
            try:
                reglages[a] = int(args[i + 1])
            except (IndexError, ValueError):
                print("harnais ecart : %s attend un nombre" % a)
                return 1
            i += 2
            continue
        if a == "--sortie":
            if i + 1 >= len(args):
                print("harnais ecart : --sortie attend un dossier")
                return 1
            sortie, i = args[i + 1], i + 2
            continue
        if a == "--json":
            json_, i = True, i + 1
            continue
        if a.startswith("--"):
            print("harnais ecart : option inconnue %s\n%s" % (a, USAGE))
            return 1
        pos.append(a)
        i += 1
    if len(pos) != 2:
        print(USAGE)
        return 1
    if not (0 <= reglages["--tolerance"] <= 255) or reglages["--zones"] < 1 \
            or reglages["--cote"] < 32:
        print("harnais ecart : tolérance de 0 à 255, au moins une zone, côté d'au moins 32")
        return 1
    try:
        r = ecart(pos[0], pos[1], sortie, reglages["--tolerance"], reglages["--zones"],
                  reglages["--cote"])
    except ImageIllisible as e:
        print("harnais ecart : %s" % e)
        return 1
    except OSError as e:
        print("harnais ecart : écriture impossible (%s)" % e.strerror)
        return 1
    print(json.dumps(r, ensure_ascii=False, indent=1) if json_ else texte(r))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
