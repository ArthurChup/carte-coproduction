-- =====================================================================================
-- Part des films réalisés ou coréalisés par au moins une femme (page docs/premiers-roles/)
-- Créé le 02/12/2026. Lit tmdb_complet et les tables de travail du dataset tmdb, n'écrit rien dans tmdb_complet.
--
-- Prérequis (projet Data Films, scripts/realisateurs.sql) :
--   tmdb.realisateurs_rang  : réalisateurs de chaque long métrage selon IMDb (title.crew)
--   tmdb.realisateurs_genre : genre de chaque réalisateur, Wikidata puis TMDB puis IMDb
--
-- Méthode :
--   1. Genre de chaque réalisateur : celui de tmdb.realisateurs_genre ; à défaut, celui déduit du prénom
--      (même dictionnaire que pour les premiers rôles : au moins 10 personnes TMDB portant ce prénom,
--      95 % du même genre ; précision testée 99,5 %).
--   2. Un film compte comme « au moins une réalisatrice » dès qu'un de ses réalisateurs est une femme,
--      et comme « aucune réalisatrice » seulement si le genre de TOUS ses réalisateurs est connu.
--      Sinon, genre inconnu : le film est exclu du calcul.
--   Résultat (longs métrages 2000-2025, >= 10 votes IMDb) : 17,4 % d'au moins une réalisatrice, 11,7 % inconnus.
-- =====================================================================================

-- 1) Une ligne par long métrage ayant au moins un réalisateur IMDb (table de travail)
CREATE OR REPLACE TABLE `arthur-data-bootcamp.tmdb.t_genre_realisation` AS
WITH p AS (
  SELECT genre, LOWER(`arthur-data-bootcamp.tmdb.normaliser`(SPLIT(TRIM(nom), ' ')[SAFE_OFFSET(0)])) AS prenom
  FROM `arthur-data-bootcamp.tmdb_complet.personnes`),
dico AS (
  SELECT prenom, IF(COUNTIF(genre = 'Femme') / COUNT(*) >= 0.95, 'Femme', 'Homme') AS g_prenom
  FROM p WHERE genre IN ('Homme', 'Femme') AND LENGTH(prenom) >= 2
  GROUP BY prenom
  HAVING COUNT(*) >= 10 AND (COUNTIF(genre = 'Femme') / COUNT(*) >= 0.95 OR COUNTIF(genre = 'Femme') / COUNT(*) <= 0.05)),
r AS (
  SELECT DISTINCT r.film_id, r.realisateur_imdb, r.realisateur, g.genre
  FROM `arthur-data-bootcamp.tmdb.realisateurs_rang` r
  LEFT JOIN `arthur-data-bootcamp.tmdb.realisateurs_genre` g USING (realisateur_imdb)),
c AS (
  SELECT r.*, d.g_prenom,
    COALESCE(r.genre, d.g_prenom) AS genre_complete
  FROM r LEFT JOIN dico d
    ON d.prenom = LOWER(`arthur-data-bootcamp.tmdb.normaliser`(SPLIT(TRIM(r.realisateur), ' ')[SAFE_OFFSET(0)])))
SELECT film_id,
  COUNT(*) AS nb_realisateurs,
  COUNTIF(genre_complete = 'Femme') AS nb_femmes,
  COUNTIF(genre_complete IS NULL) AS nb_genre_inconnu,
  COUNTIF(genre IS NULL AND g_prenom IS NOT NULL) AS nb_completes_par_prenom,
  CASE WHEN LOGICAL_OR(genre_complete = 'Femme') THEN TRUE
       WHEN LOGICAL_AND(genre_complete IS NOT NULL) THEN FALSE END AS au_moins_une_realisatrice,
  STRING_AGG(realisateur, ', ' ORDER BY realisateur) AS realisateurs
FROM c GROUP BY film_id;

-- 2) Extraction pour la page : une ligne par couple pays × genre du film ; la colonne serie contient,
--    pour chaque année, « année,films de genre connu,films avec au moins une réalisatrice,films de genre inconnu ».
--    Même périmètre et mêmes pays / genres que sql/premiers_roles.sql. Lancée par export_realisation.py.
WITH b AS (
  SELECT f.film_id, f.annee, f.pays_origine, g.au_moins_une_realisatrice AS r
  FROM `arthur-data-bootcamp.tmdb_complet.t_films` f
  LEFT JOIN `arthur-data-bootcamp.tmdb.t_genre_realisation` g USING (film_id)
  WHERE f.long_metrage AND f.annee BETWEEN 2000 AND 2025 AND f.votes_imdb >= 10),
pays AS (
  SELECT film_id, TRIM(p) AS pays FROM b, UNNEST(SPLIT(b.pays_origine, ',')) AS p
  WHERE TRIM(p) IN ('États-Unis','France','Royaume-Uni','Allemagne','Espagne','Brésil','Mexique','Inde','Japon',
                    'Corée du Sud','Égypte','Australie','Chine','Russie','Turquie')
  UNION ALL SELECT film_id, 'Tous pays' FROM b),
genres AS (
  SELECT film_id, genre FROM `arthur-data-bootcamp.tmdb_complet.t_films_genres`
  WHERE genre IN ('Drame','Comédie','Documentaire','Thriller','Romance','Horreur','Action','Crime','Familial',
                  'Aventure','Mystère','Science-Fiction','Fantastique','Musique','Histoire','Animation')
  UNION ALL SELECT film_id, 'Tous genres' FROM b),
agg AS (
  SELECT p.pays, gr.genre, b.annee,
    COUNTIF(b.r IS NOT NULL) AS n,
    COUNTIF(b.r) AS f,
    COUNTIF(b.r IS NULL) AS u
  FROM b JOIN pays p USING (film_id) JOIN genres gr USING (film_id)
  GROUP BY 1, 2, 3)
SELECT pays, genre, STRING_AGG(FORMAT('%d,%d,%d,%d', annee, n, f, u), ';' ORDER BY annee) AS serie
FROM agg GROUP BY 1, 2 ORDER BY 1, 2;
