# Detailed Post-Mortems & Technical Traps (uvm-rag-and-examples-studio)

## 9. Architecture RAG Client-Side (Embeddings Vectoriels & Transformers.js)

### 9.1 Découpage Sémantique Enrichi (*Contextual Retrieval*)
- Pour un corpus technique structuré (comme la documentation de l'IEEE 1800 UVM), un découpage naïf en blocs de caractères détruit le sens (signatures tronquées, méthodes isolées de leur classe).
- **Règle** : Chaque segment doit être injecté d'un en-tête contextuel :
  `[UVM 1.2 Method] [{class_name}::{method_name}] Class: {class_name}. Category: {category}.`
  Cela permet aux modèles d'embedding de comprendre immédiatement le contexte parent sans devoir augmenter artificiellement la taille du chunk.

### 9.2 Calcul Vectoriel Instantané en TypedArrays
- Pour 2 500 segments et un vecteur de dimension 384 :
  - Stocker les données sous forme de fichier binaire brut `Float32Array` contigu (`rag_embeddings.bin`) ne pèse que 3,8 Mo (contre > 15 Mo en JSON textuel).
  - Le chargement en mémoire se fait via `new Float32Array(arrayBuffer)` en 0 ms.
  - Le produit scalaire (similarité cosinus) sur 2 500 vecteurs en JavaScript s'exécute en **moins de 3 millisecondes** grâce aux optimisations SIMD des moteurs V8 modernes.

### 9.3 Gestion du Cycle de Vie Mémoire (RAM vs Disque)
- Les modèles WASM/ONNX peuvent rapidement consommer 60 à 150 Mo de RAM dans le processus du navigateur.
- **Règle** : Dissocier strictement le stockage persistant sur disque (géré par la `Cache API`) de l'instance en mémoire vive (RAM).
  - La RAM du modèle est libérée dès la fermeture de la modale de recherche ou après 3 minutes d'inactivité via `session.release()`.
  - Au rechargement, le modèle se réinstancie depuis le cache disque local sans aucun appel réseau.

### 9.4 Extraits Intelligents (*Smart Snippets*) sans Surcharge
- Plutôt que d'exécuter un modèle NLP lourd pour générer des résumés, le système découpe le segment en phrases via regex et calcule la densité de pertinence textuelle uniquement sur le **Top 10** des résultats au moment de l'affichage (< 2 ms).

---

---

## 29. Recalibrage du Visual Flow Stepper, Synchronisation des Logs et Animations Visuelles

### Le Symptôme Observé
> *"Le Visual Flow Stepper est générique et déconnecté du but réel du test ; de plus, la ligne de log concernée n'est pas mise en évidence dans le terminal."*

### L'Anatomie du Piège
1. **Des étapes génériques et redondantes** : Tous les tests affichaient la même séquence standard (`build_phase` → `connect_phase` → `run_phase`) qui masquait l'intention spécifique du test (ex. blocage sur FIFO pleine à 10 éléments ou calcul de `drain_time`).
2. **Console de logs monolithique** : Le bloc `<pre id="terminal-body">` contenait du texte brut continu. Sans segmentation en éléments individuels `.term-line`, il était impossible de cibler, centrer ou surligner une ligne précise lors du passage d'étape.
3. **SyntaxError silencieux sur les f-strings Python** : L'ajout de logs réalistes contenant des accolades SystemVerilog (`data='{DE, AD, BE, EF}'`) dans une f-string a provoqué une erreur de compilation Python.

### La Solution Appliquée
1. **Scénarios calibrés par pilier + Animations conceptuelles** : Refactorisation en *Test Scenario Walkthrough* sur les 5 piliers clés (`phasing`, `objections`, `fifo`, `tlm2`, `ral`), enrichi d'animations CSS/JS synchronisées (jauge FIFO 10 slots avec back-pressure, diagramme Gantt avec drain-time, navette TLM-2 4-phases, pipeline RAL Register→Adapter→Bus→Mirror, arbre hiérarchique top-down/bottom-up) et de boutons d'action *Jump to Code* / *Jump to Terminal Log*.
2. **Segmentation et surbrillance de lignes de terminal (`initSimulationConsole`)** : Découpage dynamique du flux brut en éléments `.term-line` typés (`line-info`, `line-warning`, `line-error`), suivi d'une recherche exacte et par jetons dans `scrollToHighlightedLog()` qui applique `.term-line-highlight` et centre la ligne dans la console.
3. **Placement ergonomique en fin de page** : Positionnement du *Test Scenario Walkthrough* tout en bas de la page (après le code et la console de simulation) afin de préserver la lecture naturelle : *Notes Sources → Topologie → Code → Logs → Scénario Interactif*.

---

---

## 36. Le Piège du `scrollIntoView()` sur les Onglets du Code Studio & Stabilité du Walkthrough

### Le Symptôme Observé
> *"Lors de certaines transitions d'étapes dans le Test Scenario Walkthrough, la page saute brutalement vers le Code Studio ; de plus, les schémas se redimensionnent selon leur contenu et les animations sont trop rapides ou bouclent à l'infini."*

### L'Anatomie du Piège
1. **Saut vertical via `studioTabs[idx].scrollIntoView()`** : Lorsque `renderStep()` changeait de fichier cible via `switchFileTab()`, `studioTabs[idx].scrollIntoView(...)` dans `js/page_common.js` faisait scroller **tous les ancêtres scrollables, y compris `window`**, arrachant l'utilisateur hors du Walkthrough.
2. **Instabilité dimensionnelle des modèles** : Les badges et nœuds (`.anim-actor`, `.tlm2-node`, `.phasing-badge-box`, `.anim-obj-drain-status`, `#step-active-desc`) n'avaient pas de largeurs/hauteurs minimales fixes et utilisaient `transform: scale()` sur les pulses, provoquant un redimensionnement continu entre étapes.
3. **Accessibilité & Lecture** : Les étapes étaient des `<div>` non focusables en scroll horizontal caché, sans légende de couleurs ni arrêt en fin de cycle (`Play`).

### La Solution Appliquée
1. **Scroll horizontal isolé (`js/page_common.js`)** : `switchFileTab()` utilise désormais `studioTabBar.scrollTo({ left: targetLeft, behavior: 'smooth' })` sans jamais déplacer `window`.
2. **Walkthrough accessible, légendé et stable (`page_builder_common.py`, `js/example_page.js`, `css/style.css`, `scripts/templates/animations/*.html`)** :
   - Étapes converties en `<button type="button" role="tab">` en grille responsive avec navigation clavier (`Flèches`, `Home`, `End`) et compteur `1 / N`.
   - Largeurs/hauteurs verrouillées sur `.scenario-anim-section`, les 5 modèles et `#step-detail-card`, avec légendes de couleurs `.anim-legend`.
   - Transitions ralenties (`0.55s–0.95s`, échelonnement FIFO `65 ms` / Phasing `95 ms`) et lecture automatique en **cycle unique** (`3,8 s` par étape, arrêt via `stopAutoPlay()` à la dernière étape).

---

---

## 38. Le Piège des Sources d'Exemple Synthétiques (`srcdoc` / `exfile`) vs Pages `src_view/examples/` Réelles

### Le Symptôme Observé
> *"Ouvrir un fichier depuis un exemple doit l'afficher dans une vue source standard (avec Split View sur grand écran, switch de vue sur mobile, et mise à jour d'URL identique aux `src_view/` classiques)."*

### L'Anatomie du Piège
1. **Dérive des cas particuliers (`srcdoc` + `?exfile=...`)** : Injecter le code d'un exemple dans `srcFrame.srcdoc` avec un paramètre d'URL spécifique `&exfile=` cassait le rechargement, les ancres `#L...`, la vue mobile (`#/src/...`) et la synchronisation lors du changement d'onglet dans le Code Studio.
2. **Extraction du nom de fichier polluée par l'icône d'onglet** : `#zip-payload` stockait son JSON dans l'attribut `data-zip` (et non `textContent`). Le fallback lisait `.studio-tab.textContent.trim()`, produisant `"📄test.sv"` au lieu de `"test.sv"`.

### La Solution Appliquée
1. **Génération statique unifiée (`scripts/build_examples.py`, `scripts/page_builder_common.py`)** : Chaque fichier des 39 suites d'exemples possède désormais sa propre page HTML sous `src_view/examples/<catégorie>/<exemple>/<fichier>.html` générée via `render_source_viewer()` (sans badges redondants de lignes/taille).
2. **Routage standard (`js/example_page.js`, `js/app.js`)** : Le popover de la bannière (`.banner-files-popover`) envoie `openSourceView` et les onglets du Code Studio envoient `studioFileChanged` en mode `split` avec l'URL canonique `src_view/examples/...`. Les URLs suivent exactement `#/split?doc=...&src=examples/...` et `#/src/examples/...`.
3. **Lecture fiable du nom de fichier (`js/example_page.js`)** : Lecture prioritaire de `data-zip`, puis `.file-code-pane[data-filename]`, puis `.tab-name` / `title` sur `.studio-tab`.

---

---

## 43. Le Piège du RAG Plat & des Heuristiques Non Calibrées sur Documentation POO (`build_rag_embeddings.py`, `rag_engine.js`)

### Le Symptôme Observé
> *"Un RAG plat sur HTML NaturalDocs rate l'héritage POO ; inversement, des priors additifs trop agressifs, des `context_header` surchargés ou l'indexation de `docs_view/index/` dégradent fortement la pertinence des résultats."*

### L'Anatomie du Piège
1. **Pollution par `docs_view/index/`** : Sans exclusion explicite du dossier `index/`, les 26 pages d'index alphabétiques (`Classes.html`, `Ports.html`, `General*.html`...) contenant tous les noms de symboles de la librairie obtenaient un score lexical maximal (`1.0`) et remontaient dans le Top 5.
2. **Désynchronisation AST sur classes paramétrées (`uvm_driver#(REQ,RSP)`)** : Extraire l'ancre HTML brute sans supprimer `#(...)` empêchait la correspondance avec les clés canoniques de `data/uvm_source_database.json` (`uvm_driver`), laissant `chunkId: null` dans `data/rag_graph.json`.
3. **Dilution et troncature à 256 tokens** : Injecter 15 APIs et des en-têtes verbeux avant `[Intents]` poussait le contenu sémantique au-delà de la limite de tokens de `all-MiniLM-L6-v2` et faisait matcher des exemples intégrés (`apb`, `ubus`) devant la classe exacte recherchée.
4. **Faux positifs du routeur `INHERITED_MEMBER`** : Déclencher la résolution d'héritage dès qu'un mot de la question figurait dans les 888 noms de méthodes (`register`, `type`, `configure`, `set`, `get`) déroutait des questions conceptuelles (*"How to register a factory type override in uvm_test?"*).
5. **Priors additifs surdimensionnés & détails UI** : Ajouter `+0.20`/`+0.28` à des scores cosinus compris entre `0.3` et `0.7` propulsait des overviews/exemples peu pertinents devant les classes exactes. Côté UI, `padding: 0 0.15rem` sur `.rag-highlight` créait un espace visuel après les mots surlignés, et l'absence de `?v=...` maintenait les anciens scripts/JSON en cache.

### La Solution Appliquée (`scripts/build_rag_embeddings.py`, `js/rag_engine.js`, `js/app.js`, `css/style.css`, `index.html`)
1. **Nettoyage & normalisation AST** : Exclusion de `docs_view/index/`, suppression du chrome NaturalDocs (`Source: src/...`, `On this page Collapse all`), normalisation des noms paramétrés (`re.sub(r'\s*#\(.*$', '', ...)`), `context_header` compact plaçant `[Intents]` en tête, et tri de `relatedExamples` par spécificité.
2. **Calibrage du routeur & du reranking** : Filtrage des verbes anglais génériques (`GENERIC_METHOD_WORDS`) dans `classifyIntent()`, saturation lissée du BM25 multi-champs (`title: 6.0`, `coveredApis: 0.65`), **Exact Target Class Boost** (`+0.12` / `+0.22`), priors modérés (`+0.08` / `+0.12`) et diversification Top-5 conditionnée par un plancher (`>= 0.62 * topScore`).
3. **Context Bundles & UI** : Affichage de la chaîne d'ancêtres (`Extends: ...`), de la signature, des badges déplacés dans la colonne de droite, des liens croisés (exemples/macros/classes liées), suppression du `padding` horizontal sur `.rag-highlight`, et cache-busting `?v=2.3`.

---

---

## 47. Le Piège du Pas à Pas Ligne par Ligne, du Simulateur Symbolique UVM et du Rendu Markdown (`uvm_sim_trace.py`, `example_page.js`, `build_examples.py`)

### Les Symptômes Observés
1. **Logs génériques et faux `UVM_FATAL [NOVIF]`** : 34 des 39 exemples affichaient un log générique ; un simple extracteur regex émettait les gardes d'erreur (`if (!uvm_config_db::get(...)) uvm_fatal("NOVIF")`), cassait `$sformatf(...)` multi-lignes, mélangeait `raise_objection` avant `run_phase()` et polluait la console avec `[PH_TRACE]`/`[OBJTN]`.
2. **Traceur pas-à-pas bloqué ou désordonné** : `getFileLinesMap()` cherchait `tr[data-line]` alors que `data-line` est sur `<td class="ln">` (le `<tr>` porte `id="L..."`), les conditions `if`/`else` et boucles étaient parcourues linéairement, `.code-step-marker` créait une 2e ligne dans une gouttière de `45px`, et `stepper-sticky-bar` se superposait à `#search-nav-bar`.
3. **Markdown tronqué dans les notes sources** : `python-markdown` ignorait les listes collées aux paragraphes ou imbriquées avec 2-3 espaces.

### Les Solutions Appliquées
- **Mini-simulateur symbolique UVM ([uvm_sim_trace.py](file:///c:/Users/uf755lfr/Perso/UVM_doc/scripts/uvm_sim_trace.py))** : parseur AST-lite multi-lignes (flush sur macros `` `uvm_* `` sans `;`), `BUILTIN_UVM_PARENTS`, résolution du test racine (`+UVM_TESTNAME` / `run_test`), roue temporelle coopérative unifiée (`self.pq`) avec `#delay` (y compris `#15 stmt;` via `SeqNode` et unités `1us`), `fork/join/join_any/join_none`, FIFO `put`/`get`/`peek`, évaluation de `$sformatf`/`$psprintf`, `$urandom`/`$urandom_range`, arithmétique via `ast.parse` et `get_name()`/`set_name()`, et suppression des branches d'erreur sur le chemin nominal.
- **Séparation Console vs Walkthrough ([build_examples.py](file:///c:/Users/uf755lfr/Perso/UVM_doc/scripts/build_examples.py), [example_page.js](file:///c:/Users/uf755lfr/Perso/UVM_doc/js/example_page.js))** : seuls les vrais messages (`RNTST`, `` `uvm_info ``, `$display`) vont dans `#terminal-body`, tandis que les jalons `phase`/`objection` sont tissés dans `executionTrace` sans vol de focus sur les logs.
- **Barre flottante & UI ([page_builder_common.py](file:///c:/Users/lf-pc/UVM_doc/scripts/page_builder_common.py), [app.js](file:///c:/Users/lf-pc/UVM_doc/js/app.js), [css/style.css](file:///c:/Users/lf-pc/UVM_doc/css/style.css))** : barre flottante iconique (`#stepper-sticky-bar`) avec décalage dynamique `.has-search-pilot` via `postMessage`, gouttière élargie à `58px` avec `.code-step-marker` en `position: absolute`, et réinitialisation (`resetStepperMode`) ramenant à la première ligne exécutable.
- **Rendu Markdown natif** : adoption directe de `markdown-it-py` (`MarkdownIt("commonmark", {"breaks": True, "html": True}).enable(["table", "strikethrough"])`) dans `build_examples.py`, avec styles CSS natifs pour `h1`–`h4`, `ul`, `ol`, `blockquote`, `pre` et `table` sous `.source-notes-body`.

---

---
