"""
Export des données de la carte des coproductions vers des fichiers JSON statiques (GitHub Pages).

Le script ne fait que LIRE BigQuery (tmdb_complet.t_films, tmdb_complet.films_details, tmdb.pays_noms) :
il ne crée ni ne modifie aucune table. Tous les calculs sont faits ici, en Python.

Fichiers créés dans docs/data/ :
  - meta.json          : source, date, périmètre, règles, totaux de contrôle
  - pays.json          : pour chaque année et chaque pays, les compteurs (films distincts)
  - flux.json          : pour chaque année, les couples pays producteur -> pays d'origine
  - films/<année>.json : la liste des films concernés par au moins un lien, avec leurs pays

Prérequis :
  pip install google-cloud-bigquery
  gcloud auth application-default login

Lancement, depuis la racine du dépôt :
  python export_carte.py

MÉTHODE (détaillée dans docs/index.html, rubrique « Méthode et limites ») :
  Périmètre : longs métrages (IMDb « movie », au moins 60 min) sortis de 2000 à 2025, au moins 10 votes IMDb.
  Pays d'origine d'un film : les pays d'origine TMDB (repris d'IMDb), nettoyés, et
    limités à ceux qui sont aussi pays de production quand il y en a (on écarte ainsi les pays de tournage :
    Source Code est américain, pas canadien) ; sans pays d'origine, l'unique pays de production ;
    sinon le film est « indéterminé » et écarté.
  Comptage entier : un film franco-belge est un film français ET un film belge (comme une copublication
    scientifique compte pour chacun des pays de ses auteurs). On ne choisit jamais un pays « principal ».
  Producteur : pays d'une société de production du film (pays de production TMDB).
  Lien Y -> X : film d'origine X dont Y est pays de production, Y différent de X.
    - « coproducteurs étrangers des films de X » : tous les liens Y -> X ;
    - « films étrangers coproduits par Y » : seulement les films dont Y n'est PAS pays d'origine.
  Nettoyage : codes inconnus écartés ; codes de langue pris pour des pays écartés (même règle que
    scripts/pays.sql du projet) ; Irlande du Nord (XI) comptée avec le Royaume-Uni ; États disparus
    (Yougoslavie, Serbie-et-Monténégro…) gardés tels quels.
  Tous les compteurs sont des nombres de FILMS DISTINCTS.

This product uses the TMDB API but is not endorsed or certified by TMDB.
Information courtesy of IMDb (https://www.imdb.com). Used with permission.
"""

import json
from collections import defaultdict
from datetime import date
from pathlib import Path

from google.cloud import bigquery

PROJET = "arthur-data-bootcamp"
SORTIE = Path("docs/data")
VOTES_IMDB_MIN = 10

# Codes de pays valides mais égaux au code de langue du film, presque jamais justes (voir scripts/pays.sql)
SUSPECTS = ["KM", "MY", "NE", "AS", "BO", "AM", "PS", "GU", "LB", "GA", "LA", "GN", "BM", "CY", "ST", "SM",
            "BA", "SA", "DZ", "CR", "SN", "BI", "UG", "SG", "SS", "SC", "CA", "TW", "TN", "LI", "AR", "IE", "SD"]

REQUETE = f"""
WITH v AS (SELECT ARRAY_AGG(code) codes FROM `{PROJET}.tmdb.pays_noms`)
SELECT t.film_id, t.titre, t.titre_original, t.annee, t.votes_imdb, t.note_imdb,
  ARRAY(SELECT IF(c = 'XI', 'GB', c) x FROM UNNEST(d.pays_origine) c WITH OFFSET k
        WHERE c IN UNNEST(v.codes)
          AND NOT (LOWER(c) = IFNULL(t.langue_originale, '') AND c IN UNNEST(@suspects))
        GROUP BY x ORDER BY MIN(k)) AS origine,
  ARRAY(SELECT IF(c = 'XI', 'GB', c) x FROM UNNEST(d.pays_production) c WITH OFFSET k
        WHERE c IN UNNEST(v.codes)
        GROUP BY x ORDER BY MIN(k)) AS production
FROM `{PROJET}.tmdb_complet.t_films` t
JOIN `{PROJET}.tmdb_complet.films_details` d ON d.id = t.film_id
CROSS JOIN v
WHERE t.long_metrage AND t.votes_imdb >= {VOTES_IMDB_MIN}
"""


