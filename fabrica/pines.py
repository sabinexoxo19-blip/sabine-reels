"""Fabrique les épingles Pinterest et les fichiers CSV d'import en bloc
(Pinterest → Créer → Créer des épingles en bloc).

Par défaut (lot « livre ouvert », décembre 2026) : une épingle par Reel « livre ouvert » (r001 à r101),
tirée de sa miniature (livre ouvert, vérité surlignée), recadrée en 2:3 dans pines/L001.jpg…,
et les fichiers pinterest_livre_mois1.csv, pinterest_livre_mois2.csv…

Usage :  python3 pines.py --base https://utilisateur.github.io/depot [--inicio 2026-12-29] [--prueba]
         --prueba : 3 épingles seulement, dans pinterest_livre_prueba.csv
         --ancien : l'ancien lot (120 épingles dessinées, pines/0001.jpg…, pinterest_mois*.csv)
"""
import argparse
import csv
import os
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from multiprocessing import Pool
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from frases import FRASES          # noqa: E402

RAIZ = os.path.dirname(AQUI)
DOSSIER = os.path.join(RAIZ, "pines")
LIEN = "https://www.amazon.fr/dp/B0H8PYJKFB"
LIVRE = "« 101 vérités que ton hypersensibilité essaie de te dire » de Sabine Mercier"
PARIS = ZoneInfo("Europe/Paris")
HEURES = [(12, 15), (20, 45)]       # heure de Paris ; le passage à l'heure d'hiver est calculé
PAR_CSV = 56                        # 28 jours par fichier (Pinterest programme 30 jours à l’avance au maximum)

# (tableau, préfixe du titre, mots-clés)
TABLEAUX = {
    "hyper": ("Hypersensibilité : citations et conseils", "Hypersensibilité",
              "hypersensibilité, hypersensible, haute sensibilité, citation hypersensibilité"),
    "anxiete": ("Anxiété et émotions", "Anxiété",
                "anxiété, gestion des émotions, stress, apaiser son anxiété"),
    "quotidien": ("Hypersensible au quotidien", "Hypersensible",
                  "hypersensible, fatigue émotionnelle, besoin de calme, introverti"),
    "citations": ("Citations bienveillance et développement personnel", "Citation",
                  "citation développement personnel, citations bienveillance, phrase inspirante"),
}
MOTS_ANXIETE = re.compile(r"anxi|angoiss|stress|panique|crise|alarme|inqui|peur|pire", re.I)
MOTS_QUOTIDIEN = re.compile(r"soirée|bruit|lampe|café|néon|fatigu|épuis|solitude|repos|lumi|nuit|soir", re.I)


def sans_emoji(t):
    t = "".join(c for c in t if unicodedata.category(c) not in ("So", "Sk", "Cs", "Mn") or c in "’«»")
    t = t.replace("️", "")
    return re.sub(r"\s+", " ", t).strip()


def propre(t):
    return re.sub(r"\s+", " ", t.replace("*", "").replace("\n", " ")).strip()


def tableau(i, f):
    txt = f["hook"] + " " + " ".join(f["texto"])
    if MOTS_ANXIETE.search(f["hook"]):
        return "anxiete"
    if MOTS_QUOTIDIEN.search(f["hook"]):
        return "quotidien"
    if MOTS_ANXIETE.search(txt) and i % 2:
        return "anxiete"
    return ["hyper", "citations"][i % 2]


def titre(f, cle):
    h = propre(f["hook"]).rstrip(".")
    k = next((j for j, c in enumerate(h) if c.isalpha()), 0)
    if not h[k:].startswith(("J’", "J'", "« ")) and not h[k:k + 2].isupper():
        h = h[:k] + h[k].lower() + h[k + 1:]
    t = f"{TABLEAUX[cle][1]} : {h}".replace("'", "’")
    return t if len(t) <= 100 else t[:97].rsplit(" ", 1)[0] + "…"


