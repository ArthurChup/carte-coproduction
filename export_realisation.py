"""
Export de la part des films réalisés ou coréalisés par au moins une femme, pour la page docs/premiers-roles/.

La table de travail `tmdb.t_genre_realisation` est construite par la partie 1 de sql/realisation.sql.
Ce script lance la partie 2 (extraction, lecture seule) et écrit docs/premiers-roles/realisation.json :
  {"meta": {...}, "donnees": {pays: {genre: [[n, f, u], ...]}}}
  une entrée par année de 2000 à 2025, avec
    n = films dont le genre de l'équipe de réalisation est connu,
    f = dont au moins une réalisatrice,
    u = films de genre inconnu (exclus du calcul).
Même structure que les données « premier rôle » déjà intégrées à la page.

Prérequis :
  pip install google-cloud-bigquery
  gcloud auth application-default login

Lancement, depuis la racine du dépôt :
  python export_realisation.py

This product uses the TMDB API but is not endorsed or certified by TMDB.
Information courtesy of IMDb (https://www.imdb.com). Used with permission.
"""

import json
from datetime import date
from pathlib import Path

from google.cloud import bigquery

PROJET = "arthur-data-bootcamp"
AN0, AN1 = 2000, 2025
SQL = Path("sql/realisation.sql")
SORTIE = Path("docs/premiers-roles/realisation.json")

# Totaux attendus au 02/12/2026 (calculés dans BigQuery sur la même requête)
ATTENDU = {"cellules": 6665, "couples": 272, "somme_n": 662467, "somme_f": 105474, "somme_u": 83240,
           "somme_ponderee": 80178820}


def requete_extraction():
    """Partie 2 de sql/realisation.sql : tout ce qui suit le marqueur « -- 2) Extraction »."""
    texte = SQL.read_text(encoding="utf-8")
    debut = texte.index("-- 2) Extraction")
    return texte[debut:]


def main():
    client = bigquery.Client(project=PROJET)
    lignes = list(client.query(requete_extraction()).result())

    donnees, cellules = {}, 0
    tot = {"somme_n": 0, "somme_f": 0, "somme_u": 0, "somme_ponderee": 0}
    for r in lignes:
        annees = [[0, 0, 0] for _ in range(AN0, AN1 + 1)]
        for morceau in r.serie.split(";"):
            a, n, f, u = map(int, morceau.split(","))
            annees[a - AN0] = [n, f, u]
            cellules += 1
            tot["somme_n"] += n; tot["somme_f"] += f; tot["somme_u"] += u
            tot["somme_ponderee"] += (a - 1999) * (n * 7 + f * 3 + u)
        donnees.setdefault(r.pays, {})[r.genre] = annees

    controle = {"cellules": cellules, "couples": len(lignes), **tot}
    print("Contrôle :", controle)
    ecarts = {k: (controle[k], v) for k, v in ATTENDU.items() if controle[k] != v}
    if ecarts:
        print("ATTENTION, écarts avec les totaux du 02/12/2026 (obtenu, attendu) :", ecarts)
        print("Normal si tmdb_complet ou tmdb.t_genre_realisation ont été rechargées depuis ; sinon, ne pas publier.")

    meta = {
        "source": f"{PROJET}.tmdb_complet + tmdb.t_genre_realisation (sql/realisation.sql)",
        "export": date.today().isoformat(),
        "perimetre": "longs métrages sortis de 2000 à 2025, au moins 10 votes IMDb",
        "mesure": "au moins une femme parmi les réalisateurs IMDb ; genre inconnu exclu",
        "controle": controle,
    }
    SORTIE.write_text(json.dumps({"meta": meta, "donnees": donnees}, ensure_ascii=False, separators=(",", ":")),
                      encoding="utf-8")
    t = donnees["Tous pays"]["Tous genres"]
    n, f = sum(c[0] for c in t), sum(c[1] for c in t)
    print(f"Tous pays, tous genres : {100 * f / n:.1f} % de films avec au moins une réalisatrice (attendu 17,4 %)")
    print(f"→ {SORTIE} ({SORTIE.stat().st_size // 1024} Ko)")


if __name__ == "__main__":
    main()
