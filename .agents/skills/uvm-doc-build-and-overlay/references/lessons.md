# Detailed Post-Mortems & Technical Traps (uvm-doc-build-and-overlay)

## 3. Le Piège de la Modernisation du HTML Hérité (Natural Docs 2014)

### Le Problème
Les pages UVM générées par *Natural Docs* utilisaient une syntaxe d'ancres archaïque :
```html
<!-- Ancien format -->
<a name="uvm_component.build_phase"></a>
<a href="#uvm_component.build_phase">build_phase</a>
```
Dans une SPA moderne, les identifiants d'éléments doivent respecter la syntaxe d'identifiant valide du DOM (`id="doc-nav-item-4"`).

### Les Pièges Rencontrés
- Les noms d'ancres contenaient des points (`.`), des deux-points (`::`) et des espaces. En JavaScript, `document.querySelector('#uvm_component.build_phase')` lève une exception de syntaxe car le point est interprété comme une classe CSS !
- Tenter d'attribuer des identifiants à la volée côté client au chargement de chaque iframe créait un désalignement avec les liens inter-fichiers (`href="uvm_root-svh.html#uvm_top"`).

### La Solution en Deux Passes Côté Build
Dans [`scripts/build_docs.py`](file:///c:/Users/uf755lfr/Perso/UVM_doc/scripts/build_docs.py) :
- **Passe 1** : Pré-scan de l'ensemble des 146 fichiers pour dresser le dictionnaire complet de correspondance `(fichier, ancre) -> id_normalisé`.
- **Passe 2** : Réécriture systématique dans le code HTML statique :
  - Chaque titre reçoit son identifiant propre : `id="doc-nav-item-4" data-anchor="uvm_component.build_phase"`.
  - La balise d'origine conserve `name="..."` et reçoit `id="..."` pour préserver la rétrocompatibilité des liens profonds.
  - Tous les liens intra-pages et inter-pages sont réécrits avec leur `data-target-id` exact.

---

---

## 6. Les Pièges de l'Environnement Windows & PowerShell

### Piège 6.1 : Les guillemets dans les commandes inline PowerShell
Sous PowerShell Windows :
- Exécuter des commandes du type `python -c "import re; print(\"...\")"` échoue quasi-systématiquement car le moteur d'analyse de PowerShell réinterprète et supprime les guillemets échappés.
- **Règle** : Ne jamais exécuter de logique Python complexe en ligne de commande inline. Toujours écrire un script scratch dédié dans `scratch/script.py` et l'exécuter via `python scratch/script.py`.

### Piège 6.2 : Les f-strings Python contenant du JavaScript
Dans le générateur de documentation [`scripts/build_docs.py`](file:///c:/Users/uf755lfr/Perso/UVM_doc/scripts/build_docs.py) :
- Les fichiers HTML générés intègrent des balises `<script>` contenant des objets et fonctions JavaScript avec des accolades `{ ... }`.
- Dans une f-string Python (`f"""..."""`), toute accolade simple est interprétée comme une variable Python.
- Si une accolade n'est pas doublée (`{{` et `}}`), Python lève un `KeyError` ou corrompt silencieusement le script généré.
- **Règle** : Pour tout template HTML/JS généré par Python, doubler méticuleusement chaque accolade JS (`function() {{ ... }}`) ou séparer les scripts volumineux dans des fichiers statiques importés.

---

---

## 8. Gestion des Gros Fichiers Générés et CI/CD (GitHub Pages)

### Le Problème du Fichier `js/search_data.js`
Le fichier de données de recherche [`js/search_data.js`](file:///c:/Dev/UVM_doc/js/search_data.js) regroupe l'ensemble des index, catégories et symboles, pour un poids d'environ 1,5 Mo.
- À chaque mise à jour de la documentation ou des sources, ce fichier volumineux change dans son intégralité.
- Versionner un tel fichier dans Git produit un encombrement rapide de l'historique (.git bloat) et un churn de commit inutile.

### La Solution Mise en Œuvre
1. **Exclusion Git** : `js/search_data.js` est retiré de l'index (`git rm --cached`) et ignoré dans [`.gitignore`](file:///c:/Dev/UVM_doc/.gitignore).
2. **Génération au Déploiement** : Le workflow GitHub Actions ([`.github/workflows/deploy.yml`](file:///c:/Dev/UVM_doc/.github/workflows/deploy.yml)) configure Python et exécute [`scripts/build_docs.py`](file:///c:/Dev/UVM_doc/scripts/build_docs.py) sur le runner Ubuntu juste avant le packaging et le déploiement sur GitHub Pages.
3. **Fins de ligne déterministes (`LF`)** : En spécifiant `open(..., 'w', encoding='utf-8', newline='\n')`, Python sous Windows écrit systématiquement des retours chariot Unix `\n`, éliminant les diffs fantômes causés par CRLF.
4. **Mode Rapide `--search-only`** : Pour le développement local, une option `--search-only` permet de regénérer uniquement `search_data.js` en moins d'une seconde en lisant les en-têtes directement depuis `docs_view` sans devoir réécrire l'ensemble des 300+ pages HTML.
5. **Résilience Frontend** : Si un développeur ouvre `index.html` en local sans avoir généré l'index, la barre latérale affiche un message d'aide explicite indiquant la commande à lancer.

---

---

## 10. Pièges de Structuration des Données Héritées & Parsing Multi-Sujets

### Piège 10.1 : La Confusion entre "Contents" et "Summary"
- **Symptôme** : Dans les fichiers multi-classes (ex. `uvm_port_base-svh.html`, `uvm_callback-svh.html`, 53 fichiers au total), cliquer sur "Summary" dans le sommaire scrollait vers une table intitulée `Contents` (la liste des classes du fichier), tandis que les véritables tables de méthodes des classes étaient écrasées ou confondues.
- **Cause racine** : NaturalDocs génère la même classe CSS `<div class=Summary>` pour la table récapitulative des contenus du fichier (`<div class=STitle>Contents</div>`) et pour les résumés des méthodes de chaque classe (`<div class=STitle>Summary</div>`). Un simple remplacement global par chaîne de caractères dans `build_docs.py` attribuait le même identifiant dupliqué `id="doc-nav-summary"` à toutes ces tables !
- **Solution pérenne** :
  1. Inspecter le contenu textuel réel de chaque `<div class="STitle">` lors du parsing Python.
  2. Assigner des identifiants et des classes CSS spécifiques et uniques :
     - Table globale de fichier : `id="doc-nav-contents" data-anchor="Contents"` avec classe `.ContentsSummary`.
     - Tables de résumés par classe : `id="doc-nav-summary-{topicId}" data-anchor="Summary-{topicId}"` avec classe `.ClassSummary`.
  3. Mettre à jour `extract_doc_headings()` pour enregistrer séparément l'ancre `Contents` et l'ancre `Summary` dans l'arbre documentaire.

### Piège 10.2 : Le Double Échappement des Entités HTML dans les Menus et Listes
- **Symptôme** : Des titres comme `TLM Generic Payload &amp; Extensions` ou `What&rsquo;s Changed` s'affichaient avec leurs entités HTML littérales dans le menu de gauche et les info-bulles.
- **Cause racine** : `menu.html` et les fichiers HTML NaturalDocs stockaient déjà du texte contenant des entités HTML (`&amp;`, `&rsquo;`). Côté frontend, les fonctions d'affichage et de surbrillance (`highlightMatch()`) appelaient à leur tour `escapeHtml(text)`. Le `&` de `&amp;` était ainsi ré-échappé en `&amp;amp;`, produisant un double échappement visible.
- **Règle d'or** :
  - **Toutes les chaînes extraites de HTML lors du build doivent être normalisées en texte brut** via `html.unescape()` avant d'être insérées dans les structures de données JSON / JS (`search_data.js`).
  - Le frontend peut alors appliquer sereinement son propre échappement XSS (`escapeHtml`) au moment du rendu sans risque de double échappement.

### Piège 10.3 : Récursion Infinie des Iframes par Clics Relatifs
- **Symptôme** : Cliquer sur le logo ou le lien racine d'un fil d'Ariane (`doc-breadcrumbs`) à l'intérieur d'une page de documentation ouvrait une réplique complète du portail principal `index.html` à l'intérieur de la sous-iframe (mise en abyme).
- **Règle d'or** :
  - Pour tout lien renvoyant vers le shell de navigation ou la racine de l'application, toujours forcer la cible au niveau supérieur (`target="_top"`).
  - Côté contrôleur client (`doc_page.js`), intercepter les clics sur les éléments de fil d'Ariane racine pour communiquer avec le parent via `window.parent.postMessage({ type: 'openDocView', ... })` au lieu de laisser le navigateur résoudre l'URL localement dans l'iframe.

### Piège 10.4 : Clarté Visuelle & État par Défaut des Cartes de Sous-Classes (`derived-classes-card`)
- **Symptôme** : L'injection de la liste des sous-classes polymorphiques sous le titre de chaque classe occupait un espace vertical important dès l'ouverture de la page, masquant la description et les méthodes principales.
- **Solution pérenne** :
  - Encapsuler la liste dans une carte stylisée discrète dotée d'une bordure latérale Google Blue (`.derived-classes-card`).
  - **Replier la carte par défaut** via la classe `.collapsed` (`display: none` sur la liste des pilules).
  - Fournir un en-tête cliquable (`role="button"`, `tabindex="0"`) avec un chevron rotatif animé et un gestionnaire d'événements clavier (`Entrée` / `Espace`) et souris.

### Piège 10.5 : Précision du Routage Profond vers les Classes Dérivées
- **Symptôme** : Les pilules de sous-classes renvoyaient vers l'ancre générique `#doc-nav-main`. Si la classe cible partageait un fichier avec d'autres classes (fichiers multi-classes), le clic atterrissait en haut du fichier plutôt qu'au niveau du titre de la classe cible.
- **Solution pérenne** : Lors de la génération des pilules dans `build_docs.py`, consulter le dictionnaire global d'ancres `GLOBAL_DOC_ANCHOR_MAPS[doc_file]` pour pointer vers l'identifiant exact de la classe (`#doc-nav-item-X`) avec l'attribut `data-target-id`.

### Piège 10.6 : Bouton de Copie d'Ancre Directe au Survol des Titres
- **Pattern moderne (Google Developer Docs)** : Les titres de rubriques et de méthodes affichent une icône de chaîne de lien au survol (`.doc-anchor-link-btn`).
- **Piège UX** : Si le clic effectue uniquement une copie dans le presse-papiers sans retour visuel, l'utilisateur doute de la prise en compte de l'action.
- **Solution** :
  1. Copie de l'URL complète avec le hash profond correspondant (`location.origin + location.pathname + '#' + targetId`).
  2. Remplacement temporaire (1,5 s) de l'icône par un checkmark vert accompagné d'un tooltip *"Link copied!"* avec classe `.copied`.

---

---

## 11. Leçons Tirées sur l'Architecture d'Arborescence & Navigation Multi-Onglets

### Piège 11.1 : L'Infiltration des En-Têtes de Licence / Copyright dans l'AST et les Pages Générées
- **Symptôme** : Dans les fichiers sources sans bloc de documentation NaturalDocs formel (ex. `uvm_sequencer_analysis_fifo.svh`, `uvm_spell_chkr.svh`, `uvm_resource_converter.svh`), le résumé de classe affichait le texte brut de la licence Apache et du copyright (`Copyright 2007-2011 Mentor Graphics... All Rights Reserved Worldwide`).
- **Cause racine** : L'analyseur AST Python (`build_uvm_source_db.py:parse_doc_above`) cherchait les commentaires immédiatement au-dessus de la ligne de déclaration `class ...`. Lorsque aucun commentaire de doc n'était présent, la remontée atteignait l'en-tête de fichier de licence/copyright et le capturait comme docstring de la classe.
- **Solution architecturale pérenne** :
  1. Détection systématique des en-têtes légaux dans `clean_doc_comment()` : si le bloc commence par `copyright`, `all rights reserved` ou `licensed under the apache license`, le bloc entier est ignoré sauf si une vraie balise de doc (`CLASS:`, `Function:`) apparaît plus bas.
  2. Garde-fou défensif dans le générateur HTML (`build_docs.py`) : toute description contenant des mentions légales est interceptée et remplacée par une description technique propre (`Class <name> defined in src/<file>`).
  3. Résultat : 0 mention de copyright parasite résiduelle dans les bases de données et les pages générées.

### Piège 11.2 : Les Titres de Groupes comme Pages d'Accueil de Sections (Section Overviews)
- **Symptôme** : Cliquer sur le titre d'une grande section dans le menu de gauche ne faisait que déplier/replier la liste, forçant l'utilisateur à chercher et cliquer sur un élément enfant nommé "Overview".
- **Solution architecturale** :
  - Lors de l'analyse du menu (`build_docs.py:parse_snippet`), si le premier enfant d'un groupe est un fichier d'aperçu (`Overview`), son URL est attachée directement à l'en-tête du groupe sous la propriété `overviewHref`, et cet enfant est retiré de la liste des sous-éléments pour éviter la redondance.
  - L'en-tête du groupe dans le menu combine un lien cliquable (`.nav-group-title-link`) qui ouvre la page d'overview, et un bouton chevron distinct (`.nav-group-chevron-btn`) dédié au dépliement/repliement.

### Piège 11.3 : Les Fils d'Ariane Intermédiaires Cliquables & Élimination du Segment Technique "Overviews"
- **Symptôme** : Les fils d'Ariane (`doc-breadcrumbs`) affichaient des catégories intermédiaires non cliquables (`<span>`) ou inséraient un segment technique `Overviews` sans valeur ajoutée pour l'utilisateur (`Home / Overviews / Core Base Classes`).
- **Solution** :
  - Construction d'un index ascendant hiérarchique reliant chaque page à la chaîne de ses groupes parents et à leurs pages d'overview respectives.
  - Suppression automatique du préfixe de dossier physique `overviews/` dans la hiérarchie affichée : les aperçus de premier niveau affichent `Home / Nom de la section`, tandis que les sous-groupes affichent `Home / Section Parente / Sous-Section`.
  - Clics interceptés dans `doc_page.js` pour communiquer via `window.parent.location.hash` sans recharger les iframes.

### Piège 11.4 : Alignement et Hiérarchie de l'Arborescence dans la Barre Latérale
- **Symptôme** : Les sous-groupes imbriqués (comme `TLM1`, `TLM2`, `Register Model`) subissaient un décalage horizontal inline arbitraire (`margin-left: 0.5rem; font-size: 0.775rem`) causant un désalignement avec les éléments frères et parents.
- **Solution** :
  - Standardisation de la taille et de la structure de tous les en-têtes de groupes.
  - Utilisation d'un guide visuel d'arborescence CSS moderne : chaque conteneur de sous-éléments (`.nav-group-items`) possède une bordure fine à gauche (`border-left: 1px solid var(--border-subtle);`) avec une indentation maîtrisée (`0.85rem`).
  - Alignement au pixel près des éléments racine uniques (`.nav-single-item`) avec les en-têtes de groupes.

### Piège 11.5 : La Sous-Barre de Navigation Pleine Largeur (Full-Width Navigation Sub-Bar)
- **Symptôme** : L'intégration des 4 onglets majeurs de navigation (`Documentation`, `Source Tree`, `Examples`, `Index A-Z`) dans la colonne latérale restreinte (320px) créait un encombrement visuel et comprimait les libellés.
- **Solution** :
  - Déplacement de ces 4 sections dans une sous-barre horizontale dédiée (`<nav class="app-subbar">`) occupant 100% de la largeur de l'écran directement sous le header principal.
  - Chaque section dispose d'une icône vectorielle explicite et d'un grand confort de lecture, tout en libérant l'intégralité de la hauteur de la barre latérale pour la recherche et l'arbre de navigation.

---

---

## 23. Le Piège de la Duplication des Métadonnées sur les Pages Multi-Classes (`CSection` vs `CClass`)

### Le Symptôme Observé
> *"Lorsqu'il y a plusieurs classes dans la même page, la hierarchie de la première est dupliquée."*  
> Sur les pages documentant plusieurs classes regroupées dans un même fichier (ex: `comps/uvm_pair-svh.html` documentant `uvm_class_pair` et `uvm_built_in_pair`, ou `base/uvm_resource_specializations-svh.html`), le widget complet de la première classe s'affichait en double : une première fois sur le titre général du fichier (le conteneur de section), puis une seconde fois sur le titre de la classe elle-même.

### L'Anatomie du Piège
Dans l'architecture HTML générée par Natural Docs :
1. Une page de documentation est découpée en une suite de blocs de topiques (`CTopicWrap`) :
   ```html
   <!-- Bloc 1 : En-tête général du fichier -->
   <div class="CSection"><div class="CTopic" id="MainTopic">
     <h1 class="CTitle"><a name="uvm_pair_classes">uvm_pair classes</a></h1>
     ...
   </div></div>

   <!-- Bloc 2 : Première classe réelle -->
   <div class="CClass"><div class="CTopic">
     <h2 class="CTitle"><a name="uvm_class_pair#(T1,T2)">uvm_class_pair</a></h2>
     ...
   </div></div>
   ```
2. Dans le script de compilation [`scripts/build_docs.py`](file:///c:/Dev/UVM_doc/scripts/build_docs.py), la condition d'enrichissement évaluait :
   ```python
   if is_main or cls_name == 'CClass':
   ```
3. Or, pour le premier bloc (`CSection`), `is_main` valait `True` même s'il ne s'agissait absolument pas d'une classe !
4. L'algorithme cherchait le nom d'ancre `clean_a` (`"uvm_pair_classes"`) dans `UVM_DB['classes']`. Ne le trouvant pas (puisque c'est un nom de section informatif), il basculait sur la branche de repli :
   ```python
   elif associated_src and associated_src in UVM_DB.get('files', {}):
       f_classes = UVM_DB['files'][associated_src].get('classes', [])
       if f_classes:
           target_cname = f_classes[0] # ◄── PIÈGE !
   ```
5. Il sélectionnait donc aveuglément la première classe du fichier (`f_classes[0] = "uvm_class_pair"`) et injectait sa topologie complète directement sur le titre de section `uvm_pair_classes` !
6. Quelques lignes plus bas, en atteignant le bloc 2 (`cls_name == 'CClass'`), l'enrichissement s'exécutait à nouveau pour `uvm_class_pair`, produisant la duplication constatée par l'utilisateur.

### La Règle d'Or (Typage Strict des Topiques)
1. **Élimination stricte du prédicat `is_main` pour les enrichissements de classe** : Seuls les blocs explicitement marqués `cls_name == 'CClass'` sont autorisés à recevoir des données structurelles de classe.
2. **Résolution ciblée par nom ou préfixe** :
   ```python
   if cls_name == 'CClass':
       target_cname = None
       if clean_a and clean_a in UVM_DB.get('classes', {}):
           target_cname = clean_a
       elif associated_src and associated_src in UVM_DB.get('files', {}):
           f_classes = UVM_DB['files'][associated_src].get('classes', [])
           for fc in f_classes:
               if clean_a and (fc.lower() == clean_a.lower() or clean_a.lower().startswith(fc.lower())):
                   target_cname = fc
                   break
           # Repli vers f_classes[0] uniquement s'il n'y a qu'une seule classe dans tout le fichier
           if not target_cname and len(f_classes) == 1:
               target_cname = f_classes[0]
   ```
3. **Résultat** : Les en-têtes de section `CSection` restent totalement vierges de widgets de classe, et chaque classe dans un fichier multi-classes reçoit uniquement son propre widget dédié.

---

---

## 25. Écrasement des Classes et Symboles Majeurs par les Déclarations Anticipées SystemVerilog (`typedef class`)

### Le Symptôme Observé
> *"Dans l'index des classes, `uvm_component`, `uvm_barrier`, `uvm_config_db` ou `uvm_factory` sont introuvables ou classés comme des types."*  
> 44 classes fondamentales de l'architecture UVM disparaissaient de l'index des classes et pointaient vers de mauvais fichiers ou mauvaises lignes dans le code source.

### L'Anatomie du Piège
En SystemVerilog, l'instruction `typedef class <nom>;` est une déclaration anticipée (*forward declaration*) permettant de déclarer des pointeurs de classes avant leur définition complète.
Dans [`scripts/build_docs.py`](file:///c:/Users/uf755lfr/Perso/UVM_doc/scripts/build_docs.py), l'expression régulière chargée de détecter les typedefs était :
```python
TYPEDEF_REGEX = re.compile(r'^\s*typedef\s+(?:enum|struct)?.*?\b([a-zA-Z0-9_]+)\s*;')
```
1. Lors du parcours des fichiers source, en lisant `uvm_transaction.svh:25` (`typedef class uvm_component;`), cette regex capturait le nom `uvm_component` comme étant un typedef de type `type`.
2. Le dictionnaire `SYMBOL_MAP['uvm_component']` voyait son entrée légitime de classe écrasée par :
   `{'file': 'base/uvm_transaction.svh', 'line': 25, 'type': 'type'}`.
3. Lors de la construction de l'index de recherche `searchIndex`, la condition `if info['type'] == 'class':` rejetait `uvm_component`, `uvm_barrier`, `uvm_config_db`, etc.

### La Règle d'Or (Protection du Typage AST)
1. **Exclusion explicite des déclarations anticipées** :
   ```python
   mtd = TYPEDEF_REGEX.match(line)
   if mtd and not re.match(r'^\s*typedef\s+class\b', line):
       ...
   ```
2. **Priorité absolue aux classes validées** : Un `typedef` ou un tag NaturalDocs ne doit **jamais** écraser une entrée déjà typée `'class'` dans `SYMBOL_MAP`.
3. **Passe de réconciliation avec la base AST** : S'assurer que chaque classe présente dans `UVM_DB['classes']` (327 classes) est systématiquement injectée avec son fichier et sa ligne de début d'origine.

---

---

## 30. Extraction de Commentaires Sources, APIs JS Manquantes et Imports CI Python

### Le Symptôme Observé
> *"Le lien 'Source' dans les notes ne redirige nulle part"*, suivi en CI/CD GitHub Actions d'un échec : `NameError: name 'Dict' is not defined` dans `scripts/build_examples.py`.

### L'Anatomie du Piège
Trois problèmes subtils se sont manifestés lors de l'intégration des commentaires des fichiers de test :
1. **Coquilles historiques dans les licences Apache** : Certains fichiers officiels UVM 1.2 (ex. `simple/registers/models/ro_wo_same_addr/tb_run.sv`) comportent une faute de frappe dans leur en-tête légal (`under t,he License`). Une regex stricte laissait passer tout le bloc de licence dans le texte extrait !
2. **Désynchronisation d'API entre contrôleur et appelant (`switchFile` vs `switchFileTab`)** : Le badge `.notes-file-badge` appelait `studio.switchFile(targetFile)` et cherchait `#doc-nav-code`, alors que `initCodeStudio()` n'exposait que `switchFileTab(idx)` par index numérique et que le conteneur s'appelait `#doc-nav-studio`.
3. **Import implicite de typage (`typing`)** : `scripts/build_examples.py` utilisait des annotations `Dict[str, Any]` et `List[...]` sur la nouvelle fonction `extract_suite_source_notes()`, sans avoir importé `Dict, List, Any` depuis `typing`. Lors du déploiement, `build_docs.py` (qui importe `build_examples`) a levé une exception `NameError` immédiate à l'import du module.

### La Règle d'Or
1. **Regex tolérante pour l'en-tête Apache** : Toujours matcher `under\s+t,?he\s+License` et valider via un script dédié (`scripts/verify_source_notes.py`) qu'aucune des 39 suites ne contient de fragment légal (`all rights reserved`, `mentor graphics`, `synopsys`).
2. **Contrats d'API JavaScript explicites** : Exposer `studio.switchFile(filename)` (résolution par nom complet ou suffixe de chemin relatif) en plus de `switchFileTab(idx)`, et cibler `#doc-nav-studio` comme ancre canonique.
3. **Tester l'import croisé avant chaque push** : Toujours exécuter `python scripts/build_docs.py --help` et les scripts de build complets après toute modification d'annotations de types Python.

---

---

## 32. Le Piège de l'Agrégation des Méthodes Héritées & Performance DOM

### Le Symptôme Observé
> *"Dans la documentation d'une classe fille comme `uvm_driver`, il est pénible de devoir sans cesse remonter manuellement vers `uvm_component`, `uvm_report_object` et `uvm_object` pour consulter les méthodes héritées disponibles."*

### L'Anatomie du Piège
Dans l'architecture UVM 1.2, une classe de composant comme `uvm_driver` hérite de plus de 100 méthodes réparties sur 4 niveaux hiérarchiques.
- Dupliquer l'intégralité des sections documentaires parentes dans chaque classe fille aurait multiplié par 5 la taille des fichiers HTML de documentation (`docs_view`), dégradant lourdement le temps de chargement, l'indexation et la mémoire du navigateur.
- Insérer statiquement plus de 100 nœuds DOM lourds dans la page dès le chargement initial créait des saccades au défilement et des collisions potentielles d'identifiants d'ancres `#doc-nav-item-X`.
- Sans système de recherche locale, retrouver une méthode spécifique (`build_phase`, `set_report_verbosity_level`, `print`) parmi une centaine de signatures s'avérait fastidieux pour l'utilisateur.

### La Solution Appliquée
1. **Extraction et indexation hiérarchique au build (`generate_quick_symbols.py`)** :
   - Parcours complet de l'arbre d'héritage des 325 classes UVM.
   - Résolution déterministe des chaînes d'ascendance et déduplication des méthodes surchargées (*overridden*).
   - Export d'un dictionnaire compact des méthodes héritées avec types de retour, noms et listes complètes d'arguments.
2. **Composant accordéon modulaire (`.inherited-methods-section`)** :
   - Regroupement des méthodes par classe ancêtre ordonnée (du parent direct jusqu'à `uvm_void`).
   - En-têtes repliables avec chevrons animés et badges numériques indiquant le décompte exact de méthodes héritées par ancêtre.
   - Liens directs vers l'ancre officielle de chaque méthode dans la documentation de la classe parente.
3. **Filtre de recherche instantané intégré (`.inherited-filter-input`)** :
   - Champ de filtrage temps réel dans l'en-tête de la section des méthodes héritées permettant à l'ingénieur de trouver n'importe quelle méthode en tapant quelques lettres.
4. **Rendu progressif et différé (Lazy Rendering)** :
   - Les cartes et listes détaillées de méthodes ne sont instanciées dans le DOM que lors de l'ouverture de l'accordéon ou sur demande explicite de navigation par ancre, garantissant un affichage initial ultra-léger et fluide.

### La Règle d'Or
Pour les hiérarchies orientées objet profondes, privilégier une vue synthétique compacte avec filtre temps réel et liens profonds vers la classe de définition plutôt qu'une duplication massive du contenu éditorial.

---

---

## 37. Le Piège de Dépendance Python `bs4` en CI (`verify_source_notes.py`)

### Le Symptôme Observé
> *"Le déploiement GitHub Actions échoue sur `scripts/verify_source_notes.py` avec `ModuleNotFoundError: No module named 'bs4'`."*

### L'Anatomie du Piège
Bien que toute la chaîne de build et de test repose sur la bibliothèque standard Python, `verify_source_notes.py` importait `BeautifulSoup` (`bs4`), absent de l'environnement CI minimal sans `pip install`.

### La Solution Appliquée (`scripts/verify_source_notes.py`)
Remplacement de `BeautifulSoup` par un parseur dédié `_SourceNotesParser(HTMLParser)` basé uniquement sur `html.parser.HTMLParser` (avec gestion explicite des balises auto-fermantes `VOID_TAGS`), éliminant la dépendance externe tout en réduisant le temps d'exécution de ~6,6 s à ~1,8 s.

---

---

## 40. Le Piège du `allow_reuse_address = True` de `ThreadingHTTPServer` sous Windows (`serve.py`)

### Le Symptôme Observé
> *"Le script `start_server.bat` ne lance pas bien le serveur lorsque le port 8000 est déjà occupé."*

### L'Anatomie du Piège
Sous Windows, `http.server.ThreadingHTTPServer` active `allow_reuse_address = True` (`SO_REUSEADDR`), ce qui permet à un second processus de se lier silencieusement sur `0.0.0.0:8000` en parallèle d'un serveur existant au lieu de signaler le conflit. Lorsque `DualStackHTTPServer` (`allow_reuse_address = False`) levait `OSError` pour port occupé, le `except OSError` basculait à tort vers `ThreadingHTTPServer`.

### La Solution Appliquée (`scripts/serve.py`, `start_server.bat`)
- `scripts/serve.py` définit `IPv4HTTPServer` avec `allow_reuse_address = False` et ne bascule sur IPv4 que si l'erreur est `EAFNOSUPPORT` / `EPROTONOSUPPORT`. En cas de port occupé, il affiche une erreur explicite et quitte avec le code `1`.
- `start_server.bat` accepte un port optionnel en argument (`start_server.bat 8001`) et exécute `pause` si le serveur échoue à démarrer.

---

---

## 44. Le Piège du Remplacement Naïf `replace('</table>', ..., 1)` sur HTML NaturalDocs (`build_docs.py`)

### Le Symptôme Observé
> *"Certains `Additional APIs` apparaissent dans la description de la classe, dans la déclaration `Prototype`, ou dans `Contents` au lieu du tableau `Summary` de la classe, et leurs détails se retrouvent mélangés sous le dernier groupe du TOC."*

### L'Anatomie du Piège
1. **Tables multiples avant et dans `ClassSummary`** : Un bloc `.CClass` NaturalDocs contient souvent un tableau `<table class="CDescriptionList">` dans `.CBody`, et `ClassSummary` contient lui-même des `<table>` imbriqués pour `<table class="Prototype">`. Un simple `slice_html.replace('</table>', ..., 1)` injecte les lignes dans le premier `</table>` rencontré (hors `STable`), cassant le rendu de `uvm_component`, `uvm_callback`, `uvm_port_base`, etc.
2. **Classes sans `ClassSummary`** : Certaines classes (ex. `uvm_event_base`, `uvm_printer`, `uvm_sequence_library`) ne possèdent qu'un bloc `ContentsSummary` en tête de page : `replace('</table>', ...)` polluait alors la table `Contents` globale.
3. **Niveau de titre `<h2>` vs `<h3>` dans `extract_doc_headings()`** : Injecter un `CGroup` sans en-tête mélangeait les membres AST dans le dernier groupe NaturalDocs du TOC ; à l'inverse, utiliser `<h2 class="CTitle">` pour `Additional Macros` activait le mode `has_h2 = True` dans `extract_doc_headings()`, rétrogradant les `CGroup` `<h3>` de la page.

### La Solution Appliquée (`scripts/build_docs.py`)
- Ajout de `_inject_rows_into_class_summary()` qui cible exclusivement `<div class="Summary ClassSummary">` puis sa `<table class="STable">` en comptant la profondeur d'imbrication `<table` / `</table>` jusqu'à `depth == 0` (et crée un bloc `.Summary.ClassSummary` dédié si la classe en était dépourvue).
- Ajout d'un `<div class="CGroup"><div class="CTopic"><h3 class="CTitle">Additional APIs</h3></div></div>` relié au lien `SGroup` du tableau `Summary`, et passage de `Additional Macros` à `<h3 class="CTitle">`.

---

---

## 52. Architecture Overlay Unifiée Multi-Versions (10 Releases), Rendu NaturalDocs/Markdown & Résolution des Liens Source (`uvm_version_overlay.py`, `uvm_prose_bridge.py`, `doc_page.js`, `app.js`, `app_utils.js`)

### Les Symptômes Observés
1. **Explosion de taille par duplication (`606,48 Mo`)** : générer 10 copies complètes de `docs_view/`, `js/` (`search_data.js`, `uvm_symbol_quick.js`, `doc_topics/`) et 3 stores RAG complets dépassait inutilement l'empreinte cible et multipliait par 3 le temps de vectorisation.
2. **404 sur `/versions/<id>/js/uvm_symbol_quick.js` et sur les sources tutoriels/exemples** : l'ouverture d'une vue source `versions/<id>/src_view/` cherchait `uvm_symbol_quick.js` localement au sous-dossier de version, et l'ouverture de `src_view/tutorial/` ou `src_view/examples/` sous une version IEEE 1800.2 redirigeait vers `versions/<id>/src_view/tutorial/...` (inexistant).
3. **Liens vers le code non mis à jour ou actifs sur éléments absents** : en basculant de version, les méthodes gardaient les numéros de ligne d'UVM 1.2, les fonctions globales hors-classe (`uvm_globals.svh` : `run_test`, `uvm_report_info`, `uvm_init`, `set_config_*`) n'avaient ni `data-uvm-src-map` ni `vm` exact, et les éléments fantômes (`.uvm-ver-absent-ghost`) conservaient des liens source cliquables.
4. **Prose NaturalDocs/Markdown brute et listes `a) b) c)` en majuscules** : les descriptions extraites de l'AST laissaient apparaître `~identifiant~`, `Class -- NODOCS --`, `` `uvm_post_init_decl `` non apparié, blocs `|` préformatés en un seul `<p>`, balises `<code>` littérales dans `<pre><code>`, et la règle CSS `.CBody ol[type="A"]` écrasait `.CBody ol[type="a"]` à cause de l'insensibilité à la casse de l'attribut HTML `type`.
5. **Symboles manquants dans l'Index A-Z et faux positif regex** : les 623 symboles `type`/`enum`/`constant`/`variable`/`port` propres à IEEE 1800.2 (`uvm_core_state`, `uvm_tr_handle_t`) manquaient dans `searchIndex`, et l'ajout de `replace(/^src_view\//, '')` sur la même ligne qu'une accolade `{` déclenchait un faux positif de comptage d'accolades dans `verify_search_pilot.py` (`re.sub(r'//.*', ...)`).

### Les Solutions Appliquées
1. **Architecture Overlay 10 bits (`vm`) (`scripts/uvm_version_overlay.py`, `scripts/build_docs.py`, `scripts/build_rag_embeddings.py`)** :
   - Compilation des 10 releases (`1` à `512`, `1023` pour l'union) dans **une unique documentation `docs_view/`**, **un seul `js/search_data.js` (`6 088` items)**, **un seul `js/uvm_symbol_quick.js` + `288` `doc_topics/`** et **un seul store RAG V2 (`4 753` chunks dans `data/`)**, tout en conservant les **10 arborescences `src_view/`** (`462,23 Mo` déployables, `13/13` suites `PASS`).
2. **Séparation stricte `site_root` vs `version_root` (`page_builder_common.py`, `app_utils.js`, `app.js`)** :
   - `uvm_symbol_quick.js` pointe toujours vers `s_root` (`/js/uvm_symbol_quick.js`).
   - `resolveVersionUrl()` exclut `src_view/examples/` et `src_view/tutorial/` du préfixage `versions/<ver>/`, et `switchVersion()` synchronise le fichier appairé (`verDocToSrc`) en Split-View.
3. **Résolution complète des liens et fonctions globales (`uvm_version_overlay.py`, `doc_page.js`, `page_common.js`, `style.css`)** :
   - `rewriteSrcAnchorForVersion()` lit `data-uvm-src-map` sur le conteneur parent (`.CMethod`/`.CClass`/`.CMacro`) via `aEl.closest('[data-uvm-src-map]')`, et retire `href` / `data-src-url` + ajoute `.uvm-src-link-disabled` (`pointer-events: none`) dans `.uvm-ver-absent-ghost`.
   - `find_symbol_src_by_ver()` et `collect_toplevel_funcs_for_file()` résolvent les fonctions/tâches hors-classe sur les 10 versions (`uvm_init`, `get_core_state`, `set_config_*`).
4. **Parseur prose `uvm_prose_bridge.py` & CSS `.CBody ol[type="a"]`** :
   - Prise en charge des en-têtes `NODOCS`, `~mono~`, `<xref>`, macros SV à backtick unique (`_SV_MACRO_RE`), tableaux pipe GFM, blocs `|` préformatés (`<pre>...</pre>` sans `<code>` imbriqué avant `modernize_code_blocks`), listes `a) b) c)` en ligne et multi-lignes, et compteur CSS dédié `counter(alpha-list, lower-alpha) ") "` sans règle `[type="A"]` concurrente.
5. **Hygiène Index A-Z & Test Runner** :
   - Fusion des `symbols_index` (`type`, `enum`, `constant`, `variable`, `port`) des 10 bases AST dans `searchIndex`, réattachement de `attachSidebarListeners()` sur `#az-show-all-btn`, et évitement du motif `//` devant `{` sur une même ligne JS.
6. **Filtrage Strict des Recherches par Version Active (`build_docs.py`, `rag_engine.js`, `app.js`)** :
   - *Piège* : les fonctions globales/top-level ajoutées en IEEE 1800.2 (ex. `uvm_init`, `get_core_state`, `uvm_string_to_verbosity` dans `uvm_globals.svh`) et extraites via `DOC_HEADINGS_MAP` ne figuraient pas dans `OVERLAY_IDX.methods` (indexé par `Classe::méthode`) et recevaient par défaut `vm = 1023` (`all_mask`), polluant la recherche UVM 1.2 ; côté RAG, `resolveInheritedMatches()` ne vérifiait pas `isChunkAllowedInVersion()` sur les chunks ancêtres/cibles.
   - *Solution* : conservation de `data-uvm-vm` (`_doc_vm`) sur les entrées issues de `DOC_HEADINGS_MAP`, résolution des fonctions top-level via `OVERLAY_IDX.collect_toplevel_funcs_for_file(...)` dans `build_docs.py`, garde `isChunkAllowedInVersion()` dans `resolveInheritedMatches()` et `formatConsolidatedResults()` (`js/rag_engine.js`), et filtrage `isItemInActiveVersion()` sur `cachedAllowedAugmentedSymbols` dans `js/app.js`.

---

---

## 53. Unification des Renderers 1.2 / 1800.2, Infobulles Éphémères & Exploitation des Markdown `uvm-versions/*/` (`uvm_version_overlay.py`, `build_docs.py`, `uvm_release_docs.py`, `build_release_notes.py`, `page_common.js`)

### Les Symptômes Observés
1. **Divergence visuelle entre pages générées 1.2 (AST/orphelines) et 1800.2** : des implémentations parallèles dans `build_docs.py` (`_render_ast_method_entry`, `_render_ast_class_block`, boucle de `generate_orphan_doc_pages`) et `uvm_version_overlay.py` (`_render_added_method_block`, `_render_class_block_unified`) provoquaient des écarts sur les prototypes, l'ordre et la structure de `ContentsSummary` (placement avant/après `.CBody`, absence du titre de page `<tr class="SMain">` sur les pages synthétisées).
2. **Tooltips natifs lents et peu lisibles sur les badges `@uvm-*` et de cycle de vie** : l'attribut `title` seul imposait un délai navigateur d'~1 seconde et ne fonctionnait pas au clic/clavier.
3. **Données riches ignorées dans `uvm-versions/*/`** : les fichiers `DEVIATIONS.md` (écarts officiels IEEE 1800.2), `README.md` (tableaux d'errata Mantis et notes de release) et `compat/README.md` (`uvm_compat_pkg`) n'étaient ni indexés ni exposés dans le portail.

### Les Solutions Appliquées
1. **Single Source of Truth de rendu (`uvm_version_overlay.py` + `build_docs.py`)** :
   - Extraction de `_is_internal_symbol`, `_render_undocumented_notice`, `_render_internal_collapsible`, `render_method_block` et `render_class_summary_box` dans `uvm_version_overlay.py`, réutilisés directement par `build_docs.py` (y compris `generate_orphan_doc_pages` qui délègue à `_render_ast_class_block`).
   - `ensure_multi_class_contents_summary()` place `.Summary.ContentsSummary` juste après le `.CBody` de `#MainTopic` et injecte `<tr class="SMain">` pour le titre de la page lorsqu'il diffère du premier nom de classe.
2. **Badges cliquables à infobulle éphémère (`js/page_common.js`, `css/style.css`)** :
   - `initBadgeTooltips()` intercepte par délégation tous les badges explicatifs (`.badge-ieee`, `.badge-accellera`, `.badge-contrib`, `.badge-compat`, `.badge-deviation`, `.uvm-ver-badge-inline`, `.uvm-ver-ghost-pill`, `.badge-internal`, `.badge-override`, `.badge-subclass`, `.mig-badge-removed`), bascule `title` vers `data-badge-tip` + `aria-label` pour supprimer le double tooltip natif, et affiche `.uvm-badge-popover` pendant 4,5 s (avec pause au survol et fermeture sur `Échap`/clic extérieur/scroll).
3. **Pipeline Markdown `uvm_release_docs.py` & `build_release_notes.py`** :
   - Extraction des **63 correctifs Mantis**, **36 déviations IEEE** (indexées sur **35 symboles canoniques** via `data-uvm-dev-map` et badge cliquable `IEEE Deviation`), et du guide `uvm_compat_pkg` (`compat/README.md`) dans `migration_guide.html`, avec page dédiée `release_notes.html` (`#/release-notes`) incluant les ressources `CONTRIBUTING.md` / `DEVELOPMENT.md`.

---
