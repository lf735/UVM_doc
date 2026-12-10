# Search Engine, Search Pilot, Modals & Interactive Panels



## Le Piège CSS du `pointer-events: none` et des Modales Invisibles

### Le Symptôme Observé
> *"Quand la fenêtre de zoom se ferme, le site reste bloqué."*  
> Après avoir agrandi un diagramme et fermé la visionneuse de zoom, l'utilisateur ne pouvait plus cliquer sur aucun élément de l'écran (ni les liens de documentation, ni l'arborescence, ni les boutons de vue).

### L'Anatomie du Piège
En CSS moderne, l'attribut `pointer-events` possède une spécificité méconnue mais destructrice :
- Si un conteneur parent (la modale `.image-modal-backdrop`) a `pointer-events: none;` et `opacity: 0`, on pourrait croire que l'intégralité de son contenu devient invisible aux clics.
- **C'est faux** : si un élément descendant (ici `.image-modal-img`) possède explicitement `pointer-events: auto;`, **l'enfant passe outre le conteneur parent** et continue de capturer l'ensemble des événements de souris !
- Dans notre cas, l'image zoomée s'étendait sur 90% de la largeur et 90% de la hauteur de l'écran, en position `fixed`, au niveau `z-index: 2000`. Même devenue invisible (`opacity: 0`), l'image formait une plaque de verre impénétrable au centre du viewport, absorbant tous les clics destinés aux iframes ou aux boutons de l'application.

```
┌────────────────────────────────────────────────────────────────────────┐
│  .image-modal-backdrop (z-index: 2000, opacity: 0, pointer-events: none)│
│                                                                        │
│        ┌────────────────────────────────────────────────────────┐      │
│        │   .image-modal-img (pointer-events: auto) ◄── PIÈGE !  │      │
│        │   Bouclier invisible à 90% de l'écran absorbant       │      │
│        │   tous les clics de l'utilisateur !                   │      │
│        └────────────────────────────────────────────────────────┘      │
└────────────────────────────────────────────────────────────────────────┘
```

### La Règle d'Or (Le Triple Verrouillage)
Pour tout composant overlay / modal fixe :
1. **Toujours combiner `display: none` et `visibility: hidden`** dès que la modale est inactive :
   ```css
   .image-modal-backdrop {
     display: none;
     visibility: hidden;
     pointer-events: none;
     opacity: 0;
   }
   .image-modal-backdrop.open {
     display: flex;
     visibility: visible;
     pointer-events: auto;
     opacity: 1;
   }
   ```
2. **Ne jamais mettre `pointer-events: auto` sur une image passive** : l'image doit avoir `pointer-events: none;`. Si l'utilisateur clique ou glisse pour déplacer l'image, c'est le conteneur sous-jacent (`viewport`) qui doit capter l'événement.
3. **Nettoyer dans le script de fermeture** :
   ```javascript
   function closeImageZoomModal() {
     imageZoomModal.classList.remove('open');
     imageZoomModal.style.pointerEvents = 'none';
     imageZoomModal.style.display = 'none';
     imageModalImg.src = ''; // Libère la mémoire GPU
     if (document.activeElement && imageZoomModal.contains(document.activeElement)) {
       document.activeElement.blur(); // Libère le focus clavier
     }
   }
   ```

---

## Les Pièges du Moteur de Recherche Interne & Regex

### L'exception fatale sur Regex non terminée
Lorsqu'un utilisateur tape une expression régulière dans un champ avec recherche en temps réel :
- Dès qu'il tape `uvm_[`, `uvm_(` ou `*`, `new RegExp(query)` lève immédiatement une exception `SyntaxError: Unterminated character class`.
- Si l'exception n'est pas interceptée, le script JS plante, la saisie se fige et la liste de résultats ne se met plus à jour.
- **Règle** : Toujours encapsuler l'instanciation de `RegExp` dans un `try...catch` et transformer l'erreur en indicateur visuel bienveillant :
  ```javascript
  try {
    regex = new RegExp(pattern, flags);
    return { valid: true, regex };
  } catch (err) {
    // Ne jamais crasher la console ni interrompre la frappe
    return { valid: false, error: err.message, type: 'regex' };
  }
  ```
  Le contour du champ prend alors une discrète lueur d'avertissement (`.regex-error`), sans bloquer la frappe de l'utilisateur.

### La recherche multi-mots à travers les classes
- Une requête comme `component build` tapée par un ingénieur signifie : *"Je cherche la méthode `build` dans la classe `component`"*.
- Si l'algorithme teste uniquement si la chaîne brute `"component build"` est présente dans le nom du symbole, il ne trouvera rien.
- **Règle** : Découper la requête en mots (`tokens`) et calculer une note de pertinence (*scoring*) :
  - Tous les mots dans le nom du symbole : score maximal (800).
  - Un mot dans la classe parente et un mot dans la méthode : score élevé (700).
  - Tous les mots surlignés individuellement dans l'interface (`highlightMatch`).

### Le modèle mental des filtres non exclusifs
- Lorsque des filtres sont proposés (`Classes`, `Functions`, `Tasks`, `Macros`) :
- **Piège UX** : Si l'utilisateur clique successivement sur tous les boutons pour tout voir, désélectionner automatiquement tous les filtres pour n'activer que `All` désoriente l'utilisateur.
- **Règle** : Si l'utilisateur a sélectionné explicitement tous les boutons, **ils doivent rester tous visuellement actifs**. Seul un clic délibéré sur le bouton `All` doit réinitialiser la sélection.

---

## Le Piège de l'Effacement Destructif de Recherche & La Barre Flottante (« Search Pilot »)

### Le Symptôme Observé
> *"Quand l'utilisateur clique sur un résultat, il faut qu'il puisse revenir aux autres résultats."*  
> Dans l'implémentation initiale, cliquer sur un résultat de recherche fermait la modale et réinitialisait complètement la requête (`searchInput.value = ''`). Pour consulter un second résultat d'une même recherche (par exemple en comparant différentes implémentations de `phase_ready_to_end` ou `uvm_sequence_base`), l'utilisateur devait ré-ouvrir la modale, retaper sa requête en entier, ré-appliquer ses filtres et faire défiler à nouveau les résultats.

### La Réinitialisation Destructrice de l'Input lors de l'Ouverture de Modale
- **Cause racine** : La fonction `openSearchModal()` exécutait inconditionnellement `searchInput.value = ''; executeSearch('');` à chaque ouverture. Ce comportement, classique sur les moteurs de recherche simplistes, brise totalement le flux de travail exploratoire d'un ingénieur consultant une documentation technique.
- **Solution** :
  - Introduction d'un état de session actif non-destructif `activeSearchSession` :
    ```javascript
    const activeSearchSession = {
      query: '',
      mode: 'standard', // 'standard' | 'ai'
      results: [],
      currentIndex: -1,
      viewedIndices: new Set(),
      isActive: false
    };
    ```
  - Lors de la réouverture (via le bouton « Search », le raccourci `/`, `Ctrl+K` ou le bouton « All Results »), `openSearchModal({ preserveSession: true })` restaure la requête, restitue les résultats instantanément sans recalcul, et sélectionne le champ (`searchInput.select()`). L'utilisateur peut ainsi continuer sa navigation ou écraser sa saisie d'une seule touche.

### L'Effet Tunnel du Résultat Unique & La Solution « Search Pilot »
- **Problème** : Consulter une liste de résultats à travers une modale pleine page crée une friction cognitive majeure : la modale masque le contenu du document, empêchant de lire et de naviguer simultanément dans la liste des correspondances.
- **Solution architecturale pérenne** :
  - Déploiement d'une barre de contrôle flottante discrète et dockée en bas de l'écran : `#search-nav-bar` (« Search Pilot »).
  - Dès qu'un résultat est sélectionné, le Search Pilot affiche la requête, le compteur de position (`N of Total`), deux boutons de saut rapide `◀ Précédent` et `▶ Suivant`, un bouton de réouverture immédiate de la modale complète `All Results`, et un bouton de fermeture `✕`.
  - Intégration de raccourcis clavier globaux non-conflictuels : `Alt + [` (Précédent) et `Alt + ]` (Suivant).

### Le Traçage Visuel des Éléments Consultés (`.viewed` et `.current-result`)
- **Problème** : Lors du retour dans la modale de recherche avec 30 ou 50 résultats, l'utilisateur oubliait quels symboles avaient déjà été examinés.
- **Solution** :
  - Traçage dans un `Set` (`activeSearchSession.viewedIndices`) de tous les index consultés durant la session de recherche.
  - Ajout des classes CSS `.current-result` (surlignage accentué et barre latérale primaire) et `.viewed` (opacité adoucie et coche verte/primaire injectée via un composant vectoriel SVG dédié).

### La Présentation Visuelle Bancale des Recherches Récentes (Pilules Squelettiques vs Liste Native)
- **Symptôme** : L'affichage initial des recherches récentes utilisait un conteneur rigide de 85px max (`max-height: 85px`) avec des pilules enroulées horizontalement et une bordure inférieure arbitraire. En dessous, la zone de résultats laissait un grand vide blanc ou sombre, donnant une impression de composant "bancal" et inachevé. De plus, aucune suppression unitaire n'était possible (seul un bouton "Clear" effaçant tout l'historique était présent).
- **Solution architecturale pérenne** :
  - Restructuration complète de `.modal-recent-searches` en conteneur pleine hauteur (`flex: 1; overflow-y: auto`).
  - Passage d'un nuage de tags étriqué à une liste verticale élégante (`.recent-search-row`) calquée sur le modèle des résultats de recherche :
    1. Icône historique horloge discrète virant au bleu primaire au survol.
    2. Typographie monospace propre pour le terme recherché.
    3. Indication contextuelle subtile « Jump to search ↵ » apparaissant au survol de la ligne.
    4. Bouton de suppression individuelle `✕` permettant d'effacer une requête erronée d'un clic sans vider tout son historique.
    5. Gestion d'un état d'accueil chaleureux quand l'historique est vide invitant à la découverte des 3 096 symboles UVM.

### La Déformation des Glyphes Unicode dans les Conteneurs Monospace (`Consolas` vs `content: " ✓"`)
- **Symptôme** : Dans la recherche standard (sans IA), la coche de validation `✓` apparaissait étirée, crénelée, écrasée ou disproportionnée, alors qu'en mode IA elle s'affichait normalement.
- **Cause racine** :
  - Dans la recherche standard, le pseudo-élément `::after` était rattaché à `.res-name` (`.search-result-item.viewed .res-name::after`).
  - Or, `.res-name` possède la règle `font-family: var(--font-mono)` (Consolas sous Windows, Menlo/Monaco sous macOS).
  - La police Consolas ne contient pas le glyphe Unicode `✓` (U+2713). Le moteur de rendu de Windows effectuait un *font fallback* arbitraire (ex. MS Gothic ou Segoe UI Symbol) en tentant d'étirer ou de forcer le glyphe dans une cellule de largeur fixe monospace, provoquant une distorsion géométrique disgracieuse.
- **Solution architecturale pérenne** :
  - Bannir les caractères textuels Unicode arbitraires dans les pseudo-éléments de chaînes typées en police monospace.
  - Remplacer le `::after` par un badge d'icône vectoriel SVG dédié (`.res-viewed-icon`) :
    ```html
    <span class="res-viewed-icon" title="Viewed in this session">
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="20 6 9 17 4 12"></polyline>
      </svg>
    </span>
    ```
  - L'icône est désormais 100% vectorielle, indépendante de la police système, parfaitement centrée verticalement et nette sur tous les écrans (Retina, 4K, Dual-Theme).

### Le Surlignage Forcé de l'Index 0 (`idx === 0`)
- **Symptôme** : Le premier résultat de recherche restait perpétuellement surligné en bleu, même lorsque l'utilisateur cliquait sur un autre résultat.
- **Cause racine** : La boucle de rendu des résultats appliquait en dur `if (idx === 0) itemClasses.push('selected');`, attribuant la classe de sélection au premier élément sans tenir compte de l'index réel actif.
- **Solution** :
  - Suppression de la condition en dur. L'élément actif reçoit `.current-result` uniquement s'il correspond à `activeSearchSession.currentIndex`.
  - La classe `.selected` est strictement réservée au curseur actif lors de la navigation au clavier (`↑` / `↓`).

### La Sélection par Défaut & Le Modèle de Validation d'Historique en Deux Temps (`Entrée` pour Surligner/Mémoriser, Clic Direct)
- **Symptôme** : Sélectionner arbitrairement un résultat dès la frappe ou mémoriser passivement chaque caractère lors du live search polluait l'historique avec des fragments ou déclenchait des navigations involontaires dès le premier appui sur `Entrée`.
- **Règle ergonomique établie** :
  1. **Aucun résultat sélectionné par défaut** : À chaque exécution de recherche (`executeSearch`), `searchSelectedIndex` est initialisé à `-1`. Aucun élément ne porte la classe `.selected` par défaut.
  2. **Validation progressive au clavier (modèle 2 temps)** :
     - Lorsque l'utilisateur tape sa requête, l'historique n'est pas pollué en tâche de fond.
     - Un premier appui sur `Entrée` (quand `searchSelectedIndex === -1`) sélectionne le **premier résultat**, le met en évidence (`.selected`), le fait défiler dans la vue, et **mémorise la requête dans l'historique**. La modale reste ouverte pour vérification.
     - Un second appui sur `Entrée` valide et ouvre le résultat sélectionné.
  3. **Clic direct à la souris** : Si l'utilisateur clique directement sur un résultat sans avoir appuyé sur `Entrée`, la requête active est automatiquement mémorisée dans l'historique avant de charger le document.

### La Hiérarchie Visuelle de l'Accueil IA (`Prompts` vs `Recent Searches`)
- **Symptôme** : En mode IA avec un historique présent, les recherches récentes se retrouvaient affichées au-dessus des suggestions de requêtes en langage naturel, masquant l'accès rapide aux modèles de prompts techniques.
- **Solution** :
  - Inversion de l'ordre structurel dans `index.html` : `#modal-search-prompts` est positionné en première section, immédiatement suivi de `#modal-recent-searches`.
  - Chacun des deux blocs s'ajuste harmonieusement en flexbox (`flex: 1; overflow-y: auto`), offrant les requêtes d'inspiration en haut et l'historique de travail en bas.

### La Persistance Indésirable de Surlignage du Dernier Élément Cliqué
- **Symptôme** : Après avoir cliqué sur un résultat de recherche, lors de la réouverture ou du parcours de la liste, le dernier élément cliqué restait perpétuellement surligné avec un fond bleu (`var(--primary-light)`) et une bordure latérale (`border-left: 3px solid var(--primary)`).
- **Cause racine** :
  1. Lors du clic, `selectSearchResult` affectait `searchSelectedIndex = options.index;`, et la boucle de rendu appliquait `.search-result-item.current-result` avec des styles forçant le fond de sélection (`!important`).
  2. En outre, `currentEl.scrollIntoView()` recentrait automatiquement la vue sur l'élément cliqué au lieu de laisser la liste propre en position initiale.
- **Solution** :
  - Dans `selectSearchResult` : `searchSelectedIndex` est systématiquement remis à `-1`.
  - Dans `css/style.css` : Suppression du background et de la bordure sur `.search-result-item.current-result`. Seule la coche SVG discrète (`.viewed`) atteste qu'un élément a déjà été consulté au cours de la session.
  - La mise en évidence bleue/sélectionnée est strictement réservée au curseur actif du clavier (`↑` / `↓` ou premier `Entrée`).

### Disparition de l'Historique en Mode IA
- **Symptôme** : Lors du passage en mode IA, la section d'historique disparaissait complètement.
- **Cause racine** :
  1. Si l'historique était vide, `renderRecentSearches` basculait `modalRecentSearches.style.display = 'none'`, ce qui faisait disparaître l'ensemble de la section et ne laissait que les prompts sans aucun indicateur d'historique.
  2. Lors de la saisie d'une question IA, l'exécution sémantique étant asynchrone (~1-2s), `items.length` valait 0 au moment où l'utilisateur appuyait sur `Entrée`. La condition `if (items.length > 0)` sautait silencieusement et `saveRecentSearch` n'était jamais appelée !
  3. De plus, les 15 suggestions de prompts en `flex: 1` sans `max-height` écrasaient visuellement la zone inférieure.
- **Solution** :
  - En mode IA, la section d'historique reste toujours visible sous les prompts. Si l'historique est vide, un état neutre et épuré s'affiche (`"Aucune recherche récente. Vos requêtes s'afficheront ici."`).
  - L'appui sur `Entrée` valide et mémorise immédiatement la requête (`saveRecentSearch(val, 'ai')`), déclenchant la recherche sémantique sans attendre.
  - `.modal-search-prompts` est équilibré avec `max-height: 420px; min-height: 180px; flex: 1 1 auto;`, offrant un espace généreux et confortable pour afficher plusieurs rangées de suggestions de requêtes sans écraser la section d'historique en dessous.

---

## Le Piège du `focus()` Bloqué par `transition: visibility` dans la Recherche Modale

### Le Symptôme Observé
> *"Lors du clic sur la recherche modale, le champ de recherche n'est pas actif / présélectionné pour taper directement au clavier."*

### L'Anatomie du Piège
`.search-modal-backdrop` utilisait `visibility: hidden` avec `transition: opacity 0.2s ease, visibility 0.2s ease`. Lors de l'ajout de `.open`, un `focus()` synchrone pouvait être ignoré par le navigateur tant que la visibilité ou le cycle de clic sur `#search-trigger` n'était pas finalisé.

### La Solution Appliquée (`css/style.css`, `js/app.js`)
- Sur `.search-modal-backdrop.open`, passage immédiat à `visibility: visible` (`transition: opacity 0.2s ease, visibility 0s`).
- Ajout de `focusSearchInput(selectAll)` dans `js/app.js`, exécutant `focus({ preventScroll: true })` et `select()` immédiatement, au `requestAnimationFrame`, puis à `+50 ms`.

---

## Le Piège des Panneaux Interactifs, Superpositions CSS/Iframe, Zoom SVG et Couplage Rigide des Chapitres (`tutorial_page.js`, `app_modals.js`, `style.css`, `build_tutorial.py`)

### Les Symptômes Observés
1. **Bouton contextuel `#doc-tutorial-back-btn` incliquable** : visible visuellement dans `.pane-header`, mais les clics passaient au travers vers `#doc-frame`.
2. **Bouton chapitre suivant (`a.btn-primary`) illisible** : texte bleu sur fond bleu dans `.tut-footer-nav`.
3. **Diffs `diff2html` repliés ou en-têtes redondants** : la liste `.d2h-file-list` était masquée par défaut derrière *show*, et `.d2h-file-header` réapparaissait malgré `@layer components`, ou s'affichait à droite du nom de fichier dans `li`.
4. **Zoom SVG pixelisé dans `#image-zoom-modal`** : zoomer sur un diagramme Mermaid sérialisé en `data:image/svg+xml` floutait le texte et les traits.
5. **Erreur de syntaxe Mermaid sur `callbacks_reporting`** : backticks `` ` `` et flèches `->` dans les labels d'arêtes (`|"`uvm_do_callbacks(pre_drive)"|`).
6. **Couplage rigide sur le nombre de chapitres (`13`) et préfixes `chXX_`** : ajouter, supprimer ou réordonner un chapitre obligeait à modifier plusieurs fichiers JS/HTML/YAML/tests.

### Les Solutions Appliquées
- **Hygiène CSS (`style.css`)** :
  - Ajout de `pointer-events: auto;` sur `.doc-tutorial-back-btn` (car `.pane-header` impose `pointer-events: none;`).
  - Spécificité explicite `.tut-footer-nav a.btn-primary { color: #ffffff; }` pour surpasser `.doc-main-content a { color: var(--primary); }`, et override `#1a73e8` en mode sombre.
  - `display: none !important;` sur `.d2h-file-header` (les styles CDN hors `@layer` dominent `@layer components`) + `li` en `display: flex; flex-wrap: wrap;` avec `.d2h-file-wrapper { flex: 0 0 100%; }` pour intégrer le diff en accordéon pleine largeur sous la ligne du fichier.
- **Superposition plein écran multi-cadres (`app.js`, `tutorial_page.js`, `style.css`)** :
  - `setTutorialPanelFullscreen` bascule `body.tut-panel-fullscreen-overlay` sur `#doc-pane` (`position: fixed; inset: 0; z-index: 2600;`) via `postMessage` pour couvrir toute la fenêtre (comme `#image-zoom-modal` et `#search-modal`), avec `#tut-insp-toggle` en icône seule hors de `#tut-cy-inspector` et `#tut-cy-fit` dans `.tut-cy-stage`.
- **Zoom SVG vectoriel (`app_modals.js`, `page_common.js`)** :
  - Pour les sources SVG (`.svg` ou `data:image/svg+xml`), garantie d'un `viewBox` et zoom par dimensions CSS (`width`/`height = baseNatural * currentZoom`) sans `transform: scale(...)`, forçant Chromium à re-rasteriser le vecteur à pleine netteté.
- **Architecture tutoriel modulaire (`tutorial_content/`, `build_tutorial.py`, `verify_tutorial.py`)** :
  - Manifeste unique `tutorial_content/tutorial_manifest.yaml`, chapitres isolés en `tutorial_content/chapters/<slug>.md` (YAML frontmatter + Markdown), graphe Capstone piloté par `layerSlug`/`chapterSlug` (`tutorial_content/tutorial_capstone_graph.yaml`), URLs stables `tutorial_view/<slug>.html`, `js/tutorial_meta.js` généré pour `home.html`, et assertions dynamiques dans `verify_tutorial.py`.

---
