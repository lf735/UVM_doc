# Navigation, Iframes, Split View & Inherited Members



## Les Pièges de la Communication Inter-Frames (postMessage)

### Le Problème du Contexte Local (`file://`)
En environnement local ou corporate sécurisé, les documents sont ouverts via `file:///<path>`.
- Sous `file://`, la valeur de `window.location.origin` est la chaîne `"null"`.
- Tout appel de type `targetWindow.postMessage(data, window.location.origin)` échoue silencieusement avec une erreur de sécurité.
- **Règle** : Pour les outils distribuables localement en mode zéro-serveur, utiliser `postMessage(data, '*')` et valider rigoureusement le type et la structure de l'objet de données reçu côté récepteur :
  ```javascript
  window.addEventListener('message', (e) => {
    if (!e.data || typeof e.data !== 'object') return;
    if (e.data.type === 'openImageModal') { ... }
  });
  ```

### Le Piège de la Capture des Touches Clavier
Quand l'utilisateur clique dans la documentation, le focus du navigateur passe à l'intérieur de l'iframe `docs_view`.
- Si l'utilisateur presse la touche `Échap` pour fermer la visionneuse d'image ou la recherche, l'événement `keydown` se déclenche dans l'iframe, et non dans la fenêtre principale !
- **Règle** : Chaque iframe doit relayer les touches de contrôle au parent :
  ```javascript
  window.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && window.parent && window.parent !== window) {
      window.parent.postMessage({ type: 'closeImageModal' }, '*');
    }
  });
  ```

---

## Synthèse des Bonnes Pratiques pour les Projets Futurs

| Domaine | Pratique Recommandée | Ce qu'il faut absolument éviter |
| :--- | :--- | :--- |
| **CSS Overlay** | `display: none; visibility: hidden; pointer-events: none;` | Se reposer uniquement sur `opacity: 0` ou `pointer-events: none` sur le parent. |
| **Images plein écran** | `pointer-events: none;` sur l'élément `<img>` de la modale. | Mettre `pointer-events: auto;` sur une image flottante dans une modale. |
| **Scrolling & TOC** | Mesure d'offset géométrique + écoute de fin réelle de scroll. | Utiliser `scrollIntoView()` au sein d'une sidebar pendant un défilement. |
| **Pages très longues** | Ajouter `padding-bottom: 50vh` à `60vh` sur le corps de texte. | Laisser le bas de page en butée sans marge d'accès pour les derniers ancrages. |
| **Moteur Regex** | `try...catch` obligatoire avec feedback de bordure d'avertissement. | Laisser l'exception `SyntaxError` se propager dans le gestionnaire d'événement. |
| **Recherche Multi-termes**| Tokenisation des mots et calcul de score multi-champs. | Comparaison naïve `item.name.includes(query)`. |
| **Architecture SPA** | Shell parent source de vérité unique (Hash URL, Thème, Modales). | Synchronisation décentralisée ou modification directe du hash depuis les iframes. |
| **Outillage Python** | Scripts autonomes `.py` dans un dossier scratch. | Lignes de commande inline complexes `python -c "..."` sous PowerShell. |

---

## Le Piège de la Résolution des Symboles et Badges « Key UVM APIs » : Fallback 404 & Métadonnées Non-UVM

### Le Symptôme Observé
> *"Dans les pages d'exemples il y a parfois des erreurs sur les Key UVM APIs"*  
> Lors du clic sur certains badges de la barre « Key UVM APIs » dans les exemples interactifs :
> 1. Certains badges provoquaient une erreur 404 dans la vue documentation.
> 2. D'autres badges affichaient du texte non-standard (ex: `+UVM_TESTNAME`, `package`, `import`, `virtual interface`, `RO`, `WO`, `layered sequencer`, `adapter`).
> 3. Certaines macros UVM (ex: `uvm_fatal`, `uvm_field_int`, `uvm_register_cb`) ne trouvaient pas leur documentation cible à cause de l'absence du backtick initial (``` `uvm_fatal ```).

### L'Anatomie du Piège
1. **L'URL de repli en dur dans `page_common.js`** :
   Le contrôleur d'événements transmettait en dur `url: docs_view/base/${sym}-svh.html` lors du message `openDocView`. Si le symbole n'était pas dans le répertoire `base/` (ex: `comps/`, `seq/`, `reg/`, `tlm1/`, `tlm2/`, `macros/`), et si `app.js` ne trouvait pas de correspondance exacte dans `searchIndex`, l'application chargeait directement cette fausse URL, causant une erreur 404.
