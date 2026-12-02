# Qui coproduit les films de qui ?

Carte interactive des coproductions internationales de films, de 2000 à 2025. Pour un pays, par exemple la France, la page répond à deux questions :

1. **Films étrangers produits par le pays** : les films d'autres pays dont au moins une société de production est française, regroupés par pays d'origine ;
2. **Films du pays produits à l'étranger** : les pays étrangers qui ont produit ou coproduit un film d'origine française.

Chaque vue a la liste complète des films concernés, du plus voté au moins voté sur IMDb, avec un lien vers leur fiche TMDB.

Page en ligne : https://arthurchup.github.io/carte-coproduction/

La page est **statique** : elle lit des fichiers JSON exportés une fois depuis BigQuery. La consulter ne demande ni clé ni accès BigQuery.

## Contenu

```
sql/carte_coproduction.sql  crée les tables de référence dans BigQuery (dataset carte_coproduction)
export_carte.py             lit ces tables et écrit les fichiers de docs/data/
docs/index.html             la page
docs/geo.json        le fond de carte (Natural Earth 110m, noms des pays en français)
docs/data/           créé par export_carte.py : meta.json, pays.json, flux.json, films/<année>.json
```

## Mettre à jour les données

1. Si `tmdb_complet` a été rechargée, relancer `sql/carte_coproduction.sql` dans BigQuery. Il recrée les tables `films`, `liens` et `pays_annee` du dataset `carte_coproduction`, sans rien écrire dans `tmdb_complet`.
2. Depuis la racine du dépôt, avec `gcloud auth application-default login` déjà fait :

```
pip install google-cloud-bigquery
python export_carte.py
git add docs/data
git commit -m "Mise à jour des données"
git push
```

Toutes les règles sont dans le SQL : le script Python ne fait que lire les trois tables et les écrire en JSON. Il vérifie aussi que les fichiers retrouvent les totaux de BigQuery. Les tables peuvent servir telles quelles dans Looker Studio.

Pour tester sur votre poste : `cd docs && python -m http.server 8000`, puis ouvrir http://localhost:8000. Ouvrir directement `index.html` ne marche pas, car le navigateur bloque alors la lecture des fichiers JSON.

## Méthode

**Films retenus.** Longs métrages (fiche IMDb de type « film », au moins 60 minutes) sortis de 2000 à 2025, ayant au moins 10 votes IMDb.

**Pays d'origine d'un film.**
- On part des pays d'origine TMDB, repris d'IMDb.
- On les limite à ceux qui sont aussi pays de production. Cela écarte les pays de tournage : *Source Code* était classé « Canada, États-Unis » ; il devient un film américain.
- Sans pays d'origine, on prend l'unique pays de production. Sinon, le film est écarté (132 films sur 154 282).

**Comptage entier.** On ne choisit jamais de pays « principal » : un film qui a plusieurs pays d'origine compte pour chacun d'eux. C'est la règle du comptage entier des copublications scientifiques entre pays. Elle évite un arbitrage impossible : chez TMDB, l'ordre des pays d'origine est tantôt celui d'IMDb (pays principal en premier), tantôt alphabétique (*Le Règne animal* : « BE, FR »). Un film franco-belge apparaît donc :
- parmi les films français coproduits par la Belgique, et parmi les films belges coproduits par la France ;
- mais pas parmi les « films étrangers » coproduits par la France ou par la Belgique.

**Producteur.** C'est le pays d'une société de production du film (pays de production TMDB). Le lien « Y coproduit un film de X » existe quand Y est pays de production d'un film d'origine X, et Y différent de X.

**Unité.** Tous les chiffres sont des nombres de films distincts. La part de films ayant un coproducteur étranger est calculée sur les films dont les pays de production sont connus.

**Nettoyage.**
- Les codes inconnus sont écartés.
- Les codes de langue pris pour des pays sont écartés (même règle que `scripts/pays.sql` du projet).
- L'Irlande du Nord est comptée avec le Royaume-Uni.
- Les États disparus (Yougoslavie, Serbie-et-Monténégro…) sont gardés tels quels, et placés sur la carte à l'emplacement de leur successeur.

## Limites

- **Le seuil de 10 votes IMDb garde moins de films récents.** On garde 72 % des longs métrages de 2000, mais 53 % de ceux de 2025, car les votes s'accumulent avec le temps. Pour comparer des années, mieux vaut regarder les parts que les nombres.
- **Le même seuil sous-représente certains pays**, dont beaucoup de films n'ont pas de lien vers IMDb chez TMDB. On garde 33 % des longs métrages japonais, 40 % des chinois et 46 % des français et des coréens, contre 69 % des américains.
- **Pays de production connus pour 83 % des films seulement.** Les autres ne peuvent pas avoir de coproducteur étranger connu.
- **Une société de production n'est pas un financement.** Un pays peut figurer parmi les pays de production pour une part minime du film.

## Totaux de contrôle (BigQuery, 01/12/2026)

Valeurs vérifiées sur les tables du dataset `carte_coproduction`. L'export doit les retrouver (`docs/data/meta.json`, rubrique `controle`) :

| Contrôle | Valeur |
|---|---|
| perimetre | 154 282 |
| indetermines | 132 |
| films_binationaux_ou_plus | 8 454 |
| liens | 60 362 |
| films_avec_au_moins_un_lien | 26 870 |
| somme_ponderee_liens | 4 976 499 718 |

## Autre page : les femmes en premier rôle

`docs/premiers-roles/index.html` : part des longs métrages dont le premier nom au générique est une femme, de 2000 à 2025, par pays d'origine (15 pays et l'ensemble des films) et par genre (les 15 genres les plus fréquents, plus l'animation). On peut choisir jusqu'à 8 pays, filtrer par genre et passer de la moyenne sur 3 ans aux valeurs annuelles.

Page en ligne : https://arthurchup.github.io/carte-coproduction/premiers-roles/

Un bouton « Mesure » passe du premier rôle à la réalisation : part des films réalisés ou coréalisés par au moins une femme (lien direct : `…/premiers-roles/#realisation`).

Données « premier rôle » : intégrées au fichier, issues de `sql/premiers_roles.sql`. Données « réalisation » : `docs/premiers-roles/realisation.json`, produit par `python export_realisation.py` à partir de `sql/realisation.sql` (lancer d'abord la partie 1 de ce fichier dans BigQuery si `tmdb_complet` a été rechargée). Tant que ce fichier manque, le bouton « Réalisation » reste inactif. Films à 10 votes IMDb ou plus dans les deux cas. La méthode est décrite en bas de la page. Attention : cette page reprend le pays d'origine TMDB tel quel, sans la règle de la carte qui le limite aux pays de production.

## Mentions

- This product uses the TMDB API but is not endorsed or certified by TMDB.
- Information courtesy of IMDb (https://www.imdb.com). Used with permission. Usage personnel et non commercial.
- Fond de carte : Natural Earth (domaine public), via le paquet `world-atlas`.
