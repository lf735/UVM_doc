# Unified Code Studio, Sticky Gutters & Dual-Mode Monaco IDE



## L'Uniformisation des Conteneurs de Code (`src-code-container` & `studio-code-container`) : Factorisation Génération & Contrôleur Partagé

### Le Symptôme & Le Besoin Architectural
> *"Uniformise les éléments src-code-container et studio-code-container. Le but est d'avoir le plus d'uniformité et des fonctions et générations communes entre le code studio et le src-pane."*  
> Historiquement, la génération des pages de source (`src_view/`) et celle des studios d'exemples (`examples_view/`) s'étaient développées de manière disjointe :
> - `src_view` utilisait son propre script inline dans `build_docs.py`, générant `<div class="src-code-container">`, des balises Google Fonts CDN externes (en infraction avec la Règle 1), et incluait un script dédié `js/src_page.js` qui réimplémentait le thème, le surlignage et la copie.
> - `examples_view` s'appuyait sur `page_builder_common.py` avec `<div class="studio-code-container">` et `js/page_common.js`.

### L'Anatomie de la Solution
1. **Factorisation de la génération HTML (`scripts/page_builder_common.py`)** :
   - Introduction de `render_code_pane(table_html, pane_id, is_active, filename)` générant un panneau unifié `<div class="file-code-pane ...">`.
   - Introduction de `render_code_container(panes_html, container_id, extra_classes)` générant le conteneur unifié `<div class="code-container ...">`.
   - Introduction de `render_source_viewer(rel_path, code, rows, syms, doc_rel, root_rel)` s'appuyant directement sur `render_html_shell(..., is_full_page=True)`, éliminant 80 lignes de HTML codé en dur dans `build_docs.py` et garantissant une conformité 100% locale sans CDN.
2. **Contrôleur JavaScript Mutualisé (`js/page_common.js`)** :
   - `initCodeStudio()` devient le gestionnaire universel de visualiseur de code :
     - Prise en charge transparente des conteneurs multi-fichiers avec onglets (`.studio-tab-bar`) ET des conteneurs mono-fichiers (`.src-code-container`).
     - Copie du lien profond sur clic de numéro de ligne avec feedback visuel vert `✓` (1.2s), synchronisé avec l'URL parent (`#/src/...` ou `#/example/...`).
     - Bouton de copie unifié (`#btn-copy-code` / `#copy-src-btn`) extrayant le code depuis la mémoire (`filesList`), le textarea de secours (`#raw-source-text`), ou les cellules `.code`.
     - Saut vers ligne/symbole unifié (`scrollToLine(lineHashOrNum)`) avec centrage vertical fluide et gestion de défilement conteneur vs fenêtre.
     - Redirection autonome (iframe restore) unifiée prenant en charge `#/src/`, `#/example/` et `#/doc/`.
   - `js/src_page.js` est allégé en un simple délégué appelant `UVM_PAGE_COMMON.initAll()`.
3. **Harmonisation CSS (`css/style.css`)** :
   - Classe socle commune `.code-container` unifiant l'arrière-plan en `var(--code-bg)`, la gouttière en `var(--code-gutter-bg)`, et la typographie monospace `var(--font-mono)`.
   - Sélecteurs déroulants unifiés (`.studio-file-select` et `.sym-jump-select`) avec styles de focus et d'optgroup partagés.
4. **Validation Automatisée (`scripts/verify_code_containers.py`)** :
   - Nouveau script de vérification validant les 155 pages de `src_view/` et les 39 pages de `examples_view/` (16/16 tests PASS).

---

## Le Piège du Scroll Horizontal Global sur la Barre d'Outils (`position: sticky` vs Défilement Interne)

### Le Symptôme Observé
> *"la toolbar ne devrait pas bouger avec le scroll hiorizontal"*  
> Lorsque le code source contient de longues lignes (dépassant la largeur de la fenêtre ou du panneau source en mode `split`), faire défiler horizontalement pour lire la fin de ligne faisait glisser toute la barre d'outils (`.src-sticky-bar`) hors de l'écran vers la gauche, faisant disparaître les boutons d'action (Copier, Télécharger brut, sélecteur de symboles).

### Cause Racine
1. Dans l'architecture initiale de `src_view`, le défilement horizontal était géré au niveau de la fenêtre/body (`body.src-viewer-body { overflow-x: auto; }`).
2. La règle `position: sticky; top: 0;` ne fige l'élément que sur l'axe **vertical**. Lors d'un défilement horizontal du conteneur parent, l'élément sticky se déplace solidairement avec le scroll horizontal du document.