2. **La rigidité de la résolution dans `openDocView` (`app.js`)** :
   La recherche initiale se limitait à `s.name === symbol && s.doc`. Si `symbol` était un nom de macro sans son backtick (ex: `uvm_fatal` vs `` `uvm_fatal ``), ou une méthode de classe qualifiée, la recherche échouait silencieusement et basculait sur l'URL de repli inexistante.
3. **Pollution conceptuelle dans `SUITES_METADATA['apis']`** :
   Certains exemples contenaient des mots-clés SystemVerilog (`package`, `import`), des flags CLI (`+UVM_TESTNAME`), ou des termes informels (`adapter`, `layered sequencer`, `temporal decoupling`) au lieu des classes et identifiants formels UVM documentés.

### La Solution
1. **Assainissement des listes `apis` dans `scripts/build_examples.py`** :
   - Remplacement des 18 entrées non-résolues par leurs classes/méthodes canoniques UVM (`uvm_cmdline_processor`, `uvm_reg_adapter`, `uvm_reg_map`, `uvm_table_printer`, `uvm_tlm_b_initiator_socket`, `uvm_tlm_nb_initiator_socket`, `` `uvm_fatal ``, etc.).
   - 100% des 93 APIs uniques réparties sur les 39 suites d'exemples se résolvent désormais de façon déterministe.