def description(f):
    d = (f"{propre(f['hook'])} {sans_emoji(f['leyenda'])} "
         f"Une vérité du livre {LIVRE}, pour celles et ceux qu’on a toujours trouvés « trop ». "
         f"Enregistre-la pour les jours où tu en as besoin.")
    return d.replace("'", "’")[:500]


def tache(i):
    from pin import generar_pin
    f = FRASES[i]
    generar_pin(f["hook"], sans_emoji(f["leyenda"]), os.path.join(DOSSIER, f"{i + 1:04d}.jpg"),
                numero=f["n"], seed=2000 + i)
    return i


def date_utc(jour, h, m):
    local = datetime(jour.year, jour.month, jour.day, h, m, tzinfo=PARIS)
    return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--inicio", default="")
    ap.add_argument("--prueba", action="store_true")
    ap.add_argument("--ancien", action="store_true")
    a = ap.parse_args()
    if not a.ancien:
        return livre_ouvert(a)
    debut = date.fromisoformat(a.inicio) if a.inicio else date.today() + timedelta(days=1)

    os.makedirs(DOSSIER, exist_ok=True)
    indices = list(range(3)) if a.prueba else list(range(len(FRASES)))
    a_faire = [i for i in indices if a.prueba or not os.path.exists(os.path.join(DOSSIER, f"{i + 1:04d}.jpg"))]
    with Pool(os.cpu_count() or 2) as p:
        for i in p.imap_unordered(tache, a_faire):
            print(f"épingle {i + 1:04d}", flush=True)

    lignes = []
    for n, i in enumerate(indices):
        f = FRASES[i]
        cle = tableau(i, f)
        jour = debut + timedelta(days=n // len(HEURES))
        h, m = HEURES[n % len(HEURES)]
        lignes.append({
            "Title": titre(f, cle),
            "Media URL": f"{a.base.rstrip('/')}/pines/{i + 1:04d}.jpg",
            "Pinterest board": TABLEAUX[cle][0],
            "Thumbnail": "",
            "Description": description(f),
            "Link": f"{LIEN}/ref=pin_{i + 1:04d}",       # un lien différent par épingle
            "Publish date": date_utc(jour, h, m),
            "Keywords": TABLEAUX[cle][2],
        })

    essai = os.path.join(RAIZ, "pinterest_prueba.csv")
    if not a.prueba and os.path.exists(essai):          # épingles déjà importées avec l’essai : pas de doublon
        with open(essai, encoding="utf-8") as fh:
            deja = {r["Link"] for r in csv.DictReader(fh)}
        lignes = [l for l in lignes if l["Link"] not in deja]
        print(f"{len(deja)} épingles de l’essai déjà importées : retirées des fichiers du mois.")

    groupes = [lignes] if a.prueba else [lignes[k:k + PAR_CSV] for k in range(0, len(lignes), PAR_CSV)]
    for g_i, groupe in enumerate(groupes, start=1):
        nom = "pinterest_prueba.csv" if a.prueba else f"pinterest_mois{g_i}.csv"
        with open(os.path.join(RAIZ, nom), "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(groupe[0].keys()))
            w.writeheader()
            w.writerows(groupe)
        print(nom, len(groupe), "épingles, du", groupe[0]["Publish date"], "au", groupe[-1]["Publish date"], "(UTC)")


# ---------- lot « livre ouvert » ----------

def ecrire_csv(nom, lignes):
    with open(os.path.join(RAIZ, nom), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(lignes[0].keys()))
        w.writeheader()
        w.writerows(lignes)
    print(nom, len(lignes), "épingles, du", lignes[0]["Publish date"], "au", lignes[-1]["Publish date"], "(UTC)")


def epingle_livre(miniature, destino):
    """Miniature 1080×1920 du Reel → épingle 1000×1500 (2:3), centrée sur la page du livre."""
    from PIL import Image
    im = Image.open(miniature).convert("RGB")
    w, h = im.size
    hauteur = round(w * 3 / 2)
    haut = max(0, (h - hauteur) // 2)
    im.crop((0, haut, w, haut + hauteur)).resize((1000, 1500), Image.LANCZOS).save(
        destino, "JPEG", quality=88, optimize=True)


def blocs(leyenda):
    return [b.strip() for b in leyenda.split("\n\n") if b.strip()]


def tableau_livre(n, texte):
    if MOTS_ANXIETE.search(texte):
        return "anxiete"
    if MOTS_QUOTIDIEN.search(texte):
        return "quotidien"
    return ["hyper", "citations"][n % 2]


def titre_livre(accroche, cle):
    h = sans_emoji(accroche)
    phrase = re.split(r"(?<=[.!?])\s", h, maxsplit=1)[0].rstrip(".")
    t = f"{TABLEAUX[cle][1]} : {phrase}".replace("'", "’")
    return t if len(t) <= 100 else t[:97].rsplit(" ", 1)[0] + "…"


def description_livre(post):
    b = blocs(post["leyenda"])
    corps = " ".join(sans_emoji(x) for x in b[:2]).replace("'", "’")
    sante = " Ce livre ne remplace pas l’accompagnement d’un professionnel de santé." \
        if "professionnel de santé" in post["leyenda"] else ""
    d = (f"{corps} Vérité {post['verite']} du livre {LIVRE}, pour celles et ceux qu’on a toujours "
         f"trouvés « trop ». Enregistre-la pour les jours où tu en as besoin.{sante} "
         f"Image créée par IA, page réelle du livre.")
    d = d.replace("'", "’")
    if len(d) > 500:            # on raccourcit le corps, jamais les mentions de la fin
        fin = d[len(corps):]
        d = corps[:500 - len(fin) - 1].rsplit(" ", 1)[0] + "…" + fin
    return d


def livre_ouvert(a):
    import json
    with open(os.path.join(RAIZ, "cola_livre.json"), encoding="utf-8") as fh:
        posts = [p for p in json.load(fh) if p["archivo"].startswith("r")]
    if a.prueba:
        posts = posts[:3]
    debut = date.fromisoformat(a.inicio) if a.inicio else date.today() + timedelta(days=1)
    os.makedirs(DOSSIER, exist_ok=True)

    lignes = []
    for n, post in enumerate(posts):
        num = post["archivo"][1:4]                               # r001.mp4 -> 001
        miniature = os.path.join(RAIZ, "miniatures", f"r{num}.jpg")
        image = os.path.join(DOSSIER, f"L{num}.jpg")
        if not os.path.exists(image):
            epingle_livre(miniature, image)
        accroche = blocs(post["leyenda"])[0]
        cle = tableau_livre(n, accroche)
        jour = debut + timedelta(days=n // len(HEURES))
        h, m = HEURES[n % len(HEURES)]
        lignes.append({
            "Title": titre_livre(accroche, cle),
            "Media URL": f"{a.base.rstrip('/')}/pines/L{num}.jpg",
            "Pinterest board": TABLEAUX[cle][0],
            "Thumbnail": "",
            "Description": description_livre(post),
            "Link": f"{LIEN}/ref=pinl_{num}",                  # un lien différent par épingle, et des anciennes
            "Publish date": date_utc(jour, h, m),
            "Keywords": TABLEAUX[cle][2],
        })

    if a.prueba:
        ecrire_csv("pinterest_livre_prueba.csv", lignes)
        return
    essai = os.path.join(RAIZ, "pinterest_livre_prueba.csv")
    if os.path.exists(essai):
        with open(essai, encoding="utf-8") as fh:
            deja = {r["Link"] for r in csv.DictReader(fh)}
        lignes = [l for l in lignes if l["Link"] not in deja]
    for g_i, k in enumerate(range(0, len(lignes), PAR_CSV), start=1):
        ecrire_csv(f"pinterest_livre_mois{g_i}.csv", lignes[k:k + PAR_CSV])


if __name__ == "__main__":
    main()
