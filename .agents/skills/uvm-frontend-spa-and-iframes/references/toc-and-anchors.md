# Table of Contents, ScrollSpy & Deep Anchors



## Le Piège du Smooth Scrolling et la Guerre Scrollspy / `scrollIntoView()`

### Le Symptôme Observé
> *"Parfois lorsque je clique sur un lien qui est loin dans la page, le scrolling ne va pas exactement à la bonne position."*  
> Sur de longs documents UVM (ex. `uvm_component` de 25 000 px de hauteur), le défilement fluide s'arrêtait en plein milieu de course ou sautait brusquement vers une autre section.

### L'Anatomie du Piège
Trois phénomènes distincts se combinaient pour perturber la navigation :
1. **L'interruption par `scrollIntoView()`** :  
   Pour garder visible l'élément actif dans le sommaire de droite ("On this page"), le code exécutait `activeLink.scrollIntoView({ block: 'nearest' })`. Or, dans plusieurs moteurs de rendu (Blink/Gecko), déclencher un `scrollIntoView()` dans un conteneur enfant pendant qu'une animation fluide de défilement est active dans la fenêtre principale **annule brutalement l'animation de défilement en cours** !
2. **La minuterie aveugle (`setTimeout`)** :  
   Le script tentait de désactiver temporairement le scrollspy pendant 800 ms pour laisser le temps au scroll de s'effectuer. Or, un défilement de 20 000 px prend plus de 1 200 ms. À 800 ms, le scrollspy se réveillait en plein vol, détectait une section intermédiaire, l'activait et coupait l'élan du défilement.
3. **La butée mécanique en bas de document** :  
   Si une méthode est située à 200 px du bas de page, le navigateur ne peut physiquement pas la remonter en haut de l'écran car le défilement atteint la butée maximale `scrollHeight - clientHeight`.

### La Solution Appliquée
1. **Marge de confort en bas de page** : Ajout de `padding-bottom: 60vh;` sur `.doc-main-content` afin que chaque élément, même le dernier du document, dispose de l'espace nécessaire pour venir se positionner confortablement en haut du viewport.
2. **Suppression de `scrollIntoView()`** : Remplacement par une fonction dédiée `scrollTocToItem()` qui n'opère que sur la barre latérale via `tocSidebar.scrollTo({ top: ... })`, sans jamais toucher à la fenêtre principale.
3. **Verrou dynamique et écoute de `scrollend`** :
   ```javascript
   let isManualScrolling = false;
   let manualScrollTimer = null;

   window.addEventListener('scrollend', () => {
     if (isManualScrolling) checkAndCorrectScroll();
   });
   ```
4. **Passe de micro-ajustement géométrique (`checkAndCorrectScroll`)** : Dès que le défilement se stabilise, le script mesure la position réelle de l'élément cible par rapport au haut de l'écran (`getBoundingClientRect().top`). Si un écart supérieur à 6 px subsiste, une micro-correction instantanée le replace au pixel près sous la bannière.

---

## Précision du Défilement d'Ancre dans les Tableaux de Description NaturalDocs (`page_common.js`)

### Le Symptôme Observé
> *"Les constantes ne redirigent pas toujours vers le bon morceau de code ou la bonne ligne dans la doc."*  
> En cliquant sur une constante d'énumération (ex. `UVM_ACTIVE`, `BEGIN_REQ`), la documentation défilait jusqu'en haut de la page ou au début d'un immense bloc, sans centrer ni surligner la ligne du tableau concernée.

### L'Anatomie du Piège
1. Dans les pages générées par NaturalDocs, les constantes et champs d'énumérations sont présentés dans des tables `<table class="CDescriptionList">` :
   ```html
   <tr><td class="CDLEntry"><a name="BEGIN_REQ"></a>BEGIN_REQ</td><td class="CDLDescription">...</td></tr>
   ```
2. Lors de la réception du message `scrollToSection`, le script cherchait le conteneur parent via :
   ```javascript
   target = target.closest('#Content > div') || target.closest('.CTopic') || target;
   ```
3. Pour une ancre `<a>` située dans une ligne de tableau, `target.closest('#Content > div')` remontait jusqu'à la `div` de section générale (pouvant mesurer plusieurs milliers de pixels de haut).
4. La position cible calculée `getTargetScrollY()` était celle du haut de la section et non celle de la ligne `<tr>`, et l'effet de surbrillance `.doc-target-highlight` s'appliquait à tout le bloc.

