# Performance, CSS Hygiene, JS Safety & Lighthouse / WCAG



## Le Piège de Performance de la Recherche Latérale (`renderAlphabeticalIndex` & Attachement DOM)

### Le Symptôme Observé
> *"Lorsque l'utilisateur tape une recherche dans le menu de gauche, la page freeze."*

### L'Anatomie du Piège
1. **Explosion combinatoire de l'index A-Z** : Au premier caractère tapé dans l'onglet A-Z, `renderAlphabeticalIndex()` appelait `getAugmentedSearchIndex()` (~30 000+ entrées avec héritage), re-filtrait tout par type, triait avec `localeCompare()` (très lent sur >20 000 éléments), puis injectait **des dizaines de milliers de nœuds `<a>` d'un seul coup** dans `sidebarContent.innerHTML`.
2. **Réattachement massif d'écouteurs** : À chaque frappe (toutes les 150 ms), `attachSidebarListeners()` exécutait plusieurs `querySelectorAll` et attachait un `addEventListener('click')` individuel sur chaque élément rendu.
3. **Parcours redondant de l'arborescence source** : `renderSourceTree()` appelait récursivement `hasMatch()` à chaque niveau de dossier sans mémoïsation.

### La Solution Appliquée (`js/app.js`)
1. **Plafonnement DOM & cache d'index** : Mise en cache des listes filtrées par type (`cachedAllowedBaseSymbols` / `cachedAllowedAugmentedSymbols`), remplacement de `localeCompare` par une comparaison directe `<` / `>`, et limitation du rendu initial à **200 résultats** (`MAX_INDEX_RENDER = 200`) avec un bouton *« Show all (N) »* pour charger le reste à la demande.
2. **Délégation d'événements unique** : `bindSidebarDelegation()` attache un seul écouteur `click` sur `#sidebar-content` au lieu de milliers d'écouteurs par rendu.
3. **Parcours en une passe** : `renderSourceTree()` évalue les dossiers de manière ascendante (`childrenHtml`) et supprime `hasMatch()`, tandis que le debounce de `#sidebar-filter` passe à `200 ms`.

---

## Le Piège du Reset Global `* { margin: 0; padding: 0; }` sur les Listes à Puces (`.CBody`)

### Le Symptôme Observé
> *"Les bullet points sont affichés dans la marge."*

### L'Anatomie du Piège
Le reset CSS global `* { box-sizing: border-box; margin: 0; padding: 0; }` met à zéro le `padding-left` par défaut des navigateurs sur `<ul>` et `<ol>`. Comme `list-style-position` vaut `outside` par défaut et qu'aucune règle spécifique ne restaurait le retrait sur `.CBody ul` / `.CBody ol`, les puces des pages de documentation Natural Docs se retrouvaient projetées hors du bloc de texte, dans la marge gauche.

### La Solution Appliquée (`css/style.css`, `scripts/verify_shell_layout.py`)
- Ajout explicite de `padding-left: 1.5rem;`, `margin: 0.5rem 0 1rem 0;`, `list-style-type: disc;` / `decimal;` et d'un espacement de ligne sur `.CBody ul`, `.CBody ol`, `.CBody li` et les sous-listes imbriquées.
- Ajout d'une assertion de non-régression dans `scripts/verify_shell_layout.py` vérifiant la présence de `padding-left` sur `.CBody ul, .CBody ol`.

---

## Le Piège des Redéclarations `const`/`let` et de la Validation JS Uniquement Lexicale (`app.js`, `verify_js_syntax.py`)

### Le Symptôme Observé
> *"Uncaught SyntaxError: Identifier 'fullDoc' has already been declared (at app.js?v=2.3:878:11)"*  
> L'ensemble de l'application SPA (`index.html`) refusait de s'initialiser au chargement du navigateur, alors que toutes les suites de tests Python passaient au vert.

