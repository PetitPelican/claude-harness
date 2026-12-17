# -*- coding: utf-8 -*-
"""`harnais ecart` (0.20.7) : ce qui change entre deux captures, dit en texte, et
seulement les zones qui changent en image. Bibliothèque standard seule."""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
import zlib
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import ecart  # noqa: E402

try:
    from PIL import Image  # noqa: F401 — seulement pour recouper le décodage
except ImportError:
    Image = None


def fond(l, h, rvb=(250, 250, 250)):
    return [bytearray(bytes(rvb) * l) for _ in range(h)]


def peint(img, x0, y0, x1, y1, rvb):
    for y in range(y0, y1 + 1):
        img[y][3 * x0:3 * (x1 + 1)] = bytes(rvb) * (x1 - x0 + 1)


def degrade(l, h):
    """Une image d'octets au hasard (graine fixe) : de quoi exercer les cinq filtres,
    égalités de Paeth comprises."""
    import random
    g = random.Random(7)
    return [bytearray(g.randbytes(3 * l)) for _ in range(h)]


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def ecrit(chemin, img, coul=2, filtre=None, palette=None, profondeur=8, entrelace=0):
    """Un PNG écrit à la main, avec le filtre voulu sur chaque ligne (cycle 0 à 4 par
    défaut), pour éprouver le lecteur sur ce que produisent les vrais encodeurs."""
    h, l = len(img), len(img[0]) // (1 if coul in (0, 3) else (2 if coul == 4 else
                                                                  (4 if coul == 6 else 3)))
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[coul]
    brut, prec = bytearray(), bytes(len(img[0]))
    for y, ln in enumerate(img):
        f = (y % 5) if filtre is None else filtre
        ln = bytes(ln)
        out = bytearray()
        for i, v in enumerate(ln):
            a = ln[i - bpp] if i >= bpp else 0
            b = prec[i]
            c = prec[i - bpp] if i >= bpp else 0
            pred = [0, a, b, (a + b) >> 1, _paeth(a, b, c)][f]
            out.append((v - pred) & 255)
        brut += bytes([f]) + out
        prec = ln

    def bloc(t, corps):
        return struct.pack(">I", len(corps)) + t + corps + struct.pack(
            ">I", zlib.crc32(t + corps) & 0xFFFFFFFF)
    d = ecart.SIGNATURE + bloc(b"IHDR", struct.pack(">IIBBBBB", l, h, profondeur, coul,
                                                     0, 0, entrelace))
    if palette:
        d += bloc(b"PLTE", palette)
    # Deux blocs IDAT : un vrai encodeur découpe souvent ses données.
    z = zlib.compress(bytes(brut))
    d += bloc(b"IDAT", z[:len(z) // 2]) + bloc(b"IDAT", z[len(z) // 2:]) + bloc(b"IEND", b"")
    with open(chemin, "wb") as f:
        f.write(d)


class Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def p(self, nom):
        return os.path.join(self.d, nom)

    def lance(self, *args):
        o = io.StringIO()
        with redirect_stdout(o):
            code = ecart.main(list(args))
        return code, o.getvalue()


class LaLecture(Base):
    def test_les_cinq_filtres(self):
        img = degrade(37, 23)
        for f in range(5):
            ecrit(self.p("f.png"), img, filtre=f)
            l, h, lignes = ecart.lit_png(self.p("f.png"))
            self.assertEqual((l, h), (37, 23))
            self.assertEqual(lignes, [bytes(x) for x in img], "filtre %d" % f)

    def test_filtres_melanges_et_idat_decoupe(self):
        img = degrade(64, 40)
        ecrit(self.p("m.png"), img)
        self.assertEqual(ecart.lit_png(self.p("m.png"))[2], [bytes(x) for x in img])

    def test_rvba_gris_gris_alpha_palette(self):
        rvb = degrade(9, 6)
        rvba = [bytearray(b for x in range(9) for b in (r[3 * x], r[3 * x + 1],
                                                          r[3 * x + 2], 128)) for r in rvb]
        ecrit(self.p("a.png"), rvba, coul=6)
        self.assertEqual(ecart.lit_png(self.p("a.png"))[2], [bytes(x) for x in rvb])
        gris = [bytearray((x * 20 + y) & 255 for x in range(9)) for y in range(6)]
        attendu = [bytes(v for g in r for v in (g, g, g)) for r in gris]
        ecrit(self.p("g.png"), gris, coul=0)
        self.assertEqual(ecart.lit_png(self.p("g.png"))[2], attendu)
        ga = [bytearray(v for g in r for v in (g, 255)) for r in gris]
        ecrit(self.p("ga.png"), ga, coul=4)
        self.assertEqual(ecart.lit_png(self.p("ga.png"))[2], attendu)
        pal = bytes([0, 0, 0, 255, 0, 0, 0, 255, 0])
        idx = [bytearray((x + y) % 3 for x in range(9)) for y in range(6)]
        ecrit(self.p("p.png"), idx, coul=3, palette=pal)
        att = [bytes(v for i in r for v in pal[3 * i:3 * i + 3]) for r in idx]
        self.assertEqual(ecart.lit_png(self.p("p.png"))[2], att)

    @unittest.skipUnless(Image, "Pillow absent : recoupement sauté")
    def test_recoupe_avec_pillow(self):
        img = degrade(120, 70)
        Image.frombytes("RGB", (120, 70), b"".join(bytes(x) for x in img)).save(
            self.p("pil.png"), optimize=True)
        self.assertEqual(b"".join(ecart.lit_png(self.p("pil.png"))[2]),
                         b"".join(bytes(x) for x in img))

    def test_refus_clairs(self):
        with open(self.p("t.txt"), "w") as f:
            f.write("bonjour")
        for chemin, mot in ((self.p("t.txt"), "pas un PNG"), (self.p("rien.png"), "illisible")):
            code, out = self.lance(chemin, chemin)
            self.assertEqual(code, 1)
            self.assertIn(mot, out)
        ecrit(self.p("e.png"), fond(4, 4), entrelace=1)
        self.assertIn("entrelacé", self.lance(self.p("e.png"), self.p("e.png"))[1])
        g16 = [bytearray(8) for _ in range(2)]
        ecrit(self.p("s.png"), g16, coul=0, profondeur=16)
        self.assertIn("16 bits", self.lance(self.p("s.png"), self.p("s.png"))[1])

    def test_ecrit_relu(self):
        img = degrade(11, 5)
        ecart.ecrit_png(self.p("w.png"), 11, 5, [bytes(x) for x in img])
        self.assertEqual(ecart.lit_png(self.p("w.png"))[2], [bytes(x) for x in img])


class LaComparaison(Base):
    def paire(self, avant, apres, l=200, h=120):
        ecrit(self.p("avant.png"), avant)
        ecrit(self.p("apres.png"), apres)
        return ecart.ecart(self.p("avant.png"), self.p("apres.png"), self.p("sortie"))

    def test_identiques_rien_ecrit(self):
        r = self.paire(fond(200, 120), fond(200, 120))
        self.assertTrue(r["identiques"])
        self.assertEqual(r["zones"], [])
        self.assertFalse(os.path.exists(self.p("sortie")))

    def test_une_zone_exacte(self):
        b = fond(200, 120)
        peint(b, 50, 20, 69, 29, (10, 20, 30))
        r = self.paire(fond(200, 120), b)
        self.assertEqual(r["pixels"], 200)
        self.assertEqual(r["zones"], [{"x": 50, "y": 20, "largeur": 20, "hauteur": 10,
                                       "pixels": 200}])

    def test_deux_zones_eloignees_la_plus_grande_d_abord(self):
        b = fond(400, 300)
        peint(b, 10, 10, 14, 14, (0, 0, 0))
        peint(b, 300, 200, 339, 239, (0, 0, 0))
        r = self.paire(fond(400, 300), b)
        self.assertEqual(len(r["zones"]), 2)
        self.assertEqual((r["zones"][0]["x"], r["zones"][0]["pixels"]), (300, 1600))
        self.assertEqual((r["zones"][1]["x"], r["zones"][1]["pixels"]), (10, 25))

    def test_changements_voisins_une_seule_zone(self):
        b = fond(200, 120)
        peint(b, 20, 20, 24, 24, (0, 0, 0))
        peint(b, 40, 22, 44, 26, (0, 0, 0))   # à moins de deux tuiles
        r = self.paire(fond(200, 120), b)
        self.assertEqual(len(r["zones"]), 1)
        self.assertEqual((r["zones"][0]["x"], r["zones"][0]["largeur"]), (20, 25))

    def test_tolerance(self):
        b = fond(100, 50)
        peint(b, 0, 0, 99, 49, (245, 255, 250))     # 5 sur 255 : du lissage
        self.assertTrue(self.paire(fond(100, 50), b)["identiques"])
        r = ecart.ecart(self.p("avant.png"), self.p("apres.png"), self.p("s0"), tolerance=0)
        self.assertEqual(r["pixels"], 5000)

    def test_tolerance_a_la_limite_sur_chaque_canal(self):
        for canal in range(3):
            b = fond(30, 10)
            px = [250, 250, 250]
            px[canal] = 250 - ecart.TOLERANCE        # pile la tolérance : ignoré
            peint(b, 0, 0, 9, 9, tuple(px))
            px[canal] = 250 - ecart.TOLERANCE - 1    # un cran de plus : compté
            peint(b, 20, 0, 29, 9, tuple(px))
            r = self.paire(fond(30, 10), b)
            self.assertEqual(r["pixels"], 100, "canal %d" % canal)
            self.assertEqual(r["zones"][0]["x"], 20)

    def test_tailles_differentes(self):
        a, b = fond(100, 60), fond(100, 80)
        r = self.paire(a, b)
        self.assertFalse(r["meme_taille"])
        self.assertFalse(r["identiques"])
        self.assertEqual(r["compare"], {"largeur": 100, "hauteur": 60})
        code, out = self.lance(self.p("avant.png"), self.p("apres.png"),
                               "--sortie", self.p("s"))
        self.assertIn("tailles différentes", out)


class LesImages(Base):
    def test_zone_avant_apres_et_plan(self):
        a, b = fond(600, 400), fond(600, 400)
        peint(b, 100, 100, 159, 109, (200, 0, 0))   # zone large : l'un sur l'autre
        peint(b, 400, 100, 409, 179, (0, 0, 200))   # zone haute : côte à côte
        ecrit(self.p("a.png"), a)
        ecrit(self.p("b.png"), b)
        r = ecart.ecart(self.p("a.png"), self.p("b.png"), self.p("s"))
        ims = {os.path.basename(i["chemin"]): i for i in r["images"]}
        self.assertEqual(sorted(ims), ["plan.png", "zone-1.png", "zone-2.png"])
        for nom, im in ims.items():
            l, h, _ = ecart.lit_png(im["chemin"])
            self.assertEqual((l, h), (im["largeur"], im["hauteur"]), nom)
            self.assertEqual(im["jetons"], ecart.jetons(l, h))
        haute = [i for i in r["images"] if i["zone"] and r["zones"][i["zone"] - 1]["x"] == 400][0]
        large = [i for i in r["images"] if i["zone"] and r["zones"][i["zone"] - 1]["x"] == 100][0]
        self.assertGreater(haute["largeur"], haute["hauteur"] - 100)   # côte à côte
        self.assertGreater(large["hauteur"], 2 * 10)                   # l'un sur l'autre
        self.assertLessEqual(max(ims["plan.png"]["largeur"], ims["plan.png"]["hauteur"]),
                             ecart.PLAN)

    def test_le_cote_plafonne(self):
        a, b = fond(1200, 900), fond(1200, 900)
        peint(b, 100, 100, 399, 299, (0, 0, 0))
        ecrit(self.p("a.png"), a, filtre=0)
        ecrit(self.p("b.png"), b, filtre=0)
        r = ecart.ecart(self.p("a.png"), self.p("b.png"), self.p("s"), cote=300)
        z = r["images"][0]
        self.assertEqual(z["zone"], 1)
        self.assertLessEqual(max(z["largeur"], z["hauteur"]), 300)
        self.assertEqual((z["largeur"], z["hauteur"]),
                         ecart.taille_de_zone([100, 100, 399, 299, 0], 1200, 900, 300))

    def test_trop_de_changements_pas_de_recadrage(self):
        a, b = fond(1200, 900), fond(1200, 900)
        peint(b, 0, 0, 1199, 899, (0, 0, 0))
        ecrit(self.p("a.png"), a, filtre=0)
        ecrit(self.p("b.png"), b, filtre=0)
        code, out = self.lance(self.p("a.png"), self.p("b.png"), "--sortie", self.p("s"))
        self.assertIn("couvrent trop de la page", out)
        self.assertEqual(os.listdir(self.p("s")), ["plan.png"])

    def test_le_nombre_de_zones_en_image(self):
        a, b = fond(800, 100), fond(800, 100)
        for k in range(5):
            peint(b, 20 + 150 * k, 40, 24 + 150 * k, 44, (0, 0, 0))
        ecrit(self.p("a.png"), a)
        ecrit(self.p("b.png"), b)
        code, out = self.lance(self.p("a.png"), self.p("b.png"), "--sortie", self.p("s"),
                               "--zones", "2")
        self.assertEqual(code, 0)
        self.assertIn("5 zone(s) changent", out)
        self.assertIn("2 zones en image sur 5", out)
        self.assertEqual(sorted(os.listdir(self.p("s"))), ["plan.png", "zone-1.png", "zone-2.png"])


class LaCommande(Base):
    def test_jetons_regle_publiee(self):
        self.assertEqual(ecart.jetons(200, 200), 64)
        self.assertEqual(ecart.jetons(1000, 1000), 1296)
        self.assertEqual(ecart.jetons(1920, 1080), 2691)
        self.assertEqual(ecart.jetons(3840, 2160), 4784)

    def test_texte_et_json(self):
        b = fond(200, 120)
        peint(b, 50, 20, 69, 29, (10, 20, 30))
        ecrit(self.p("a.png"), fond(200, 120))
        ecrit(self.p("b.png"), b)
        code, out = self.lance(self.p("a.png"), self.p("b.png"), "--sortie", self.p("s"))
        self.assertEqual(code, 0)
        self.assertIn("1 zone(s) changent · 200 pixels sur 24 000 (0,83 %)", out)
        self.assertIn("zone 1 : x 50–69, y 20–29 (20×10)", out)
        self.assertIn("auraient coûté", out)
        code, out = self.lance(self.p("a.png"), self.p("b.png"), "--sortie", self.p("s"), "--json")
        r = json.loads(out)
        self.assertEqual(r["pixels"], 200)
        self.assertFalse(r["identiques"])

    def test_sortie_par_defaut_a_cote_de_l_apres(self):
        b = fond(400, 300)
        peint(b, 5, 5, 9, 9, (0, 0, 0))
        ecrit(self.p("a.png"), fond(400, 300))
        ecrit(self.p("rendu.png"), b)
        r = ecart.ecart(self.p("a.png"), self.p("rendu.png"))
        self.assertEqual(r["sortie"], self.p("rendu") + "-ecart")
        self.assertTrue(os.path.isfile(os.path.join(r["sortie"], "zone-1.png")))

    def test_usage(self):
        self.assertEqual(self.lance("seul.png")[0], 1)
        self.assertEqual(self.lance("a.png", "b.png", "--tolerance", "x")[0], 1)
        self.assertEqual(self.lance("a.png", "b.png", "--tolerance", "300")[0], 1)
        self.assertEqual(self.lance("a.png", "b.png", "--inconnue")[0], 1)
        code, out = self.lance("--aide")
        self.assertEqual(code, 0)
        self.assertIn("harnais ecart", out)

    def test_branche_dans_le_paquet(self):
        import main
        self.assertEqual(main.TABLE["ecart"], ("ecart", "main", "code"))
        self.assertIn("ecart", main.AIDE)


if __name__ == "__main__":
    unittest.main()