### La Solution Appliquée
1. **Prise en charge prioritaire des lignes de tableau (`<tr>`)** :
   ```javascript
   if (target && target.tagName === 'A' && target.closest) {
     const tableRow = target.closest('tr');
     if (tableRow) {
       target = tableRow;
     } else {
       target = target.closest('.CTopic') || target.closest('#Content > div') || target;
     }
   }
   ```
2. **Fonction de recherche robuste `findDocTargetElement()`** : Recherche multi-critères tolérante aux identifiants spéciaux, parenthèses de templates SystemVerilog (`#(BEFORE,AFTER)`), avec fallback par attributs et comparaison de suffixes.
3. **Résultat** : La ligne exacte du tableau défile au centre de l'écran et reçoit le halo de surbrillance jaune/bleu pendant 1,6 s.

---

## Résolution des Ancres de Macros et Encodage des Backticks (`%60`)

### Le Symptôme Observé
> *"Les macros depuis l'index ne redirigent pas vers le bon endroit de la page."*  
> Cliquer sur une macro comme `` `uvm_info `` ouvrait le fichier `uvm_message_defines-svh.html`, mais restait systématiquement figé tout en haut de la page.

### L'Anatomie du Piège
Deux failles bloquaient la navigation :
1. **Omission des ancres à la génération de l'index** : Dans `build_docs.py`, la boucle générant les macros créait le champ `doc` sous la forme brute `docs_view/{doc_file}` sans jamais chercher l'ancre spécifique dans `GLOBAL_DOC_ANCHOR_MAPS`.
2. **L'encodage URL des backticks (`%60`)** : Lorsqu'un lien contient un backtick (`` ` ``), le parser d'URL des navigateurs (RFC 3986 / WHATWG) le convertit en `%60` dans `location.hash` (ex: `#%60uvm_info`). Lors de la réception par `postMessage`, `document.getElementById("%60uvm_info")` échouait car l'ancre HTML réelle portait `name="`uvm_info"`.

