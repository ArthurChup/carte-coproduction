"""
Export des données de la carte des flux de coproduction vers des fichiers JSON statiques,
pour la version en ligne (GitHub Pages) qui n'interroge pas BigQuery.

Crée dans docs/data/ :
  - flux.json          : pour chaque année, les films par pays d'attache et les flux pays -> pays
  - films/<année>.json : pour chaque flux d'une année, les 5 films les plus populaires

Prérequis (les mêmes que pour les autres scripts du projet) :
  pip install google-cloud-bigquery
  gcloud auth application-default login

Lancement, depuis le dossier qui contient docs/ :
  python export_carte.py                  # base complète (tmdb_complet), par défaut
  python export_carte.py --source tmdb    # base tmdb (>= 50 votes), sans pays d'origine

Règle du pays d'attache (identique à la carte dans claude.ai) :
  1. pays d'origine TMDB s'il est unique ;
  2. s'il y en a plusieurs : celui qui correspond à la langue originale, sinon le premier ;
  3. sans pays d'origine : le pays de production qui correspond à la langue originale,
     sinon le seul pays de production ; sinon le film est écarté.
Flux : pays d'attache -> chaque autre pays de production ou d'origine du film.

This product uses the TMDB API but is not endorsed or certified by TMDB.
"""

import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from google.cloud import bigquery

PROJET = "arthur-data-bootcamp"
SOURCE = sys.argv[sys.argv.index("--source") + 1] if "--source" in sys.argv else "tmdb_complet"
SORTIE = Path("docs/data")
FILMS_PAR_FLUX = 5

LANGUES = """SELECT * FROM UNNEST([
  STRUCT('en' AS langue, ['US','GB','CA','AU','IE','NZ','IN','ZA'] AS pays),
  ('fr',['FR','BE','CA','CH','LU']),('es',['ES','MX','AR','CO','CL','PE','UY','VE','CU']),
  ('pt',['BR','PT']),('de',['DE','AT','CH']),('it',['IT','CH']),('ja',['JP']),('ko',['KR']),
  ('zh',['CN','TW','HK','SG']),('cn',['HK','CN']),('hi',['IN']),('ta',['IN','LK']),('te',['IN']),
  ('ml',['IN']),('kn',['IN']),('bn',['IN','BD']),('mr',['IN']),('pa',['IN','PK']),('ur',['PK','IN']),
  ('ru',['RU']),('tr',['TR']),('pl',['PL']),('nl',['NL','BE']),('da',['DK']),('sv',['SE','FI']),
  ('no',['NO']),('nb',['NO']),('th',['TH']),('ar',['EG','LB','SA','AE','MA','TN','JO','SY','IQ','DZ','PS']),
  ('fi',['FI']),('fa',['IR']),('ro',['RO']),('id',['ID']),('he',['IL']),('hu',['HU']),('is',['IS']),
  ('uk',['UA']),('sr',['RS']),('el',['GR']),('cs',['CZ']),('sk',['SK']),('tl',['PH']),('ca',['ES']),
  ('eu',['ES']),('ka',['GE']),('et',['EE']),('lv',['LV']),('lt',['LT']),('bg',['BG']),('hr',['HR']),
  ('sl',['SI']),('vi',['VN']),('ms',['MY']),('km',['KH']),('ga',['IE']),('cy',['GB']),('ky',['KG']),('kk',['KZ'])])"""