### Solution Architecturale Pérenne
1. **Verrouillage de la fenêtre / body (`overflow: hidden`)** :
   ```css
   html.src-page {
     height: 100%;
     overflow: hidden;
   }
   body.src-viewer-body {
     height: 100vh;
     max-height: 100vh;
     display: flex;
     flex-direction: column;
     overflow: hidden !important;
   }
   ```
2. **Barre d'outils fixe et pleine largeur (`flex: 0 0 auto`)** :
   ```css
   .src-sticky-bar {
     flex: 0 0 auto;
     width: 100%;
     box-sizing: border-box;
   }
   ```
3. **Délégation du défilement au conteneur de code (`.src-code-container`)** :
   ```css
   .src-code-container {
     flex: 1 1 auto;
     min-height: 0;
     overflow: auto;
     -webkit-overflow-scrolling: touch;
   }
   ```
   - L'ensemble du défilement (vertical ET horizontal) s'opère désormais **exclusivement à l'intérieur** de `.src-code-container`.
   - La barre d'outils reste 100% visible, parfaitement ancrée en haut, et insensible au défilement horizontal du code.
   - La barre de défilement horizontal apparaît directement au bas de la zone visible du panneau, sans forcer l'utilisateur à faire défiler des milliers de lignes de code pour l'atteindre.
4. **Recentrage horizontal sur saut de ligne (`scrollToLine`)** :
   Dans `page_common.js`, lors d'un saut vers une ancre de ligne (`#L123`) ou un symbole, le scroll horizontal est automatiquement réinitialisé à `left: 0` (`container.scrollTo({ top: targetScroll, left: 0, behavior: 'smooth' });`) pour garantir que le numéro de ligne et le début du code soient immédiatement sous les yeux de l'utilisateur.

---

## Le Piège de la Gouttière Défilante & Les Numéros de Lignes Pinned (`position: sticky; left: 0`)

### Le Symptôme Observé
> *"La barre avec les numéros de ligne devrait elle aussi rester fixe"*  
> Lors du défilement horizontal d'un fichier source ou d'un exemple contenant du code long, la colonne des numéros de ligne (`.ln`) défilait vers la gauche avec le code et disparaissait de la vue, empêchant de savoir sur quelle ligne on se trouvait.

### Cause Racine & Pièges Techniques CSS
1. Initialement, les cellules de numéros de ligne (`<td class="ln">`) avaient une position statique standard au sein de la table (`.sv-code-table`).
2. **Le piège de `border-collapse: collapse` avec `position: sticky`** :
   - Selon les spécifications W3C et les moteurs Chromium/Gecko, les bordures des tables collapsed appartiennent à la grille globale et non aux cellules individuelles. En conséquence, appliquer `position: sticky; left: 0;` sur un `<td>` dans une table avec `border-collapse: collapse` entraîne des artefacts de rendu, des bordures manquantes ou du clipping.
3. **Le piège de l'opacité et des états actifs / survol** :
   - Si la cellule sticky n'a pas un fond opaque explicite (`z-index: 10; background: var(--code-gutter-bg)`), le texte du code défilant passe visiblement sous les numéros de ligne, rendant le tout illisible.
   - Si les règles de survol et de ligne active ne ciblent pas les cellules individuellement (`tr:hover td`, `tr.active-line td`), la colonne `.ln` sticky ne reflète pas la couleur d'accentuation de la ligne active.

### Solution Architecturale Pérenne
1. **Passage de la table en `border-collapse: separate` sans espacement** :
   ```css
   .sv-code-table {
     border-collapse: separate;
     border-spacing: 0;
   }
   ```
2. **Gouttière sticky à gauche avec masque opaque et séparateur net** :
   ```css
   .sv-code-table .ln {
     position: sticky;
     left: 0;
     z-index: 10;
     background: var(--code-gutter-bg);
     border-right: 1px solid var(--border-color);
     box-shadow: 1px 0 0 var(--border-color);
   }
   ```