### La Solution Appliquée
1. **Indexation par identifiants DOM canoniques** : Dans `build_docs.py`, chaque macro reçoit son identifiant de navigation direct (`#doc-nav-item-X`) qui ne contient aucun caractère spécial susceptible d'être altéré par l'encodage d'URL.
2. **Résolution multi-variantes dans `findDocTargetElement()`** : Le script teste automatiquement :
   - L'identifiant direct (`doc-nav-item-X`)
   - La forme brute (`` `uvm_info ``)
   - La forme sans backtick (`uvm_info`)
   - La forme décodée depuis l'URL (`decodeURIComponent`)
   - La forme ré-injectant le backtick depuis `%60`.

---

## Le Piège des Ancres Masquées dans les Zones Rétractées / Repliées & Désynchronisation d'Iframe

### Le Symptôme Observé
> *"Quand je clique sur un lien menant à une méthode héritée ou une sous-classe repliée, la page charge mais reste figée tout en haut et ne scrolle pas vers l'élément."*

### L'Anatomie du Piège
Lorsqu'un élément cible (par exemple une méthode héritée ou une sous-classe) est imbriqué dans un conteneur masqué ou replié (`display: none`, classe `.collapsed`, ou élément natif `<details>` fermé) :
1. **Absence de boîte de rendu géométrique** : L'élément possède `offsetParent === null` et `getBoundingClientRect().top === 0`.
2. **Échec silencieux du scrolling** : Les méthodes natives `element.scrollIntoView()` ou `window.scrollTo()` ne peuvent calculer aucune coordonnée cible valide et abandonnent silencieusement le défilement.
3. **Désynchronisation temporelle inter-cadres (Iframe)** : Lors d'une navigation déclenchée depuis le parent (`index.html`) via `postMessage({ type: 'scrollToSection' })`, le message est souvent reçu alors que le document iframe est encore en cours d'évaluation de scripts ou de reflow de layout, ce qui fausse irrémédiablement le positionnement final.

### La Solution Appliquée
1. **Fonction ascendante d'expansion universelle `expandAllRetractedAncestors(targetEl)` dans `js/page_common.js`** :
   - Remonte récursivement l'arbre DOM depuis le nœud cible jusqu'à la racine du document (`document.body`).
   - Détecte et déplie automatiquement :
     - Les sections de méthodes héritées (`.inherited-methods-section` via `_ensureExpandedAndRendered()`, ajout de `.is-expanded`, `aria-expanded="true"`, rotation du chevron).
     - Les cartes de classes dérivées (`.derived-classes-card`, `.hierarchy-subclasses-card`).
     - Les éléments HTML5 natifs `<details>` (`open = true`).
     - Tous les conteneurs portant la classe `.collapsed` (suppression de la classe et restauration du style `display`).
     - Tous les boutons ou accordéons portant `aria-expanded="false"`.
     - Tous les éléments portant l'attribut `hidden` ou le style inline `display: none`.
     - Tous les boutons contrôleurs associés via l'attribut `aria-controls`.
2. **Résolution préventive `findMatchingInheritedSection(targetId)`** :
   - Si l'élément cible n'est pas encore présent dans le DOM en raison du rendu paresseux (lazy rendering), la fonction inspecte les attributs des sections héritées dormantes, force leur dépliement et leur rendu complet avant d'ordonner le défilement.
3. **Séquence de réessais multi-échéances dans `js/app.js`** :
   - L'envoi du message `scrollToSection` est cadencé aux paliers stratégiques :
     - Émission immédiate dès réception.
     - Répétition à 80 ms, 120 ms, 320 ms et 600 ms.
   - Cette cascade garantit la stabilisation complète du défilement, même si le navigateur subit des reflows successifs liés au chargement de styles, d'images ou au dépliement d'arborescences.

### La Règle d'Or
Tout système de navigation par ancres dans une interface moderne doit s'assurer de l'état visible et de la validité géométrique de l'élément cible et de tous ses ancêtres avant de tenter la moindre mesure ou animation de défilement.

---

## Le Piège de la TOC : Double Scroll par Propagation & Sauts Intempestifs du Scroll-Spy

### Le Symptôme Observé
> *"Un clic sur Inherited dans la TOC fait scroller la page tout en haut puis redescend vers le premier élément hérité ; de plus, la TOC saute sans raison lorsqu'on parcourt la page."*

### L'Anatomie du Piège
1. **Bouillonnement de clic TOC (`initTOC` vs `initLinks`)** : Le clic sur `.doc-toc-link` dans `#doc-toc-nav` n'appelait pas `e.stopPropagation()`, si bien que l'événement remontait jusqu'à l'écouteur global `document` (`initLinks()`) qui ré-émettait un second `postMessage({ type: 'scrollToSection' })`.
2. **Remontée aveugle sur `#Content > div`** : Dans `scrollToSection`, `resolvedTarget.closest('#Content > div')` remontait jusqu'au conteneur principal `#doc-nav-main` (`y = 0`) dès que la cible était `.inherited-methods-section` (imbriquée dans `#doc-nav-main`), déclenchant un scroll à `0` avant le saut vers la section héritée.
3. **Scroll-spy agressif dans `scrollTocToItem()`** : `updateScrollSpy()` recentrait la TOC d'une demi-hauteur (`behavior: 'smooth'`) à **chaque frame de scroll** même si la section active n'avait pas changé, relançant l'animation en boucle, dépliant de force les groupes `.collapsed` et calculant `(0, 0)` sur des liens masqués (`offsetParent === null`).

### La Solution Appliquée (`js/page_common.js`)
1. **Isolation des clics TOC** : `e.stopPropagation()` sur `.doc-toc-link` et garde `if (!link || link.closest('#doc-toc-nav')) return;` dans `initLinks()`.
2. **Résolution prioritaire `resolveScrollContainer(el)`** : Vérifie `.inherited-topic-entry` et `.inherited-methods-section` avant `#Content > div` / `.CTopic`.
3. **Scroll-spy stabilisé** : Ne scrolle la TOC que lorsque `visualLink !== lastActiveTocLink`, ignore les liens masqués (`offsetParent === null`), respecte le survol/scroll manuel de l'utilisateur sur `#doc-toc-sidebar`, ne déplie pas les groupes repliés au simple défilement, et utilise un défilement minimal instantané au bord visible (le recentrage `smooth` étant réservé aux navigations explicites).

---

## Le Piège d'`overflow: hidden` face aux Ancres, la Barre de Titre Mobile et l'Icône `#open-full-doc`

### Le Symptôme Observé
> *"Lorsque l'utilisateur arrive sur une page à partir d'une URL avec ancre, la page est scrollée et la barre de titre devient invisible. En mobile, la barre de titre doit rester en haut quoi qu'il arrive, l'icône `#open-full-doc` n'est pas la bonne à l'ouverture, et le `.view-switcher` n'est plus nécessaire."*

### L'Anatomie du Piège
1. **`overflow: hidden` reste un conteneur scrollable** : En CSS, `overflow: hidden` masque les barres de défilement mais n'empêche pas le navigateur de scroller le conteneur via la navigation native par fragment (`#ancre` dans une iframe), `focus()` ou `scrollIntoView()`. La coquille (`body#app-container`, `.app-layout`, `.pane`, `body.src-viewer-body`) et `html` pouvaient ainsi défiler verticalement et faire disparaître `.app-header` (ou `.src-sticky-bar`).
2. **Mobile `100vh` vs `100dvh` et défilement du viewport** : Sur navigateur mobile, `100vh` correspond à la hauteur sans barre d'adresse, supérieure au viewport visible réel (`100dvh`), créant un débordement exploitable par le scroll tactile ou les ancres. De plus, la règle `@media (max-width: 860px)` appliquait `overflow-x: hidden` à `html, body`, réactivant un scroll vertical sur `html`.
3. **Désynchronisation initiale de `#open-full-doc`** : En HTML, `#open-full-doc` démarrait avec l'icône d'agrandissement (`expandSvg`). Or, à l'ouverture sans hash, `currentMode` valait déjà `'docs'`, donc `setViewMode()` n'était pas rappelé et l'icône Source (`codeSvg`) n'était pas injectée en mobile.

### La Solution Appliquée (`css/style.css`, `js/app.js`, `scripts/verify_shell_layout.py`)
1. **Isolation stricte par `overflow: clip` (`css/style.css`)** : Remplacement/complément d'`overflow: hidden` par `overflow: clip` + `overscroll-behavior: none` sur `html:has(> body#app-container)`, `body#app-container`, `.app-layout`, `.app-viewport`, `.pane`, `html.src-page` et `body.src-viewer-body`, avec `height: 100dvh` et un layout flex (`flex: 0 0 auto` sur `.app-header`, `flex: 1 1 auto; min-height: 0` sur `.app-layout`).
2. **Épinglage mobile et épuration du header (`css/style.css`)** : Sous `@media (max-width: 860px)`, `body#app-container` et `.app-header` sont fixés (`position: fixed`), `.view-switcher` est masqué (`display: none`), et la règle `overflow-x: hidden` exclut la coquille et les pages source.
3. **Verrou JS et synchronisation des icônes (`js/app.js`)** : Ajout de `resetShellScroll()` (branché sur `window` et `document` en capture, et après `parseHash()`) et extraction de `updatePaneExpandButtons(mode)` appelé à l'initialisation, dans `setViewMode()` et sur `resize`.

---

## Le Piège des Ancres `Summary`/`Contents`, du Glitch Scrollspy et du Mode Sombre des Nouveaux Composants (`page_common.js`, `css/style.css`)

### Le Symptôme Observé
> *"Les clics sur `Summary` et `Contents` dans le TOC créent un glitch de scroll ; les sections internes repliables n'apparaissent pas dans le TOC et les nouveaux badges/notices manquent de contraste en mode sombre."*

### L'Anatomie du Piège
1. **Concurrence Scrollspy vs Scroll Programmatique** : Cliquer sur `Contents` ou `<Classe>.Summary` déclenchait un défilement vers une ancre courte dont la hauteur était réévaluée en cours de scroll, faisant rebondir le `scrollspy` sur un titre voisin.
2. **Composants injectés sans parité `[data-theme="dark"]`** : Les nouveaux composants (`.internal-details-section`, `.internal-section-header`, `.internal-section-note`, `.undocumented-notice`, `.badge-subclass`) utilisaient des couleurs ou bordures calibrées pour le fond clair, réduisant le contraste sur `#1f2023`.

### La Solution Appliquée (`scripts/build_docs.py`, `js/page_common.js`, `css/style.css`)
- **Ancres sémantiques & TOC** : Génération d'ancres `<Classe>.Summary` et `Contents`, intégration des `.internal-details-section` dans le TOC avec dépliement automatique au clic, et suspension temporaire du scrollspy lors des navigations déclenchées depuis le TOC.
- **Mode sombre & UX** : Adaptation complète sous `[data-theme="dark"]` dans `css/style.css`, remplacement de `"Undocumented"` par `.undocumented-notice` (*« Not officially documented, see source code »* avec lien direct `#Lxx`), et préservation du mode Split lors de la copie de liens dans `page_common.js`.

---
