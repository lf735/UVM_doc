# AST Parsing, NaturalDocs Modernization & Inherited Members



## Le Piège de la Modernisation du HTML Hérité (Natural Docs 2014)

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
Dans [`scripts/build_docs.py`](../../../../scripts/build_docs.py) :
- **Passe 1** : Pré-scan de l'ensemble des 146 fichiers pour dresser le dictionnaire complet de correspondance `(fichier, ancre) -> id_normalisé`.
- **Passe 2** : Réécriture systématique dans le code HTML statique :
  - Chaque titre reçoit son identifiant propre : `id="doc-nav-item-4" data-anchor="uvm_component.build_phase"`.
  - La balise d'origine conserve `name="..."` et reçoit `id="..."` pour préserver la rétrocompatibilité des liens profonds.
  - Tous les liens intra-pages et inter-pages sont réécrits avec leur `data-target-id` exact.

---

## Pièges de Structuration des Données Héritées & Parsing Multi-Sujets

### La Confusion entre "Contents" et "Summary"
- **Symptôme** : Dans les fichiers multi-classes (ex. `uvm_port_base-svh.html`, `uvm_callback-svh.html`, 53 fichiers au total), cliquer sur "Summary" dans le sommaire scrollait vers une table intitulée `Contents` (la liste des classes du fichier), tandis que les véritables tables de méthodes des classes étaient écrasées ou confondues.
- **Cause racine** : NaturalDocs génère la même classe CSS `<div class=Summary>` pour la table récapitulative des contenus du fichier (`<div class=STitle>Contents</div>`) et pour les résumés des méthodes de chaque classe (`<div class=STitle>Summary</div>`). Un simple remplacement global par chaîne de caractères dans `build_docs.py` attribuait le même identifiant dupliqué `id="doc-nav-summary"` à toutes ces tables !
- **Solution pérenne** :
  1. Inspecter le contenu textuel réel de chaque `<div class="STitle">` lors du parsing Python.
  2. Assigner des identifiants et des classes CSS spécifiques et uniques :
     - Table globale de fichier : `id="doc-nav-contents" data-anchor="Contents"` avec classe `.ContentsSummary`.
     - Tables de résumés par classe : `id="doc-nav-summary-{topicId}" data-anchor="Summary-{topicId}"` avec classe `.ClassSummary`.
  3. Mettre à jour `extract_doc_headings()` pour enregistrer séparément l'ancre `Contents` et l'ancre `Summary` dans l'arbre documentaire.

### Le Double Échappement des Entités HTML dans les Menus et Listes
- **Symptôme** : Des titres comme `TLM Generic Payload &amp; Extensions` ou `What&rsquo;s Changed` s'affichaient avec leurs entités HTML littérales dans le menu de gauche et les info-bulles.
- **Cause racine** : `menu.html` et les fichiers HTML NaturalDocs stockaient déjà du texte contenant des entités HTML (`&amp;`, `&rsquo;`). Côté frontend, les fonctions d'affichage et de surbrillance (`highlightMatch()`) appelaient à leur tour `escapeHtml(text)`. Le `&` de `&amp;` était ainsi ré-échappé en `&amp;amp;`, produisant un double échappement visible.
- **Règle d'or** :
  - **Toutes les chaînes extraites de HTML lors du build doivent être normalisées en texte brut** via `html.unescape()` avant d'être insérées dans les structures de données JSON / JS (`search_data.js`).
  - Le frontend peut alors appliquer sereinement son propre échappement XSS (`escapeHtml`) au moment du rendu sans risque de double échappement.

### Récursion Infinie des Iframes par Clics Relatifs
- **Symptôme** : Cliquer sur le logo ou le lien racine d'un fil d'Ariane (`doc-breadcrumbs`) à l'intérieur d'une page de documentation ouvrait une réplique complète du portail principal `index.html` à l'intérieur de la sous-iframe (mise en abyme).
- **Règle d'or** :
  - Pour tout lien renvoyant vers le shell de navigation ou la racine de l'application, toujours forcer la cible au niveau supérieur (`target="_top"`).
  - Côté contrôleur client (`doc_page.js`), intercepter les clics sur les éléments de fil d'Ariane racine pour communiquer avec le parent via `window.parent.postMessage({ type: 'openDocView', ... })` au lieu de laisser le navigateur résoudre l'URL localement dans l'iframe.

