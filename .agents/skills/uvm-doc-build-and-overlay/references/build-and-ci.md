# Windows / PowerShell, Local Server & CI Packaging



## Les Pièges de l'Environnement Windows & PowerShell

### Les guillemets dans les commandes inline PowerShell
Sous PowerShell Windows :
- Exécuter des commandes du type `python -c "import re; print(\"...\")"` échoue quasi-systématiquement car le moteur d'analyse de PowerShell réinterprète et supprime les guillemets échappés.
- **Règle** : Ne jamais exécuter de logique Python complexe en ligne de commande inline. Toujours écrire un script scratch dédié dans `scratch/script.py` et l'exécuter via `python scratch/script.py`.

### Les f-strings Python contenant du JavaScript
Dans le générateur de documentation [`scripts/build_docs.py`](../../../../scripts/build_docs.py) :
- Les fichiers HTML générés intègrent des balises `<script>` contenant des objets et fonctions JavaScript avec des accolades `{ ... }`.
- Dans une f-string Python (`f"""..."""`), toute accolade simple est interprétée comme une variable Python.
- Si une accolade n'est pas doublée (`{{` et `}}`), Python lève un `KeyError` ou corrompt silencieusement le script généré.
- **Règle** : Pour tout template HTML/JS généré par Python, doubler méticuleusement chaque accolade JS (`function() {{ ... }}`) ou séparer les scripts volumineux dans des fichiers statiques importés.

---

## Gestion des Gros Fichiers Générés et CI/CD (GitHub Pages)

### Le Problème du Fichier `js/search_data.js`
Le fichier de données de recherche [`js/search_data.js`](../../../../js/search_data.js) regroupe l'ensemble des index, catégories et symboles, pour un poids d'environ 1,5 Mo.
- À chaque mise à jour de la documentation ou des sources, ce fichier volumineux change dans son intégralité.
- Versionner un tel fichier dans Git produit un encombrement rapide de l'historique (.git bloat) et un churn de commit inutile.

### La Solution Mise en Œuvre
1. **Exclusion Git** : `js/search_data.js` est retiré de l'index (`git rm --cached`) et ignoré dans [`.gitignore`](../../../../.gitignore).
2. **Génération au Déploiement** : Le workflow GitHub Actions ([`.github/workflows/deploy.yml`](../../../../.github/workflows/deploy.yml)) configure Python et exécute [`scripts/build_docs.py`](../../../../scripts/build_docs.py) sur le runner Ubuntu juste avant le packaging et le déploiement sur GitHub Pages.
3. **Fins de ligne déterministes (`LF`)** : En spécifiant `open(..., 'w', encoding='utf-8', newline='\n')`, Python sous Windows écrit systématiquement des retours chariot Unix `\n`, éliminant les diffs fantômes causés par CRLF.
4. **Mode Rapide `--search-only`** : Pour le développement local, une option `--search-only` permet de regénérer uniquement `search_data.js` en moins d'une seconde en lisant les en-têtes directement depuis `docs_view` sans devoir réécrire l'ensemble des 300+ pages HTML.
5. **Résilience Frontend** : Si un développeur ouvre `index.html` en local sans avoir généré l'index, la barre latérale affiche un message d'aide explicite indiquant la commande à lancer.

---

## Le Piège de Dépendance Python `bs4` en CI (`verify_source_notes.py`)

### Le Symptôme Observé
> *"Le déploiement GitHub Actions échoue sur `scripts/verify_source_notes.py` avec `ModuleNotFoundError: No module named 'bs4'`."*

### L'Anatomie du Piège
Bien que toute la chaîne de build et de test repose sur la bibliothèque standard Python, `verify_source_notes.py` importait `BeautifulSoup` (`bs4`), absent de l'environnement CI minimal sans `pip install`.

### La Solution Appliquée (`scripts/verify_source_notes.py`)
Remplacement de `BeautifulSoup` par un parseur dédié `_SourceNotesParser(HTMLParser)` basé uniquement sur `html.parser.HTMLParser` (avec gestion explicite des balises auto-fermantes `VOID_TAGS`), éliminant la dépendance externe tout en réduisant le temps d'exécution de ~6,6 s à ~1,8 s.

---

## Le Piège du `allow_reuse_address = True` de `ThreadingHTTPServer` sous Windows (`serve.py`)

### Le Symptôme Observé
> *"Le script `start_server.bat` ne lance pas bien le serveur lorsque le port 8000 est déjà occupé."*

### L'Anatomie du Piège
Sous Windows, `http.server.ThreadingHTTPServer` active `allow_reuse_address = True` (`SO_REUSEADDR`), ce qui permet à un second processus de se lier silencieusement sur `0.0.0.0:8000` en parallèle d'un serveur existant au lieu de signaler le conflit. Lorsque `DualStackHTTPServer` (`allow_reuse_address = False`) levait `OSError` pour port occupé, le `except OSError` basculait à tort vers `ThreadingHTTPServer`.

### La Solution Appliquée (`scripts/serve.py`, `start_server.bat`)
- `scripts/serve.py` définit `IPv4HTTPServer` avec `allow_reuse_address = False` et ne bascule sur IPv4 que si l'erreur est `EAFNOSUPPORT` / `EPROTONOSUPPORT`. En cas de port occupé, il affiche une erreur explicite et quitte avec le code `1`.
- `start_server.bat` accepte un port optionnel en argument (`start_server.bat 8001`) et exécute `pause` si le serveur échoue à démarrer.

---
