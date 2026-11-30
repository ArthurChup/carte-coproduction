# Carte des flux de coproduction (version en ligne)

Carte interactive : pour chaque pays et chaque année de 2000 à 2025, quels pays coproduisent ses films (« le pays coproduit ailleurs ») et pour quels pays il coproduit (« le pays accueille »). Données TMDB et IMDb, projet final de la formation Data Analyst du Wagon.

La page est **statique** : elle lit des fichiers JSON exportés une fois depuis BigQuery. Aucune clé, aucun accès BigQuery n'est nécessaire pour la consulter.

## Données actuellement en ligne

Base `tmdb` (films 2000-2025 ayant au moins 50 votes TMDB), exportée le 30/11/2026 : 24 673 films rattachés à un pays, 4 149 flux pays → pays. La liste de films n'est donnée que pour les 8 principaux flux de chaque année (3 films chacun). Les chiffres ont été contrôlés année par année contre BigQuery. La base complète (`tmdb_complet`, avec pays d'origine et listes de films pour tous les flux) remplacera ces données via `export_carte.py`.

## Contenu

```
export_carte.py      exporte les données depuis BigQuery vers docs/data/
docs/index.html      la page
docs/geo.json        le fond de carte (Natural Earth 110m, noms des pays en français)
docs/data/           créé par export_carte.py : flux.json + films/<année>.json
```

## Mise en ligne sur GitHub Pages

1. **Exporter les données** (depuis ce dossier, avec `gcloud auth application-default login` déjà fait) :
   ```
   pip install google-cloud-bigquery
   python export_carte.py                 # base complète tmdb_complet (par défaut)
   python export_carte.py --source tmdb   # en attendant, base tmdb (>= 50 votes)
   ```
2. **Créer un dépôt GitHub public**, par exemple `carte-coproduction`, et y pousser ce dossier :
   ```
   git init && git add . && git commit -m "Carte des flux de coproduction"
   git branch -M main
   git remote add origin https://github.com/<votre-compte>/carte-coproduction.git
   git push -u origin main
   ```
3. Sur GitHub : **Settings → Pages → Build and deployment → Deploy from a branch**, branche `main`, dossier `/docs`, puis **Save**.
4. Après une ou deux minutes, la carte est en ligne à l'adresse `https://<votre-compte>.github.io/carte-coproduction/`.

Pour mettre à jour (par exemple quand la base complète est chargée) : relancer `python export_carte.py`, puis `git add docs/data && git commit -m "Mise à jour des données" && git push`.

Pour tester sur votre poste avant de publier : `cd docs && python -m http.server 8000`, puis ouvrir http://localhost:8000. Ouvrir directement le fichier `index.html` ne marche pas, car le navigateur bloque la lecture des fichiers JSON.

## Méthode

**Pays d'attache d'un film :**
1. le pays d'origine TMDB s'il est unique ;
2. s'il y en a plusieurs, celui qui correspond à la langue originale, sinon le premier ;
3. sans pays d'origine, le pays de production qui correspond à la langue originale, sinon le seul pays de production ;
4. sinon, le film est écarté.

**Flux :** pays d'attache → chaque autre pays de production ou d'origine du film. Un pays de production TMDB est le pays d'une société de production : c'est un signe de coproduction, pas forcément le lieu de tournage.

**Base `tmdb` (>= 50 votes) :** elle n'a pas le pays d'origine, donc tout passe par la langue, ce qui avantage les États-Unis pour les films en anglais. La base complète corrige ce biais.

## Données et mentions

- This product uses the TMDB API but is not endorsed or certified by TMDB.
- Information courtesy of IMDb (https://www.imdb.com). Used with permission. Usage personnel et non commercial.
- Fond de carte : Natural Earth (domaine public), via le paquet `world-atlas`.
- Les fichiers publiés contiennent seulement des chiffres agrégés et, pour chaque flux, les titres et identifiants TMDB de 5 films au plus.