3. **Propagation des états de survol et de surlignage actif aux cellules** :
   ```css
   .sv-code-table tr:hover td {
     background-color: var(--code-hover-line);
   }
   .sv-code-table tr.active-line td {
     background-color: var(--code-active-line) !important;
   }
   .sv-code-table tr.active-line .ln {
     border-left: 3px solid var(--code-active-border);
   }
   ```
   Désormais, le code défile de manière fluide sous la gouttière des numéros de ligne, qui reste 100% visible, parfaitement lisible et ancrée à gauche aussi bien dans les 155 pages de sources (`src_view/`) que dans les 39 Code Studios d'exemples (`examples_view/`).

---

## Le Piège des Ligatures Typographiques dans le Code Source (`!=` transformé en `≠`)

### Le Symptôme Observé
> *"attntio, certaines suites de caractères sont transformées en un caractère unique (pe "!="). Dans le code il ne devrait pas y avoir ce genre de choses"*  
> Lors de la lecture du code, des opérateurs multi-caractères comme `!=`, `==`, `<=`, `>=`, `->` ou `=>` étaient fusionnés visuellement en un symbole typographique unique (par exemple `≠`, `≤`, `≥`, `→`).

### Cause Racine
1. Dans la pile des polices monospace (`--font-mono`), la police `"Cascadia Code"` (fournie par défaut sur Windows 10 et 11) était sélectionnée comme police de secours suite au retrait des polices Google Fonts externes.
2. `Cascadia Code` active par défaut les fonctionnalités OpenType de ligatures de programmation (`calt` - Contextual Alternates, et `liga` - Standard Ligatures).
3. Le code HTML généré contient bien les caractères bruts distincts (`<span class="sv-op">!=</span>`), mais le moteur de rendu du navigateur applique la ligature OpenType de la police, fusionnant visuellement `!` et `=` en `≠`.

### Solution Architecturale Pérenne
1. **Désactivation globale et stricte des ligatures en CSS** :
   ```css
   code,
   pre,
   kbd,
   samp,
   .code,
   .sv-code-table,
   .code-container,
   .studio-code-container,
   .src-code-container,
   .file-code-pane,
   .code-block-content,
   .sim-cmd-box,
   .terminal-body {
     font-variant-ligatures: none !important;
     font-feature-settings: "liga" 0, "clig" 0, "calt" 0, "dlig" 0 !important;
   }
   ```
   - `"calt" 0` désactive spécifiquement les alternatives contextuelles de programmation responsables de la fusion des opérateurs.
   - `"liga" 0` et `"clig" 0` désactivent les ligatures standard.
2. **Priorité aux variantes sans ligature dans la pile de polices** :
   ```css
   --font-mono: Consolas, "Cascadia Mono", "Roboto Mono", SFMono-Regular, Menlo, Monaco, monospace;
   ```
   - `Consolas` est positionné en première priorité sur Windows (police native sans ligatures).
   - `"Cascadia Mono"` (variante officielle sans ligatures de Cascadia) remplace `"Cascadia Code"`.
   - Tous les caractères de code (`!=`, `==`, `===`, `<=`, `>=`, `->`, `=>`) s'affichent désormais sous forme de glyphes séparés et littéraux, sans aucune altération visuelle.













---

## Architecture et Intégration d'Outils d'Éditeur de Code Hybrides

### Objectif
Transformer les conteneurs de visualisation de code statiques (`src_view/*.html` et `examples_view/*/*.html`) en véritables environnements de lecture et d'exploration de code typés IDE (type VS Code), combinant :
- Une réactivité instantanée à zéro dépendance (0 ms) par défaut.
- Des fonctionnalités avancées d'éditeur : Recherche intégrée dans le fichier (`Ctrl+F`), mise en évidence des occurrences (`Ctrl+D`), navigation vers la définition (`F12` / `Ctrl+Click`) et vers l'implémentation (`Ctrl+F12`), infobulle de survol avec signature et documentation UVM, saut de ligne (`Ctrl+G`), retour à la ligne automatique (`Alt+Z`).
- Une passerelle optionnelle vers un éditeur complet Monaco Editor (VS Code Web) chargé à la demande par CDN.

### Enseignements et Règles d'Ingénierie

1. **Recherche Intégrée DOM sans Corruption Syntaxique (`Ctrl+F`)** :
   - Le code SystemVerilog étant pré-coloré avec des balises imbriquées (`<span class="sv-keyword">`, etc.), découper naivement le HTML avec un `innerHTML` détruit les gestionnaires d'événements et corrompt la structure du DOM.
   - **Règle** : Utiliser `document.createTreeWalker(cell, NodeFilter.SHOW_TEXT)` pour parcourir uniquement les nœuds de texte réels, insérer des balises `<mark class="find-match">`, et restaurer les nœuds d'origine à la fermeture via `mark.replaceWith(...mark.childNodes); node.normalize();`.