2. **Résolution Multi-Niveaux Robuste dans `openDocView` (`js/app.js`)** :
   - Étape 1 : Correspondance exacte (`s.name === symbol`).
   - Étape 2 : Tolérance au backtick des macros (recherche avec et sans `` ` ``).
   - Étape 3 : Correspondance insensible à la casse.
   - Étape 4 : Correspondance de suffixe pour les méthodes et sous-types (`::method` ou `.method`).
   - Étape 5 : Correspondance de sous-chaîne pour les classes et macros.
3. **Suppression du Fallback Dangereux dans `js/page_common.js`** :
   Ne plus forcer de chemin `docs_view/base/...` artificiel, mais laisser le résolveur central de symboles s'exécuter à partir du `symbol` pur.
4. **Test Automatisé Pérenne (`verify_examples.py`)** :
   Ajout du Test 13 vérifiant automatiquement que 100% des Key UVM APIs de toutes les suites se résolvent sans aucune ambiguïté ni cible manquante.

---

## Le Piège des Classes Héritées sur les Vues Pleine Page (`doc-body` vs `src-viewer-body`)

### Le Symptôme Observé
> *"Le rendu du code fait apparaitre une barre blanche sur le coté gauche et ajoute des marges inutiles. LA présentatation ne va pas"*  
> Après l'unification des conteneurs de code via `render_source_viewer()`, toutes les pages de source (`src_view/`) affichaient une épaisse bande blanche (ou couleur de surface) de 48px sur le flanc gauche, la barre d'outils sticky flottait avec des marges tout autour au lieu d'être collée aux bords de l'iframe, et en mode `split` 20% de la largeur du panneau source était gâchée par un padding inutile.

### Cause Racine
1. Dans `scripts/page_builder_common.py`, la fonction template `render_html_shell()` ajoutait par défaut et inconditionnellement les classes de documentation :
   ```python
   html_cls = f"doc-page {extra_html_classes}".strip()
   body_cls = f"doc-body {extra_body_classes}".strip()
   ```
2. Dans `css/style.css`, la classe `.doc-body` (conçue pour les articles de doc à 2 colonnes avec barre de sommaire) possède des règles agressives avec `!important` :
   ```css
   .doc-body {
     padding: 2.25rem 3rem !important;
     background: var(--surface-color) !important;
     overflow-x: hidden;
   }
   ```
3. Par conséquent, les pages sources (`src_view/`) recevaient `<body class="doc-body src-viewer-body">`. Le `padding: 2.25rem 3rem !important` écrasait le comportement attendu du visualiseur de code pleine page (`body.src-viewer-body`), créant une marge de 3rem (48px) peinte avec la couleur de fond du corps (`var(--surface-color)`, blanc pur en mode clair), apparaissant comme une "barre blanche" sur le côté gauche du code.

### Solution Architecturale Pérenne
1. **Désolidarisation dans `render_html_shell()` via `is_full_page`** :
   ```python
   if is_full_page:
       html_cls = extra_html_classes.strip() if extra_html_classes else "full-page"
       body_cls = extra_body_classes.strip() if extra_body_classes else "full-body"
   else:
       html_cls = f"doc-page {extra_html_classes}".strip()
       body_cls = f"doc-body {extra_body_classes}".strip()
   ```
2. **Réinitialisation stricte dans `css/style.css` pour `body.src-viewer-body`** :
   ```css
   body.src-viewer-body {
     margin: 0 !important;
     padding: 0 !important;
     height: auto;
     min-height: 100%;
     overflow-y: auto;
     overflow-x: auto;
     background: var(--code-bg) !important;
     color: var(--code-text);
     -webkit-overflow-scrolling: touch;
   }
   ```
3. **Suppression des marges superflues dans `.src-code-container`** :
   `padding: 0; margin: 0;` pour que la table de code démarre directement sous la barre d'outils sticky sans espacement parasite, avec des numéros de ligne calés à gauche.
4. **Stabilité des lignes sans saut visuel** :
   Ajout de `border-left: 3px solid transparent;` sur `.sv-code-table tr` pour éviter tout décalage d'un pixel ou saut horizontal lors de l'activation d'une ligne avec `.active-line`.

---

## Remplacement In-Situ vs Injection au Sommet (`</h123>`) & Découplage de Sélection CSS

### Le Symptôme Observé
> *"La nouvelle visualisation de la hierachie devrait remplacer l'ancienne au même endroit"*  
> *"La selection des classes dans la hiérarchie n'est pas belle"*  
> 1. Deux hiérarchies cohabitaient de façon redondante dans chaque document : le nouveau widget moderne injecté au sommet sous le titre `<h1>`, tandis que l'ancienne table statique Natural Docs restait présente plus bas dans le tableau de sommaire.
> 2. Dans l'onglet latéral Hierarchy, lorsqu'une classe était sélectionnée, l'élément affichait un rendu lourd et heurté : doubles bordures bleues, boîte imbriquée dans une boîte, et décalage brutal du texte à l'activation.

### L'Anatomie du Piège

#### A. Le Piège de l'Injection au Sommet
Au départ, le widget était injecté naïvement par substitution regex sous le titre principal :
```python
w_body = re.sub(r'(</h[123]>)', r'\1' + hierarchy_widget, w_body, count=1)
```
Ce choix créait deux désagréments majeurs :
- Il encombrait le haut de la page avant même la description introductive de la classe.
- Il laissait intact l'ancien bloc historique `<div class=ClassHierarchy>` plus bas dans la table de sommaire (`STable`). L'utilisateur voyait donc deux représentations différentes de la hiérarchie dans la même page.

#### B. Le Piège CSS du Conflit de Classes Actives (« Boîte dans une Boîte »)
Dans l'arborescence latérale, le template généré attribuait la classe `.nav-item-link` au lien `.hierarchy-link` :
```html
<div class="hierarchy-row" data-cname="...">
  ...
  <a class="hierarchy-link nav-item-link">...</a>
</div>
```
Lorsque l'utilisateur cliquait sur un nœud, le script ajoutait la classe `.active` sur la ligne ET sur le lien :
- `.hierarchy-row.active` appliquait : `background: var(--primary-light); border-left: 3px solid var(--primary); padding-left: calc(...);`
- `.nav-item-link.active` appliquait à son tour : `background: var(--primary-light) !important; border-left: 3px solid var(--primary);`
Résultat : un rectangle bleu intérieur venait s'empiler à l'intérieur d'un rectangle bleu extérieur, avec une double bordure gauche et un saut disgracieux du texte au moment du clic.

### Les Solutions Appliquées

#### Remplacement In-Situ dans le Tableau de Sommaire
Le script [`scripts/build_docs.py`](../../../../scripts/build_docs.py) remplace désormais directement le conteneur historique au sein même du tableau `STable` :
```python
old_h_pattern = r'<div class=[\x22\x27]?ClassHierarchy[\x22\x27]?>[\s\S]*?</table>\s*</div>'
if re.search(old_h_pattern, w_body):
    w_body = re.sub(old_h_pattern, lambda m: hierarchy_widget, w_body, count=1)
```
- Pour les classes sans bloc d'héritage d'origine, le widget est inséré immédiatement avant `Class Declaration` dans le sommaire.
- Aucun widget parasite n'apparaît sous le titre `</h123>`, garantissant une lecture épurée.

#### Découplage CSS & Barre d'Accentuation Verticale
1. **Suppression de `nav-item-link`** sur `.hierarchy-link` pour neutraliser tout conflit d'héritage de styles.
2. **Indicateur d'accent sans décalage géométrique** :
   ```css
   .hierarchy-row.active {
     background: var(--primary-light);
     color: var(--primary);
     font-weight: 600;
   }
   .hierarchy-row.active::before {
     content: '';
     position: absolute;
     left: 0;
     top: 3px;
     bottom: 3px;
     width: 3.5px;
     border-radius: 0 3px 3px 0;
     background: var(--primary);
   }
   ```
   L'indicateur utilise un pseudo-élément en position absolue : le texte et les bordures ne sautent plus d'un pixel lors du clic.
3. **Pastille de la classe courante** : Dans la documentation, `.hierarchy-flow-node.current` est passé d'un bloc bleu opaque lourd à une pastille douce `var(--primary-light)` avec bordure de 1.5px et texte `var(--primary)`, harmonieuse en thème clair comme en thème sombre.

---

## Le Conflit d'Appariement Automatique en Mode Split (`loadDoc` vs `loadSource`)

### Le Symptôme Observé
> *"La sélection d'un élément dans la liste d'index ne redirige pas bien dans la doc en mode split."*  
> Lorsqu'un utilisateur cliquait sur une méthode ou une constante dans l'Index, le visualiseur de doc chargeait brièvement la bonne ancre puis sautait immédiatement en haut de page ou perdait l'ancre ciblée.

### L'Anatomie du Piège
En mode `split`, le portail maintient deux vues côte à côte. Pour faciliter la navigation, `loadDoc()` cherche le code source correspondant (`docToSrc`), et `loadSource()` cherche la documentation correspondante (`srcToDoc`).
Or, lorsqu'un élément d'index possède à la fois `docHref` (avec ancre, ex: `uvm_component-svh.html#uvm_component.accept_tr`) et `srcHref` (avec ligne, ex: `uvm_component.svh.html#L2603`) :
1. Le contrôleur exécutait `loadDoc(docHref)` : le cadre doc recevait l'URL avec ancre.
2. Immédiatement après, le contrôleur exécutait `loadSource(srcHref)`.
3. À l'intérieur de `loadSource()`, constatant que le mode était `split`, la fonction cherchait `srcToDoc[srcClean]` et appelait aveuglément :
   ```javascript
   setFrameSrc(docFrame, pairedDoc); // pairedDoc n'a AUCUNE ancre !
   ```
4. `docFrame` était donc immédiatement écrasé par l'URL de base sans ancre, annulant la navigation demandée !

### La Solution Appliquée
1. **Paramètre de contrôle d'appariement `autoPair`** :
   ```javascript
   function loadDoc(url, pushState = true, autoPair = true) { ... }
   function loadSource(url, pushState = true, autoPair = true) { ... }
   ```
2. **Découplage lors d'un clic explicite à double cible** :
   Lorsque le lien fournit à la fois la doc et la source, on désactive l'appariement automatique croisé :
   ```javascript
   if (currentMode === 'split' && srcHref) {
     loadDoc(docHref, true, false);
     loadSource(srcHref, true, false);
   }
   ```
3. **Nettoyage des ancres pour la recherche d'appariement** : Découpage systématique sur `#` (`split('#')[0]`) pour que les clés de recherche correspondent aux noms de fichiers dans `docToSrc` et `srcToDoc`.

---

## Le Piège des Classes Wildcard TLM1 (`uvm_*_port/export/imp`), du Scroll Capturé et de l'Indexation (`build_docs.py`, `page_common.js`)

### Le Symptôme Observé
> *"Les classes `uvm_*_port/export/imp` n'apparaissent pas dans l'index, leurs liens pointent vers `uvm_port_base.svh`, le TOC mobile ne suit pas le changement de variante et scroller dans le popover de désambiguïsation le referme immédiatement."*

### L'Anatomie du Piège
1. **Index `Classes.html` en `<td class=IEntry>`** : `build_search_index()` cherchait `<div class=IEntry>`, manquant les 6 méta-classes wildcard de `Classes.html` qui utilisent `<td class=IEntry>`.
2. **Destruction des nœuds TOC par `PC.initTOC()` & `mobileCurrentEl.textContent`** : `doc_page.js` rappelle `PC.initTOC()` après le chargement initial (écrasant les références `__wildcardOrig`), et `updateMobileCurrentLabel()` remplaçait `mobileCurrentEl.textContent`, détruisant le nœud texte suivi.
3. **Écouteur `scroll` avec `{ capture: true }`** : `window.addEventListener('scroll', closeSymbolDisambigPopover, { passive: true, capture: true })` interceptait le défilement interne de `.sdp-list` dans `#sym-disambig-popover` et refermait le menu dès la première impulsion de molette.

### La Solution Appliquée (`scripts/build_docs.py`, `js/page_common.js`, `css/style.css`)
- **Sélecteur dans `.doc-breadcrumbs` + Popover & URLs uniques** : sélecteur `#wildcard-variant-select` sans numéro de ligne, mode `_*_` par défaut sans persistance `sessionStorage`, masquage de la famille non concernée (`#(T)` vs `#(REQ,RSP)`), substitution transversale `*_port`/`*_export`/`*_imp` (texte, liens croisés, bloc *"asterisk"*, copie de lien, TOC et `#doc-toc-mobile-current` via `dataset.wildcardOrig`), et indexation explicite des 6 méta-classes wildcard + 63 URLs concrètes dans `search_data.js`.
- **Guard de scroll interne sur le popover** : ignorer `scroll` lorsque `popover.contains(ev.target)`.

---