def pays_d_origine(origine, production):
    """Pays d'origine retenus : origine ∩ production si non vide, sinon origine, sinon l'unique pays de production."""
    commun = [x for x in origine if x in production]
    if commun:
        return commun
    if origine:
        return list(origine)
    if len(production) == 1:
        return list(production)
    return []


def main():
    client = bigquery.Client(project=PROJET)
    cfg = bigquery.QueryJobConfig(query_parameters=[bigquery.ArrayQueryParameter("suspects", "STRING", SUSPECTS)])
    lignes = client.query(REQUETE, job_config=cfg).result()

    # compteurs[année][pays] = [films d'origine, dont production connue, dont avec coproducteur étranger,
    #                           films étrangers coproduits par ce pays]
    compteurs = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    # liens[année][(producteur, origine)] = [films, dont films où le producteur est aussi pays d'origine]
    liens = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    films = defaultdict(list)
    perimetre = indetermines = binationaux = 0

    for r in lignes:
        perimetre += 1
        prod = list(r.production)
        orig = pays_d_origine(list(r.origine), prod)
        if not orig:
            indetermines += 1
            continue
        an = r.annee
        binationaux += len(orig) >= 2
        for x in orig:
            c = compteurs[an][x]
            c[0] += 1
            c[1] += bool(prod)
            c[2] += any(y != x for y in prod)
        for y in prod:
            if y not in orig:
                compteurs[an][y][3] += 1
        a_un_lien = False
        for x in orig:
            for y in prod:
                if y != x:
                    l = liens[an][(y, x)]
                    l[0] += 1
                    l[1] += y in orig
                    a_un_lien = True
        if a_un_lien:
            titre = r.titre or r.titre_original
            films[an].append([r.film_id, titre, orig, prod, r.votes_imdb])

    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / "films").mkdir(exist_ok=True)
    annees = sorted(compteurs)
    pays_json = {str(an): {p: v for p, v in sorted(compteurs[an].items())} for an in annees}
    flux_json = {str(an): sorted([[y, x, n, nb] for (y, x), (n, nb) in liens[an].items()], key=lambda f: -f[2])
                 for an in annees}
    nb_films_liste = 0
    for an in annees:
        liste = sorted(films[an], key=lambda f: -(f[4] or 0))
        nb_films_liste += len(liste)
        with open(SORTIE / "films" / f"{an}.json", "w", encoding="utf-8") as f:
            json.dump(liste, f, ensure_ascii=False, separators=(",", ":"))

    # Totaux de contrôle, à comparer avec BigQuery
    controle = {
        "perimetre": perimetre,
        "indetermines": indetermines,
        "films_rattaches": perimetre - indetermines,
        "films_binationaux_ou_plus": binationaux,
        "liens": sum(l[0] for a in liens.values() for l in a.values()),
        "films_avec_au_moins_un_lien": nb_films_liste,
        "somme_ponderee_liens": sum(l[0] * (ord(y[0]) * 1009 + ord(y[1]) * 101 + ord(x[0]) * 11 + ord(x[1]))
                                    for a in liens.values() for (y, x), l in a.items()),
    }
    meta = {
        "source": f"{PROJET}.tmdb_complet",
        "export": date.today().isoformat(),
        "perimetre": f"longs métrages sortis de 2000 à 2025, au moins {VOTES_IMDB_MIN} votes IMDb",
        "comptage": "entier (un film binational compte pour chacun de ses pays d'origine)",
        "controle": controle,
    }
    for nom, contenu in (("meta.json", meta), ("pays.json", pays_json), ("flux.json", flux_json)):
        with open(SORTIE / nom, "w", encoding="utf-8") as f:
            json.dump(contenu, f, ensure_ascii=False, separators=(",", ":"))

    print(f"Périmètre : {perimetre} films ; {indetermines} indéterminés ; {binationaux} à plusieurs pays d'origine")
    print(f"Liens producteur -> origine : {controle['liens']} ; films listés : {nb_films_liste}")
    print(f"Somme de contrôle : {controle['somme_ponderee_liens']}")
    print(f"→ {SORTIE}/ : meta.json, pays.json, flux.json, films/ ({len(annees)} années)")


if __name__ == "__main__":
    main()