2. **Dictionnaire de Symboles Compact pour Résolution Instantanée** :
   - Charger l'AST complet de 22 Mo en mémoire ralentirait le chargement de chaque page.
   - **Règle** : Pré-extraire via [`scripts/generate_quick_symbols.py`](../../../../scripts/generate_quick_symbols.py) un dictionnaire compact [`js/uvm_symbol_quick.js`](../../../../js/uvm_symbol_quick.js) (~440 Ko) contenant les classes, macros et méthodes clés avec leur fichier, ligne, signature et docstring.
   - Les résolutions `F12` et infobulles s'exécutent en moins de 1 ms sans aucune latence réseau.

3. **Approche Hybride : Performance Native + Monaco à la Demande** :
   - Monaco Editor pèse plusieurs mégaoctets et nécessite des workers web. Le charger systématiquement pour chaque fichier alourdirait l'expérience de lecture.
   - **Règle** : Fournir l'ensemble des outils IDE (Recherche, Définition, Surlignage, Quick Info) en pur JavaScript natif ultra-léger par défaut.
   - Un bouton dédié `[ ⚡ Monaco ]` permet de charger Monaco dynamiquement via son AMD Loader (`require.js`) uniquement lorsque l'utilisateur le demande explicitement, avec synchronisation du thème clair/sombre et de la ligne active.

