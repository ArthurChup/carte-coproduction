"""
Export des données de la carte des coproductions vers des fichiers JSON statiques (GitHub Pages).

Les règles sont dans BigQuery, dataset `carte_coproduction` (voir sql/carte_coproduction.sql) :
  - films      : un film par ligne, pays d'origine retenus et pays de production ;
  - liens      : un lien par film, pays producteur -> pays d'origine ;
  - pays_annee : compteurs par pays et par année (films distincts).
Ce script ne fait que LIRE ces tables et les écrire en JSON. Il ne modifie rien dans BigQuery.

Fichiers créés dans docs/data/ :
  - meta.json          : source, date, périmètre, totaux de contrôle
  - pays.json          : {année: {pays: [films d'origine, dont production connue,
                                      dont avec coproducteur étranger, films étrangers coproduits]}}
  - flux.json          : {année: [[producteur, origine, films, dont films binationaux], ...]}
  - films/<année>.json : [[id TMDB, titre, [pays d'origine], [pays de production], votes IMDb], ...]
                         (films ayant au moins un lien, du plus voté au moins voté)

Prérequis :
  pip install google-cloud-bigquery
  gcloud auth application-default login

Lancement, depuis la racine du dépôt :
  1. si tmdb_complet a été rechargée : relancer sql/carte_coproduction.sql dans BigQuery
  2. python export_carte.py

This product uses the TMDB API but is not endorsed or certified by TMDB.
Information courtesy of IMDb (https://www.imdb.com). Used with permission.
"""

import json
from collections import defaultdict
from datetime import date
from pathlib import Path

from google.cloud import bigquery

PROJET = "arthur-data-bootcamp"
DS = f"`{PROJET}.carte_coproduction`"
SORTIE = Path("docs/data")

Q_PAYS = f"""-- pays_annee
SELECT annee, pays, films_origine, films_production_connue, films_avec_coproducteur_etranger, films_etrangers_coproduits
FROM {DS}.pays_annee ORDER BY annee, pays"""

Q_FLUX = f"""-- flux
SELECT annee, producteur, origine, COUNT(*) AS n, COUNTIF(producteur_aussi_origine) AS nb
FROM {DS}.liens GROUP BY 1, 2, 3 ORDER BY annee, n DESC, producteur, origine"""

Q_FILMS = f"""-- films
SELECT f.film_id, f.titre, f.annee, f.origine, f.production, f.votes_imdb
FROM {DS}.films f
WHERE f.film_id IN (SELECT film_id FROM {DS}.liens)
ORDER BY f.annee, f.votes_imdb DESC, f.film_id"""

Q_CONTROLE = f"""-- controle
SELECT
  (SELECT COUNT(*) FROM {DS}.films) AS perimetre,
  (SELECT COUNTIF(ARRAY_LENGTH(origine) = 0) FROM {DS}.films) AS indetermines,
  (SELECT COUNTIF(ARRAY_LENGTH(origine) >= 2) FROM {DS}.films) AS films_binationaux_ou_plus,
  (SELECT COUNT(*) FROM {DS}.liens) AS liens,
  (SELECT COUNT(DISTINCT film_id) FROM {DS}.liens) AS films_avec_au_moins_un_lien"""


def somme_ponderee(flux):
    """Somme de contrôle : chaque lien pondéré par les lettres de ses deux pays (même calcul qu'en SQL)."""
    return sum(n * (ord(y[0]) * 1009 + ord(y[1]) * 101 + ord(x[0]) * 11 + ord(x[1]))
               for liste in flux.values() for y, x, n, _ in liste)


def main():
    client = bigquery.Client(project=PROJET)
    lire = lambda q: list(client.query(q).result())

    pays = defaultdict(dict)
    for r in lire(Q_PAYS):
        pays[str(r.annee)][r.pays] = [r.films_origine, r.films_production_connue,
                                      r.films_avec_coproducteur_etranger, r.films_etrangers_coproduits]
    flux = defaultdict(list)
    for r in lire(Q_FLUX):
        flux[str(r.annee)].append([r.producteur, r.origine, r.n, r.nb])
    films = defaultdict(list)
    for r in lire(Q_FILMS):
        films[str(r.annee)].append([r.film_id, r.titre, list(r.origine), list(r.production), r.votes_imdb])
    c = lire(Q_CONTROLE)[0]

    controle = {k: c[k] for k in ("perimetre", "indetermines", "films_binationaux_ou_plus", "liens",
                                  "films_avec_au_moins_un_lien")}
    controle["films_rattaches"] = controle["perimetre"] - controle["indetermines"]
    controle["somme_ponderee_liens"] = somme_ponderee(flux)
    # Vérifications de cohérence entre les fichiers et BigQuery
    assert sum(r[2] for l in flux.values() for r in l) == controle["liens"], "liens : écart avec BigQuery"
    assert sum(len(l) for l in films.values()) == controle["films_avec_au_moins_un_lien"], "films : écart"

    meta = {
        "source": f"{PROJET}.carte_coproduction (à partir de tmdb_complet)",
        "export": date.today().isoformat(),
        "perimetre": "longs métrages sortis de 2000 à 2025, au moins 10 votes IMDb",
        "comptage": "entier (un film binational compte pour chacun de ses pays d'origine)",
        "controle": controle,
    }
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / "films").mkdir(exist_ok=True)
    for vieux in (SORTIE / "films").glob("*.json"):
        vieux.unlink()
    ecrire = lambda chemin, contenu: chemin.write_text(json.dumps(contenu, ensure_ascii=False, separators=(",", ":")),
                                                       encoding="utf-8")
    ecrire(SORTIE / "meta.json", meta)
    ecrire(SORTIE / "pays.json", dict(sorted(pays.items())))
    ecrire(SORTIE / "flux.json", dict(sorted(flux.items())))
    for an, liste in films.items():
        ecrire(SORTIE / "films" / f"{an}.json", liste)

    print(f"Périmètre : {controle['perimetre']} films ; {controle['indetermines']} indéterminés ; "
          f"{controle['films_binationaux_ou_plus']} à plusieurs pays d'origine")
    print(f"Liens : {controle['liens']} ; films listés : {controle['films_avec_au_moins_un_lien']}")
    print(f"Somme de contrôle : {controle['somme_ponderee_liens']} (attendu au 01/12/2026 : 4976499718)")
    print(f"→ {SORTIE}/ : meta.json, pays.json, flux.json, films/ ({len(films)} années)")


if __name__ == "__main__":
    main()