### L'Anatomie du Piège
1. **Résidu de patch dans `loadDoc()` (`js/app.js`)** : Lors de l'ajout de la gestion de `home.html` via `isHomeUrl(url)`, l'ancienne ligne `const fullDoc = normalizeDocUrl(url);` est restée juste au-dessus de `const fullDoc = isHomeUrl(url) ? 'home.html' : normalizeDocUrl(url);` (accompagnée d'un appel dupliqué à `recordRecentVisit('doc', fullDoc);`). En JavaScript strict/ES6+, redéclarer un identifiant `const` ou `let` dans le même bloc lève une `SyntaxError` bloquante à l'analyse du fichier avant même l'exécution de la première ligne.
2. **Angle mort des tests Python basés sur des regex** : Les vérifications existantes (ex. `verify_search_pilot.py`) contrôlaient uniquement l'équilibre des accolades/parenthèses (`{}` / `()`) et la présence de motifs textuels. Un fichier syntaxiquement invalide au sens V8 (redéclaration `const`/`let`, virgule manquante, mot-clé invalide) passait donc sans alerte.

### La Solution Appliquée (`js/app.js`, `scripts/verify_js_syntax.py`, `scripts/run_tests.py`)
1. **Correction de `loadDoc()`** : Suppression de la déclaration redondante `const fullDoc = normalizeDocUrl(url);` et de l'appel en double à `recordRecentVisit('doc', fullDoc);` dans `js/app.js`.
2. **Validation V8 systématique en CI et en local** : Création de `scripts/verify_js_syntax.py` (enregistré en première position dans `scripts/run_tests.py`), qui exécute :
   - `node --check` sur tous les fichiers `js/*.js` ;
   - `new vm.Script(...)` en une passe Node sur tous les bundles `js/doc_topics/*.js` ;
   - `new vm.Script(...)` sur tous les blocs `<script>` inline des pages HTML racines (`index.html`, `home.html`, `mobile_preview.html`, `uvm_database_explorer.html`).
   - En CI (`CI=true`), l'absence de `node` fait échouer immédiatement la suite afin de ne jamais valider silencieusement du JavaScript cassé.

---

## Audit Lighthouse & Optimisations Systémiques : Chargement Paresseux d'Iframe, Déduplication des Index JS/CSS, Reflows Forcés & Conformité WCAG (`index.html`, `app.js`, `page_builder_common.py`, `build_docs.py`, `style.css`)

### Les Symptômes Observés
1. **Poids réseau et CPU excessifs en mode documentation (`mode-docs`)** : l'audit Lighthouse sur `http://localhost:8000/#/doc/base/uvm_object-svh.html` relevait **6 663 KiB** transférés, **892 KiB** de JS non minifié, **420 ms** de ressources bloquant le rendu et un reflow forcé de **16,1 ms** dans `js/app.js`.
2. **Échecs d'accessibilité Lighthouse (scores à `0`)** : `meta-viewport` (`user-scalable=no`), `list` (`<div>` enfant direct d'un `<ul>` dans l'arbre de navigation) et `color-contrast` (`--text-subtle: #80868b`).
3. **Piège de désynchronisation Générateur Python vs HTML généré lors d'un revert partiel** : si un revert restaure les fichiers HTML (`src_view/`, `examples_view/`) et `js/page_common.js` sans restaurer `scripts/page_builder_common.py` (`render_code_container`, `render_code_studio`, `render_source_viewer`) ni `css/style.css` (`#monaco-editor-pane { display: none; }`), les tests passent sur les HTML existants mais échouent dès la régénération suivante (`python scripts/build_docs.py`).

### L'Anatomie des Pièges
1. **Iframe `#src-frame` chargée à vide au démarrage** : dans `index.html`, `#src-frame` pointait en dur vers `src_view/comps/uvm_driver.svh.html#L44`. Même lorsque `#src-pane` était masqué (`mode-docs`), le navigateur chargeait et exécutait la page source complète et ses scripts en parallèle de `#doc-frame`.
2. **Re-parsing de `uvm_symbol_quick.js` (1 065 KiB) et double téléchargement de `style.css` (247 KiB)** :
   - `page_builder_common.py` injectait `<script src=".../js/uvm_symbol_quick.js" defer>` dans toutes les pages `docs_view/`, alors qu'en mode SPA `window.parent.UVM_SYMBOLS` est déjà chargé par `index.html`.
   - `index.html` chargeait `css/style.css?v=2.3` tandis que `home.html` et `docs_view/` chargeaient `css/style.css` (sans query string), contournant le cache HTTP et téléchargeant deux fois les 247 KiB de CSS.
3. **JSON indenté dans `js/search_data.js` et scripts synchrones** : `json.dumps(payload, indent=2)` ajoutait ~584 KiB d'espaces/sauts de ligne dans `search_data.js`, chargé sans `defer` dans `index.html`.
4. **Reflow synchrone dans `resetShellScroll()`** : `document.querySelectorAll('.app-layout, .app-viewport, .pane')` suivi d'une lecture `el.scrollTop` / `el.scrollLeft` était exécuté à chaque événement `scroll`.
5. **Enfant `<div>` direct dans `<ul class="nav-group-items">`** : dans `renderGroupItemsHtml()` (`js/app.js`), les sous-groupes (`item.type === 'group'`) émettaient `<div class="nav-group">` directement dans `<ul>` sans `<li>` englobant.

### Les Solutions Appliquées
1. **Chargement paresseux d'`#src-frame` (`index.html`, `js/app.js`)** : initialisation sur `src="about:blank" data-default-src="src_view/comps/uvm_driver.svh.html#L44"` et chargement différé dans `setViewMode()` uniquement à l'entrée en mode `split` ou `source`.
2. **Partage en 0 ms de `UVM_SYMBOLS` sur `docs_view/` (`scripts/page_builder_common.py`)** : `uvm_symbol_quick.js` n'est injecté statiquement que sur les pages contenant `#monaco-editor-pane` ; les pages `docs_view/` lisent `window.parent.UVM_SYMBOLS` (ou chargent le script à la demande en mode autonome via `ensureUvmSymbolsLoaded()`).
3. **Compactage de `js/search_data.js` (-584 KiB), `defer` et déblocage du rendu (`scripts/build_docs.py`, `index.html`)** :
   - Passage à `json.dumps(payload, separators=(',', ':'))` (**1 758,6 KiB** au lieu de **2 343,0 KiB**).
   - Ajout de `defer` sur tous les scripts de fin de `<body>` dans `index.html`, chargement non-bloquant de Google Fonts (`media="print" onload="this.media='all'"`) et uniformisation de `href="css/style.css"`.
4. **Élimination du reflow forcé (`js/app.js`)** : `resetShellScroll(ev)` inspecte uniquement `ev.target` au lieu de parcourir tous les panneaux du shell via `querySelectorAll`.
5. **Conformité WCAG AA & HTML (`index.html`, `home.html`, `page_shell.html`, `js/app.js`, `css/style.css`)** :
   - Suppression de `maximum-scale=1.0, user-scalable=no` sur `<meta name="viewport">`.
   - Encapsulation des sous-groupes `.nav-group` dans `<li style="list-style:none;">` au sein de `<ul class="nav-group-items">`.
   - Ajustement de `--text-subtle` (`#5f6368` en thème clair, `#9aa0a6` en thème sombre, ratio > 4.5:1).
6. **Règle d'or de cohérence du pipeline de build** : toute modification de l'architecture des conteneurs de code doit être synchronisée simultanément sur les 5 couches (**`scripts/page_builder_common.py` → `python scripts/build_docs.py` → `css/style.css` → `js/page_common.js` → `python scripts/run_tests.py`**).

---

## Audit Lighthouse Desktop/Mobile, CLS `content-visibility`, Reflow `setViewMode()` & Lazy-Loading `rag_engine.js` (`index.html`, `app.js`, `page_common.js`, `style.css`, `serve.py`)

### Les Symptômes Observés
1. **CLS à `0.134` sur `#MainTopic` et `#doc-nav-item-1`** après ajout de `content-visibility: auto; contain-intrinsic-size: auto 240px;` sur `.doc-main-content .CTopic`.
2. **Contraste insuffisant (`3.93 < 4.5:1`)** sur `#version-switcher-label` (`#1a73e8` sur `#e8f0fe`), faisant chuter Accessibility à `97`.
3. **Reflow forcé de `36.7 ms`** dans `js/app.js` (`setViewMode()` lisant `window.innerWidth` juste après `renderSidebar()`) et **TBT mobile de `1 730 ms`** dans `page_common.js` (`initAll()` synchrone).
4. **Condition de course + `ReferenceError`** lors du passage en lazy-loading de `js/rag_engine.js` (`updateRagContextBadge()` inexistant au lieu de `updateRagVersionBadge()`, et clics sur `#modal-search-ai` avant la fin du chargement).

### Les Solutions Appliquées
1. **`content-visibility: auto` restreint au bas de page** : conservé uniquement sur `.doc-main-content .inherited-methods-section` (CLS ramené à `0`).
2. **Contraste WCAG AA & `inert`** : `.version-switcher-btn` passé à `#174ea6` (clair) / `#8ab4f8` (sombre) ; modales gérées via `UvmAppUtils.syncModalBackgroundInert()` (Accessibility `100`).
3. **Zéro reflow & découpage TBT** : `cachedViewportWidth` mis à jour sur `resize`, `resetShellScroll()` regroupé dans `requestAnimationFrame`, et `initAll()` scindé via `setTimeout(..., 0)` pour les améliorations secondaires.
4. **Lazy-loading sûr de `rag_engine.js`** : `ensureRagEngineLoaded()` appelle `updateRagVersionBadge()`, et `handleAiToggle()` / `#modal-search-settings` attendent `await ensureRagEngineLoaded()`.
5. **Serveur local compressé** : `OptimizedHTTPRequestHandler` dans `scripts/serve.py` active `gzip` et `Cache-Control`.

---
