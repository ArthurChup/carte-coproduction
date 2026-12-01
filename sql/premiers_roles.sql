-- Données de la page docs/premiers-roles/ : part des films avec une femme en premier rôle,
-- par pays d'origine, genre du film et année (extraction du 01/12/2026).
--
-- Prérequis : la table tmdb.t_genre_premier_role (genre du premier rôle, complété par IMDb
-- puis par le prénom quand TMDB ne le donne pas), créée par scripts/genre_premier_role.sql
-- du projet Data Films.
--
-- Une ligne par couple pays × genre ; la colonne serie contient, pour chaque année,
-- « année,films de genre connu,films avec une femme en premier rôle,films de genre inconnu ».
-- Le fichier JSON intégré à la page est cette sortie mise en forme : { pays: { genre: [[n, f, u], ...] } }.

WITH b AS (
  SELECT f.film_id, f.annee, f.pays_origine, g.genre_premier_role
  FROM `arthur-data-bootcamp.tmdb_complet.t_films` f
  JOIN `arthur-data-bootcamp.tmdb.t_genre_premier_role` g USING (film_id)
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
    COUNTIF(b.genre_premier_role IN ('Homme','Femme')) AS n,
    COUNTIF(b.genre_premier_role = 'Femme') AS f,
    COUNTIF(b.genre_premier_role IS NULL OR b.genre_premier_role NOT IN ('Homme','Femme')) AS u
  FROM b JOIN pays p USING (film_id) JOIN genres gr USING (film_id)
  GROUP BY 1, 2, 3)
SELECT pays, genre, STRING_AGG(FORMAT('%d,%d,%d,%d', annee, n, f, u), ';' ORDER BY annee) AS serie
FROM agg GROUP BY 1, 2 ORDER BY 1, 2;