### Clarté Visuelle & État par Défaut des Cartes de Sous-Classes (`derived-classes-card`)
- **Symptôme** : L'injection de la liste des sous-classes polymorphiques sous le titre de chaque classe occupait un espace vertical important dès l'ouverture de la page, masquant la description et les méthodes principales.
- **Solution pérenne** :
  - Encapsuler la liste dans une carte stylisée discrète dotée d'une bordure latérale Google Blue (`.derived-classes-card`).
  - **Replier la carte par défaut** via la classe `.collapsed` (`display: none` sur la liste des pilules).
  - Fournir un en-tête cliquable (`role="button"`, `tabindex="0"`) avec un chevron rotatif animé et un gestionnaire d'événements clavier (`Entrée` / `Espace`) et souris.

### Précision du Routage Profond vers les Classes Dérivées
- **Symptôme** : Les pilules de sous-classes renvoyaient vers l'ancre générique `#doc-nav-main`. Si la classe cible partageait un fichier avec d'autres classes (fichiers multi-classes), le clic atterrissait en haut du fichier plutôt qu'au niveau du titre de la classe cible.
- **Solution pérenne** : Lors de la génération des pilules dans `build_docs.py`, consulter le dictionnaire global d'ancres `GLOBAL_DOC_ANCHOR_MAPS[doc_file]` pour pointer vers l'identifiant exact de la classe (`#doc-nav-item-X`) avec l'attribut `data-target-id`.

### Bouton de Copie d'Ancre Directe au Survol des Titres
- **Pattern moderne (Google Developer Docs)** : Les titres de rubriques et de méthodes affichent une icône de chaîne de lien au survol (`.doc-anchor-link-btn`).
- **Piège UX** : Si le clic effectue uniquement une copie dans le presse-papiers sans retour visuel, l'utilisateur doute de la prise en compte de l'action.
- **Solution** :
  1. Copie de l'URL complète avec le hash profond correspondant (`location.origin + location.pathname + '#' + targetId`).
  2. Remplacement temporaire (1,5 s) de l'icône par un checkmark vert accompagné d'un tooltip *"Link copied!"* avec classe `.copied`.

---

## Le Piège de la Duplication des Métadonnées sur les Pages Multi-Classes (`CSection` vs `CClass`)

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
2. Dans le script de compilation [`scripts/build_docs.py`](../../../../scripts/build_docs.py), la condition d'enrichissement évaluait :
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

## Écrasement des Classes et Symboles Majeurs par les Déclarations Anticipées SystemVerilog (`typedef class`)

### Le Symptôme Observé
> *"Dans l'index des classes, `uvm_component`, `uvm_barrier`, `uvm_config_db` ou `uvm_factory` sont introuvables ou classés comme des types."*  
> 44 classes fondamentales de l'architecture UVM disparaissaient de l'index des classes et pointaient vers de mauvais fichiers ou mauvaises lignes dans le code source.

### L'Anatomie du Piège
En SystemVerilog, l'instruction `typedef class <nom>;` est une déclaration anticipée (*forward declaration*) permettant de déclarer des pointeurs de classes avant leur définition complète.
Dans [`scripts/build_docs.py`](../../../../scripts/build_docs.py), l'expression régulière chargée de détecter les typedefs était :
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

## Extraction de Commentaires Sources, APIs JS Manquantes et Imports CI Python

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

## Le Piège de l'Agrégation des Méthodes Héritées & Performance DOM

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

## Le Piège du Remplacement Naïf `replace('</table>', ..., 1)` sur HTML NaturalDocs (`build_docs.py`)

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
