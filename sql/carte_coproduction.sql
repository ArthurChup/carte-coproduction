-- =====================================================================================
-- Carte des coproductions de films : tables de référence (dataset carte_coproduction)
-- Créé le 01/12/2026. Lit tmdb_complet et tmdb.pays_noms, n'y écrit rien.
-- À relancer en entier après un rechargement de tmdb_complet, puis lancer export_carte.py.
--
-- Méthode :
--   Périmètre : longs métrages (IMDb « movie », au moins 60 min) sortis de 2000 à 2025, >= 10 votes IMDb.
--   Pays d'origine : pays d'origine TMDB nettoyés, limités à ceux qui sont aussi pays de production
--     (écarte les pays de tournage) ; sans pays d'origine, l'unique pays de production ; sinon indéterminé.
--   Comptage entier : un film à plusieurs pays d'origine compte pour chacun d'eux.
--   Lien Y -> X : Y pays de production d'un film d'origine X, Y différent de X.
--   Nettoyage : codes inconnus écartés, codes de langue pris pour des pays écartés (règle de scripts/pays.sql),
--     Irlande du Nord (XI) comptée avec le Royaume-Uni, États disparus gardés tels quels.
-- =====================================================================================

CREATE SCHEMA IF NOT EXISTS `arthur-data-bootcamp.carte_coproduction`
  OPTIONS (location = 'EU', description = "Carte des coproductions de films (projet perso, à partir de tmdb_complet). Tables de référence de la page GitHub carte-coproduction.");

-- 1) Un film par ligne, avec ses pays d'origine retenus et ses pays de production
CREATE OR REPLACE TABLE `arthur-data-bootcamp.carte_coproduction.films`
CLUSTER BY annee AS
WITH v AS (SELECT ARRAY_AGG(code) AS codes FROM `arthur-data-bootcamp.tmdb.pays_noms`),
f AS (
  SELECT t.film_id, COALESCE(t.titre, t.titre_original) AS titre, t.titre_original, t.annee,
    t.langue_originale, t.votes_imdb, t.note_imdb,
    ARRAY(SELECT IF(c = 'XI', 'GB', c) x FROM UNNEST(d.pays_origine) c WITH OFFSET k
          WHERE c IN UNNEST(v.codes)
            AND NOT (LOWER(c) = IFNULL(t.langue_originale, '') AND c IN UNNEST(["KM", "MY", "NE", "AS", "BO", "AM", "PS", "GU", "LB", "GA", "LA", "GN", "BM", "CY", "ST", "SM", "BA", "SA", "DZ", "CR", "SN", "BI", "UG", "SG", "SS", "SC", "CA", "TW", "TN", "LI", "AR", "IE", "SD"]))
          GROUP BY x ORDER BY MIN(k)) AS origine_tmdb,
    ARRAY(SELECT IF(c = 'XI', 'GB', c) x FROM UNNEST(d.pays_production) c WITH OFFSET k
          WHERE c IN UNNEST(v.codes)
          GROUP BY x ORDER BY MIN(k)) AS production
  FROM `arthur-data-bootcamp.tmdb_complet.t_films` t
  JOIN `arthur-data-bootcamp.tmdb_complet.films_details` d ON d.id = t.film_id
  CROSS JOIN v
  WHERE t.long_metrage AND t.votes_imdb >= 10),
g AS (
  SELECT *, ARRAY(SELECT x FROM UNNEST(origine_tmdb) x WITH OFFSET k WHERE x IN UNNEST(production) ORDER BY k) AS commun
  FROM f)
SELECT film_id, titre, titre_original, annee, langue_originale, votes_imdb, note_imdb,
  CASE WHEN ARRAY_LENGTH(commun) > 0 THEN commun
       WHEN ARRAY_LENGTH(origine_tmdb) > 0 THEN origine_tmdb
       WHEN ARRAY_LENGTH(production) = 1 THEN production
       ELSE [] END AS origine,
  production,
  origine_tmdb,
  CASE WHEN ARRAY_LENGTH(commun) > 0 THEN 'origine ∩ production'
       WHEN ARRAY_LENGTH(origine_tmdb) > 0 THEN 'origine seule'
       WHEN ARRAY_LENGTH(production) = 1 THEN 'production unique'
       ELSE 'indéterminé' END AS regle_origine
FROM g;

-- 2) Un lien par film, pays producteur et pays d'origine (Y -> X, Y différent de X)
CREATE OR REPLACE TABLE `arthur-data-bootcamp.carte_coproduction.liens`
CLUSTER BY annee, producteur AS
SELECT f.film_id, f.annee, y AS producteur, x AS origine,
  y IN UNNEST(f.origine) AS producteur_aussi_origine   -- vrai pour un film binational : pas un « film étranger » pour Y
FROM `arthur-data-bootcamp.carte_coproduction.films` f, UNNEST(f.origine) x, UNNEST(f.production) y
WHERE y != x;

-- 3) Compteurs par pays et par année (films distincts)
CREATE OR REPLACE TABLE `arthur-data-bootcamp.carte_coproduction.pays_annee`
CLUSTER BY annee AS
WITH o AS (
  SELECT f.annee, x AS pays, COUNT(*) AS films_origine,
    COUNTIF(ARRAY_LENGTH(f.production) > 0) AS films_production_connue,
    COUNTIF(EXISTS(SELECT 1 FROM UNNEST(f.production) y WHERE y != x)) AS films_avec_coproducteur_etranger
  FROM `arthur-data-bootcamp.carte_coproduction.films` f, UNNEST(f.origine) x
  GROUP BY 1, 2),
e AS (
  SELECT f.annee, y AS pays, COUNT(*) AS films_etrangers_coproduits
  FROM `arthur-data-bootcamp.carte_coproduction.films` f, UNNEST(f.production) y
  WHERE ARRAY_LENGTH(f.origine) > 0 AND y NOT IN UNNEST(f.origine)
  GROUP BY 1, 2)
SELECT annee, pays, n.nom AS pays_nom,
  IFNULL(films_origine, 0) AS films_origine,
  IFNULL(films_production_connue, 0) AS films_production_connue,
  IFNULL(films_avec_coproducteur_etranger, 0) AS films_avec_coproducteur_etranger,
  IFNULL(films_etrangers_coproduits, 0) AS films_etrangers_coproduits
FROM o FULL JOIN e USING (annee, pays)
LEFT JOIN `arthur-data-bootcamp.tmdb.pays_noms` n ON n.code = pays;

-- 4) Descriptions, visibles dans BigQuery et Looker Studio
ALTER TABLE `arthur-data-bootcamp.carte_coproduction.films` SET OPTIONS (description = "Longs métrages 2000-2025 avec au moins 10 votes IMDb (tmdb_complet), un par ligne, avec leurs pays d'origine retenus (comptage entier) et leurs pays de production. Codes ISO.");
ALTER TABLE `arthur-data-bootcamp.carte_coproduction.liens` SET OPTIONS (description = "Un lien par film : pays producteur -> pays d'origine, producteur différent de l'origine. producteur_aussi_origine = film binational.");
ALTER TABLE `arthur-data-bootcamp.carte_coproduction.pays_annee` SET OPTIONS (description = "Par année et par pays : films d'origine, dont production connue, dont avec coproducteur étranger ; films étrangers coproduits par ce pays. Films distincts.");
