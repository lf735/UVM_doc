# Detailed Post-Mortems & Technical Traps (uvm-frontend-spa-and-iframes)

## 1. Le Piège CSS du `pointer-events: none` et des Modales Invisibles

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

---

## 2. Le Piège du Smooth Scrolling et la Guerre Scrollspy / `scrollIntoView()`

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

---

## 4. Les Pièges du Moteur de Recherche Interne & Regex

### Piège 4.1 : L'exception fatale sur Regex non terminée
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

### Piège 4.2 : La recherche multi-mots à travers les classes
- Une requête comme `component build` tapée par un ingénieur signifie : *"Je cherche la méthode `build` dans la classe `component`"*.
- Si l'algorithme teste uniquement si la chaîne brute `"component build"` est présente dans le nom du symbole, il ne trouvera rien.
- **Règle** : Découper la requête en mots (`tokens`) et calculer une note de pertinence (*scoring*) :
  - Tous les mots dans le nom du symbole : score maximal (800).
  - Un mot dans la classe parente et un mot dans la méthode : score élevé (700).
  - Tous les mots surlignés individuellement dans l'interface (`highlightMatch`).

### Piège 4.3 : Le modèle mental des filtres non exclusifs
- Lorsque des filtres sont proposés (`Classes`, `Functions`, `Tasks`, `Macros`) :
- **Piège UX** : Si l'utilisateur clique successivement sur tous les boutons pour tout voir, désélectionner automatiquement tous les filtres pour n'activer que `All` désoriente l'utilisateur.
- **Règle** : Si l'utilisateur a sélectionné explicitement tous les boutons, **ils doivent rester tous visuellement actifs**. Seul un clic délibéré sur le bouton `All` doit réinitialiser la sélection.

---

---

## 5. Les Pièges de la Communication Inter-Frames (postMessage)

### Le Problème du Contexte Local (`file://`)
En environnement local ou corporate sécurisé, les documents sont ouverts via `file:///C:/...`.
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

---

## 7. Synthèse des Bonnes Pratiques pour les Projets Futurs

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

---

## 13. Le Piège de l'Effacement Destructif de Recherche & La Barre Flottante (« Search Pilot »)

### Le Symptôme Observé
> *"Quand l'utilisateur clique sur un résultat, il faut qu'il puisse revenir aux autres résultats."*  
> Dans l'implémentation initiale, cliquer sur un résultat de recherche fermait la modale et réinitialisait complètement la requête (`searchInput.value = ''`). Pour consulter un second résultat d'une même recherche (par exemple en comparant différentes implémentations de `phase_ready_to_end` ou `uvm_sequence_base`), l'utilisateur devait ré-ouvrir la modale, retaper sa requête en entier, ré-appliquer ses filtres et faire défiler à nouveau les résultats.

### Piège 13.1 : La Réinitialisation Destructrice de l'Input lors de l'Ouverture de Modale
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

### Piège 13.2 : L'Effet Tunnel du Résultat Unique & La Solution « Search Pilot »
- **Problème** : Consulter une liste de résultats à travers une modale pleine page crée une friction cognitive majeure : la modale masque le contenu du document, empêchant de lire et de naviguer simultanément dans la liste des correspondances.
- **Solution architecturale pérenne** :
  - Déploiement d'une barre de contrôle flottante discrète et dockée en bas de l'écran : `#search-nav-bar` (« Search Pilot »).
  - Dès qu'un résultat est sélectionné, le Search Pilot affiche la requête, le compteur de position (`N of Total`), deux boutons de saut rapide `◀ Précédent` et `▶ Suivant`, un bouton de réouverture immédiate de la modale complète `All Results`, et un bouton de fermeture `✕`.
  - Intégration de raccourcis clavier globaux non-conflictuels : `Alt + [` (Précédent) et `Alt + ]` (Suivant).

### Piège 13.3 : Le Traçage Visuel des Éléments Consultés (`.viewed` et `.current-result`)
- **Problème** : Lors du retour dans la modale de recherche avec 30 ou 50 résultats, l'utilisateur oubliait quels symboles avaient déjà été examinés.
- **Solution** :
  - Traçage dans un `Set` (`activeSearchSession.viewedIndices`) de tous les index consultés durant la session de recherche.
  - Ajout des classes CSS `.current-result` (surlignage accentué et barre latérale primaire) et `.viewed` (opacité adoucie et coche verte/primaire injectée via un composant vectoriel SVG dédié).