4. **Résolution Multi-Niveaux (Local puis Global)** :
   - Lors d'un `Ctrl+Click` ou `F12` :
     1. Vérifier en priorité si le symbole est défini dans le fichier actif (recherche de `class`, `function`, `task`, `typedef`, `` `define `` dans les lignes courantes).
     2. Si absent, basculer sur le dictionnaire global `window.UVM_SYMBOLS` et naviguer vers le fichier source UVM correspondant via `postMessage({ type: 'openSourceView', url: ... })`.


---

## Effondrement de Hauteur du Conteneur avec Monaco Editor en Position Absolue

### Le Symptôme Observé
> *"La vue monaco sur code studio est invisible"*  
> Lors du clic sur le bouton Monaco dans un Code Studio d'exemple (`examples_view/*/*.html`), les panneaux de code natifs disparaissaient, mais l'éditeur Monaco était invisible (hauteur de 0 pixel).

### Cause Racine
1. Dans le Code Studio, `.studio-code-container` possède une règle CSS `max-height: 580px; position: relative; overflow: auto;`. La hauteur effective de la boîte est calculée dynamiquement en fonction de son contenu dans le flux standard (`.file-code-pane.active`).
2. Lors de l'activation de Monaco, le contrôleur masquait les panneaux avec `p.style.display = 'none'` et affichait `#monaco-editor-pane`.
3. `#monaco-editor-pane` étant en `position: absolute; inset: 0; height: 100%;`, il est extrait du flux normal du document.
4. N'ayant plus aucun enfant dans le flux normal (`display: none`), `.studio-code-container` s'effondrait instantanément à une hauteur calculée de **0 pixel**.
5. Monaco calculait donc `height: 100% of 0px = 0px` et s'initialisait dans un canevas invisible.

### Solution Appliquée
1. **Verrouillage de la hauteur du conteneur en mode Monaco** :
   - Mesure de la hauteur actuelle avant masquage des panneaux : `const targetHeight = Math.max(studioCodeContainer.offsetHeight, 520);`.
   - Application d'une classe `.monaco-active` et fixation explicite de `studioCodeContainer.style.height = targetHeight + 'px'`.
   - Règle CSS : `.studio-code-container.monaco-active { height: 580px; min-height: 480px; overflow: hidden !important; }`.
   - Monaco gère ainsi son propre défilement, sa minimap et son rendu sans effondrement.
2. **Double déclenchement du layout Monaco** :
   - Appel de `monacoEditorInstance.layout()` via `requestAnimationFrame` puis à `+80ms` pour garantir le calcul après recalcul du reflow CSS.
3. **Restauration à la désactivation** :
   - Réinitialisation de `studioCodeContainer.style.height = ''` et retrait de la classe `.monaco-active` pour restituer la hauteur automatique native du Code Studio.


---

## Architecture Duale de l'Éditeur de Code : Vue Classique par Défaut, Monaco à la Demande & Pièges de Cohabitation (`page_common.js`, `style.css`, `verify_code_editor_tools.py`)

### Les Symptômes Observés
1. **Lenteur et surpoids au chargement** : un audit Lighthouse sur `http://localhost:8000/#/doc/base/uvm_object-svh.html` a montré un LCP/Interactive à **2,8 s** et **7,84 Mo** transférés, dont **3,4 Mo** pour `editor.main.js` + **331 Ko** pour `workerMain.js` + **1,06 Mo** pour `uvm_symbol_quick.js` chargés inutilement par Monaco.
2. **Barre de défilement bloquée et icônes inopérantes** : dans la vue par défaut, l'ascenseur de `.src-code-container` ne défilait plus et les boutons (`Find`, `Wrap`, `Quick Info`, saut de ligne `#L...`) ne répondaient pas.
3. **Vue Monaco invisible à l'ouverture** : cliquer sur `#btn-toggle-monaco` après avoir scrollé ou après un échec AMD laissait l'éditeur vide ou hors-champ.

### L'Anatomie des Pièges
1. **Activation automatique de Monaco via `localStorage`** : `initMonacoLoader()` réactivait Monaco au chargement dès que `uvm_monaco_active === '1'`, ajoutant `.monaco-active` (`overflow: hidden !important;`) sur `.src-code-container` et masquant la vue classique par défaut.
2. **Variable non déclarée et callback AMD sans gestion d'erreur** : une référence résiduelle à `fallbackPre` non déclarée levait une `ReferenceError` dans `onSuccess`, et `window.require(['vs/editor/editor.main'], flushSuccess)` sans callback d'erreur laissait `monacoLoadingState` figé à `'loading'` tout en avalant l'exception dans `try { ... } catch (e) { }`.
3. **Positionnement absolu de `#monaco-editor-pane` après défilement** : `#monaco-editor-pane` étant en `position: absolute; top: 0; inset: 0;`, tout `scrollTop > 0` préalable sur le conteneur plaçait Monaco au-dessus de la zone visible.
4. **Conflit `style="display:none;"` et divergence d'IDs** : `#code-find-widget` et `#code-quick-info` avaient un `style="display:none;"` inline dans le HTML généré, empêchant `.classList.add('visible')` seul de les afficher ; de plus, `initCodeFindWidget()` cherchait `#find-case`/`#find-word` au lieu de `#find-case-toggle`/`#find-word-toggle`.
5. **`scrollToLine()` limité à Monaco** : lorsque `!isMonacoActive`, `scrollToLine()` se contentait d'enregistrer `pendingMonacoTargetLine` sans scroller ni surligner `tr#L<num>` dans `.sv-code-table`.

### Les Solutions Appliquées (`js/page_common.js`, `scripts/verify_code_editor_tools.py`)
1. **Démarrage systématique sur la vue classique (`.sv-code-table`)** : `initMonacoLoader()` force `#monaco-editor-pane` en `display: none`, retire `.monaco-active` et réinitialise `uvm_monaco_active` à `'0'` au chargement ; Monaco s'ouvre uniquement à la demande via `#btn-toggle-monaco` (avec `deactivateMonaco()` propre pour revenir à la vue classique).
2. **Ouverture fiable de Monaco** : réinitialisation de `studioCodeContainer.scrollTop = 0; scrollLeft = 0;` dans `activateMonaco()`, ajout du 3e argument `flushError` sur `window.require(...)`, et journalisation `console.error` en cas d'exception.
3. **Réparation complète de l'éditeur par défaut** :
   - `scrollToLine()` cible `tr#L<num>` / `tr[data-line="<num>"]` dans `getActivePane()`, applique `.active-line` et appelle `scrollToRow()` quand `!isMonacoActive`.
   - `showWidget()`/`hideWidget()` et `showTooltip()`/`hideTooltip()` basculent explicitement `style.display` (`flex`/`none` et `block`/`none`), et `initCodeFindWidget()` cible `#find-case-toggle` / `#find-word-toggle`.
4. **Tests alignés (`scripts/verify_code_editor_tools.py`)** : vérification de la présence conjointe de `.sv-code-table`, `#code-find-widget`, `#code-quick-info`, `#btn-toggle-monaco` et `#monaco-editor-pane` sur les 650 vues sources et les 39 studios d'exemples (`12/12` suites vertes).

---