def base_sql(source):
    ds = f"{PROJET}.{source}"
    complet = source != "tmdb"
    orig = "ARRAY(SELECT DISTINCT p FROM UNNEST(d.pays_origine) p)" if complet else "ARRAY<STRING>[]"
    jointure = f"JOIN `{PROJET}.tmdb.imdb_title_basics` b ON b.tconst = d.imdb_id" if complet else ""
    filtre = "AND b.titleType = 'movie' AND SAFE_CAST(b.runtimeMinutes AS INT64) >= 60" if complet else ""
    return f"""WITH langues AS ({LANGUES}),
base AS (
  SELECT f.id, f.titre, f.popularite, EXTRACT(YEAR FROM f.date_sortie) annee,
    ARRAY(SELECT DISTINCT p FROM UNNEST(d.pays_production) p) prod,
    {orig} orig,
    IFNULL(l.pays, []) cand
  FROM `{ds}.films` f
  JOIN `{ds}.films_details` d USING(id)
  {jointure}
  LEFT JOIN langues l ON l.langue = f.langue_originale
  WHERE EXTRACT(YEAR FROM f.date_sortie) BETWEEN 2000 AND 2025
  {filtre}
),
attache AS (
  SELECT *,
    COALESCE(
      IF(ARRAY_LENGTH(orig) = 1, orig[OFFSET(0)], NULL),
      (SELECT c FROM UNNEST(cand) c WITH OFFSET o WHERE c IN UNNEST(orig) ORDER BY o LIMIT 1),
      IF(ARRAY_LENGTH(orig) > 1, orig[OFFSET(0)], NULL),
      (SELECT c FROM UNNEST(cand) c WITH OFFSET o WHERE c IN UNNEST(prod) ORDER BY o LIMIT 1),
      IF(ARRAY_LENGTH(prod) = 1, prod[OFFSET(0)], NULL)) a,
    ARRAY_LENGTH(orig) = 0 par_langue,
    ARRAY(SELECT DISTINCT x FROM UNNEST(ARRAY_CONCAT(prod, orig)) x) impliques
  FROM base
)"""


def main():
    client = bigquery.Client(project=PROJET)
    base = base_sql(SOURCE)
    print(f"Source : {PROJET}.{SOURCE}")

    totaux = client.query(f"""{base}
SELECT annee, a, COUNT(*) n,
  COUNTIF(EXISTS(SELECT 1 FROM UNNEST(impliques) x WHERE x != a)) c, COUNTIF(par_langue) l
FROM attache WHERE a IS NOT NULL GROUP BY 1, 2""").result()
    ecartes = client.query(f"{base}\nSELECT annee, COUNTIF(a IS NULL) e FROM attache GROUP BY 1").result()
    flux = client.query(f"""{base}
SELECT annee, a, p, COUNT(*) n,
  ARRAY_AGG(STRUCT(id, titre, ROUND(popularite, 1) AS pop) ORDER BY popularite DESC LIMIT {FILMS_PAR_FLUX}) films
FROM attache, UNNEST(impliques) p
WHERE a IS NOT NULL AND p != a GROUP BY 1, 2, 3""").result()

    annees = defaultdict(lambda: {"att": {}, "flux": [], "ecartes": 0})
    films = defaultdict(dict)
    nb_films = 0
    for r in totaux:
        annees[r.annee]["att"][r.a] = [r.n, r.c, r.l]
        nb_films += r.n
    for r in ecartes:
        annees[r.annee]["ecartes"] = r.e
    nb_flux = 0
    for r in flux:
        annees[r.annee]["flux"].append([r.a, r.p, r.n])
        films[r.annee][r.a + r.p] = [[f["id"], f["titre"], f["pop"]] for f in r.films]
        nb_flux += 1
    for a in annees.values():
        a["flux"].sort(key=lambda f: -f[2])

    (SORTIE / "films").mkdir(parents=True, exist_ok=True)
    meta = {"source": f"{PROJET}.{SOURCE}", "export": date.today().isoformat(),
            "films_rattaches": nb_films, "flux": nb_flux}
    with open(SORTIE / "flux.json", "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "annees": {str(k): v for k, v in sorted(annees.items())}},
                  f, ensure_ascii=False, separators=(",", ":"))
    for an, d in films.items():
        with open(SORTIE / "films" / f"{an}.json", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    print(f"→ {SORTIE}/flux.json : {len(annees)} années, {nb_films} films rattachés, {nb_flux} flux")
    print(f"→ {SORTIE}/films/ : {len(films)} fichiers")


if __name__ == "__main__":
    main()