### Piège 13.4 : La Présentation Visuelle Bancale des Recherches Récentes (Pilules Squelettiques vs Liste Native)
- **Symptôme** : L'affichage initial des recherches récentes utilisait un conteneur rigide de 85px max (`max-height: 85px`) avec des pilules enroulées horizontalement et une bordure inférieure arbitraire. En dessous, la zone de résultats laissait un grand vide blanc ou sombre, donnant une impression de composant "bancal" et inachevé. De plus, aucune suppression unitaire n'était possible (seul un bouton "Clear" effaçant tout l'historique était présent).
- **Solution architecturale pérenne** :
  - Restructuration complète de `.modal-recent-searches` en conteneur pleine hauteur (`flex: 1; overflow-y: auto`).
  - Passage d'un nuage de tags étriqué à une liste verticale élégante (`.recent-search-row`) calquée sur le modèle des résultats de recherche :
    1. Icône historique horloge discrète virant au bleu primaire au survol.
    2. Typographie monospace propre pour le terme recherché.
    3. Indication contextuelle subtile « Jump to search ↵ » apparaissant au survol de la ligne.
    4. Bouton de suppression individuelle `✕` permettant d'effacer une requête erronée d'un clic sans vider tout son historique.
    5. Gestion d'un état d'accueil chaleureux quand l'historique est vide invitant à la découverte des 3 096 symboles UVM.

### Piège 13.5 : La Déformation des Glyphes Unicode dans les Conteneurs Monospace (`Consolas` vs `content: " ✓"`)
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

### Piège 13.6 : Le Surlignage Forcé de l'Index 0 (`idx === 0`)
- **Symptôme** : Le premier résultat de recherche restait perpétuellement surligné en bleu, même lorsque l'utilisateur cliquait sur un autre résultat.
- **Cause racine** : La boucle de rendu des résultats appliquait en dur `if (idx === 0) itemClasses.push('selected');`, attribuant la classe de sélection au premier élément sans tenir compte de l'index réel actif.
- **Solution** :
  - Suppression de la condition en dur. L'élément actif reçoit `.current-result` uniquement s'il correspond à `activeSearchSession.currentIndex`.
  - La classe `.selected` est strictement réservée au curseur actif lors de la navigation au clavier (`↑` / `↓`).

### Piège 13.7 : La Sélection par Défaut & Le Modèle de Validation d'Historique en Deux Temps (`Entrée` pour Surligner/Mémoriser, Clic Direct)
- **Symptôme** : Sélectionner arbitrairement un résultat dès la frappe ou mémoriser passivement chaque caractère lors du live search polluait l'historique avec des fragments ou déclenchait des navigations involontaires dès le premier appui sur `Entrée`.
- **Règle ergonomique établie** :
  1. **Aucun résultat sélectionné par défaut** : À chaque exécution de recherche (`executeSearch`), `searchSelectedIndex` est initialisé à `-1`. Aucun élément ne porte la classe `.selected` par défaut.
  2. **Validation progressive au clavier (modèle 2 temps)** :
     - Lorsque l'utilisateur tape sa requête, l'historique n'est pas pollué en tâche de fond.
     - Un premier appui sur `Entrée` (quand `searchSelectedIndex === -1`) sélectionne le **premier résultat**, le met en évidence (`.selected`), le fait défiler dans la vue, et **mémorise la requête dans l'historique**. La modale reste ouverte pour vérification.
     - Un second appui sur `Entrée` valide et ouvre le résultat sélectionné.
  3. **Clic direct à la souris** : Si l'utilisateur clique directement sur un résultat sans avoir appuyé sur `Entrée`, la requête active est automatiquement mémorisée dans l'historique avant de charger le document.

### Piège 13.8 : La Hiérarchie Visuelle de l'Accueil IA (`Prompts` vs `Recent Searches`)
- **Symptôme** : En mode IA avec un historique présent, les recherches récentes se retrouvaient affichées au-dessus des suggestions de requêtes en langage naturel, masquant l'accès rapide aux modèles de prompts techniques.
- **Solution** :
  - Inversion de l'ordre structurel dans `index.html` : `#modal-search-prompts` est positionné en première section, immédiatement suivi de `#modal-recent-searches`.
  - Chacun des deux blocs s'ajuste harmonieusement en flexbox (`flex: 1; overflow-y: auto`), offrant les requêtes d'inspiration en haut et l'historique de travail en bas.

### Piège 13.9 : La Persistance Indésirable de Surlignage du Dernier Élément Cliqué
- **Symptôme** : Après avoir cliqué sur un résultat de recherche, lors de la réouverture ou du parcours de la liste, le dernier élément cliqué restait perpétuellement surligné avec un fond bleu (`var(--primary-light)`) et une bordure latérale (`border-left: 3px solid var(--primary)`).
- **Cause racine** :
  1. Lors du clic, `selectSearchResult` affectait `searchSelectedIndex = options.index;`, et la boucle de rendu appliquait `.search-result-item.current-result` avec des styles forçant le fond de sélection (`!important`).
  2. En outre, `currentEl.scrollIntoView()` recentrait automatiquement la vue sur l'élément cliqué au lieu de laisser la liste propre en position initiale.
- **Solution** :
  - Dans `selectSearchResult` : `searchSelectedIndex` est systématiquement remis à `-1`.
  - Dans `css/style.css` : Suppression du background et de la bordure sur `.search-result-item.current-result`. Seule la coche SVG discrète (`.viewed`) atteste qu'un élément a déjà été consulté au cours de la session.
  - La mise en évidence bleue/sélectionnée est strictement réservée au curseur actif du clavier (`↑` / `↓` ou premier `Entrée`).

### Piège 13.10 : Disparition de l'Historique en Mode IA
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

---

## 15. Le Piège de la Résolution des Symboles et Badges « Key UVM APIs » : Fallback 404 & Métadonnées Non-UVM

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

---

## 17. Le Piège des Classes Héritées sur les Vues Pleine Page (`doc-body` vs `src-viewer-body`)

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

---

## 24. Remplacement In-Situ vs Injection au Sommet (`</h123>`) & Découplage de Sélection CSS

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

#### 1. Remplacement In-Situ dans le Tableau de Sommaire
Le script [`scripts/build_docs.py`](file:///c:/Dev/UVM_doc/scripts/build_docs.py) remplace désormais directement le conteneur historique au sein même du tableau `STable` :
```python
old_h_pattern = r'<div class=[\x22\x27]?ClassHierarchy[\x22\x27]?>[\s\S]*?</table>\s*</div>'
if re.search(old_h_pattern, w_body):
    w_body = re.sub(old_h_pattern, lambda m: hierarchy_widget, w_body, count=1)
```
- Pour les classes sans bloc d'héritage d'origine, le widget est inséré immédiatement avant `Class Declaration` dans le sommaire.
- Aucun widget parasite n'apparaît sous le titre `</h123>`, garantissant une lecture épurée.

#### 2. Découplage CSS & Barre d'Accentuation Verticale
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

---

## 26. Le Conflit d'Appariement Automatique en Mode Split (`loadDoc` vs `loadSource`)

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

---

## 27. Précision du Défilement d'Ancre dans les Tableaux de Description NaturalDocs (`page_common.js`)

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

---

## 28. Résolution des Ancres de Macros et Encodage des Backticks (`%60`)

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

---

## 33. Le Piège des Ancres Masquées dans les Zones Rétractées / Repliées & Désynchronisation d'Iframe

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

---

## 34. Le Piège de la TOC : Double Scroll par Propagation & Sauts Intempestifs du Scroll-Spy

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

---

## 35. Le Piège de Performance de la Recherche Latérale (`renderAlphabeticalIndex` & Attachement DOM)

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

---

## 39. Le Piège du `focus()` Bloqué par `transition: visibility` dans la Recherche Modale

### Le Symptôme Observé
> *"Lors du clic sur la recherche modale, le champ de recherche n'est pas actif / présélectionné pour taper directement au clavier."*

### L'Anatomie du Piège
`.search-modal-backdrop` utilisait `visibility: hidden` avec `transition: opacity 0.2s ease, visibility 0.2s ease`. Lors de l'ajout de `.open`, un `focus()` synchrone pouvait être ignoré par le navigateur tant que la visibilité ou le cycle de clic sur `#search-trigger` n'était pas finalisé.

### La Solution Appliquée (`css/style.css`, `js/app.js`)
- Sur `.search-modal-backdrop.open`, passage immédiat à `visibility: visible` (`transition: opacity 0.2s ease, visibility 0s`).
- Ajout de `focusSearchInput(selectAll)` dans `js/app.js`, exécutant `focus({ preventScroll: true })` et `select()` immédiatement, au `requestAnimationFrame`, puis à `+50 ms`.

---

---

## 41. Le Piège d'`overflow: hidden` face aux Ancres, la Barre de Titre Mobile et l'Icône `#open-full-doc`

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

---

## 42. Le Piège du Reset Global `* { margin: 0; padding: 0; }` sur les Listes à Puces (`.CBody`)

### Le Symptôme Observé
> *"Les bullet points sont affichés dans la marge."*

### L'Anatomie du Piège
Le reset CSS global `* { box-sizing: border-box; margin: 0; padding: 0; }` met à zéro le `padding-left` par défaut des navigateurs sur `<ul>` et `<ol>`. Comme `list-style-position` vaut `outside` par défaut et qu'aucune règle spécifique ne restaurait le retrait sur `.CBody ul` / `.CBody ol`, les puces des pages de documentation Natural Docs se retrouvaient projetées hors du bloc de texte, dans la marge gauche.

### La Solution Appliquée (`css/style.css`, `scripts/verify_shell_layout.py`)
- Ajout explicite de `padding-left: 1.5rem;`, `margin: 0.5rem 0 1rem 0;`, `list-style-type: disc;` / `decimal;` et d'un espacement de ligne sur `.CBody ul`, `.CBody ol`, `.CBody li` et les sous-listes imbriquées.
- Ajout d'une assertion de non-régression dans `scripts/verify_shell_layout.py` vérifiant la présence de `padding-left` sur `.CBody ul, .CBody ol`.

---

---

## 45. Le Piège des Ancres `Summary`/`Contents`, du Glitch Scrollspy et du Mode Sombre des Nouveaux Composants (`page_common.js`, `css/style.css`)

### Le Symptôme Observé
> *"Les clics sur `Summary` et `Contents` dans le TOC créent un glitch de scroll ; les sections internes repliables n'apparaissent pas dans le TOC et les nouveaux badges/notices manquent de contraste en mode sombre."*

### L'Anatomie du Piège
1. **Concurrence Scrollspy vs Scroll Programmatique** : Cliquer sur `Contents` ou `<Classe>.Summary` déclenchait un défilement vers une ancre courte dont la hauteur était réévaluée en cours de scroll, faisant rebondir le `scrollspy` sur un titre voisin.
2. **Composants injectés sans parité `[data-theme="dark"]`** : Les nouveaux composants (`.internal-details-section`, `.internal-section-header`, `.internal-section-note`, `.undocumented-notice`, `.badge-subclass`) utilisaient des couleurs ou bordures calibrées pour le fond clair, réduisant le contraste sur `#1f2023`.

### La Solution Appliquée (`scripts/build_docs.py`, `js/page_common.js`, `css/style.css`)
- **Ancres sémantiques & TOC** : Génération d'ancres `<Classe>.Summary` et `Contents`, intégration des `.internal-details-section` dans le TOC avec dépliement automatique au clic, et suspension temporaire du scrollspy lors des navigations déclenchées depuis le TOC.
- **Mode sombre & UX** : Adaptation complète sous `[data-theme="dark"]` dans `css/style.css`, remplacement de `"Undocumented"` par `.undocumented-notice` (*« Not officially documented, see source code »* avec lien direct `#Lxx`), et préservation du mode Split lors de la copie de liens dans `page_common.js`.

---

---

## 46. Le Piège des Classes Wildcard TLM1 (`uvm_*_port/export/imp`), du Scroll Capturé et de l'Indexation (`build_docs.py`, `page_common.js`)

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

---

## 48. Le Piège des Redéclarations `const`/`let` et de la Validation JS Uniquement Lexicale (`app.js`, `verify_js_syntax.py`)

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

---

## 49. Le Piège des Panneaux Interactifs, Superpositions CSS/Iframe, Zoom SVG et Couplage Rigide des Chapitres (`tutorial_page.js`, `app_modals.js`, `style.css`, `build_tutorial.py`)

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

---

## 51. Audit Lighthouse & Optimisations Systémiques : Chargement Paresseux d'Iframe, Déduplication des Index JS/CSS, Reflows Forcés & Conformité WCAG (`index.html`, `app.js`, `page_builder_common.py`, `build_docs.py`, `style.css`)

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

---
