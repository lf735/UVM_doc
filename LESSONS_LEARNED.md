# Retours d'Expérience & Leçons Tirées (Lessons Learned)
## Guide Pratique des Pièges Évités & Bonnes Pratiques d'Architecture Web

Ce document récapitule les incidents techniques réels, les pièges de bas niveau rencontrés durant le développement de la plateforme **UVM 1.2 Interactive Documentation**, et les solutions architecturales pérennes mises en œuvre pour les résoudre définitivement.

---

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

## 12. Pièges et Bonnes Pratiques de la Coloration Syntaxique SystemVerilog & Multi-Langages

### Piège 12.1 : L'Écrasement Sémantique des Tokens et l'Uniformité Monotone (Le Piège du "Tout-en-Violet")
- **Symptôme** : Dans les versions initiales, les mots-clés de contrôle (`if`, `case`, `return`), les déclarations structurelles (`class`, `module`, `task`, `function`), les types primitifs (`logic`, `bit`, `int`, `void`, `string`), les qualificateurs OOP (`virtual`, `rand`, `local`) et les classes UVM étaient tous regroupés dans une liste unique de mots-clés sous la même classe `.sv-keyword` (#af00db en clair, #c58af9 en sombre).
- **Conséquence UX** : Le code était visuellement plat et difficile à scanner pour un ingénieur de vérification. Impossible de repérer en un coup d'œil la frontière entre la structure d'une classe, ses types et ses structures de contrôle.
- **Solution architecturale** :
  - Décomposition stricte en catégories de tokens spécialisées :
    - `.sv-keyword` : Mots-clés de contrôle et exécution (`if`, `else`, `case`, `for`, `fork`, `join`, `begin`, `end`, etc.).
    - `.sv-keyword-decl` : Mots-clés de déclaration (`class`, `module`, `task`, `function`, `package`, `typedef`, etc.).
    - `.sv-type` : Types de données IEEE 1800 (`bit`, `logic`, `byte`, `int`, `time`, `string`, `void`, etc.).
    - `.sv-qualifier` : Modificateurs d'accès et de stockage (`virtual`, `local`, `protected`, `rand`, `static`, etc.).
    - `.sv-constant` : Littéraux constants (`null`, `this`, `super`, `UVM_LOW`, `UVM_NONE`, `UVM_ALL_ON`, etc.).
  - Palette CSS haute lisibilité inspirée des IDEs modernes (VS Code, JetBrains, DVT Eclipse) avec contrastes conformes WCAG AA.

### Piège 12.2 : Le Piège du Préfixe `$` des Tâches et Fonctions Système (`$display`, `$cast`, `$time`)
- **Symptôme** : Les appels système fondamentaux de SystemVerilog (`$display`, `$cast`, `$time`, `$sformatf`, `$finish`, `$urandom_range`) s'affichaient sans coloration : le caractère `$` était isolé comme un opérateur de ponctuation générique (`.sv-op`), tandis que le nom de la tâche était rendu en texte noir ordinaire (`.sv-ident`).
- **Cause racine** : L'expression régulière du tokenizer analysait les opérateurs via `[#+\-*/%=&|~^!<>?:;.,()\[\]{}]` (incluant ou excluant `$`), tandis que l'analyse des identifiants utilisait `[a-zA-Z_][a-zA-Z0-9_]*` sans prise en compte du préfixe `$`.
- **Solution** :
  - Introduction d'une règle de tokenisation prioritaire dédiée :
    ```python
    r'(?P<SYSTEM_TF>\$[a-zA-Z_][a-zA-Z0-9_$]*)'
    ```
  - Attribué à la classe `.sv-system-tf` stylisée dans une nuance ambrée/orange vive (`#b35900` en clair, `#f0883e` en sombre).

### Piège 12.3 : La Détection Contextuelle des Méthodes sans Parenthèses en SystemVerilog
- **Symptôme** : En SystemVerilog, une fonction ou tâche sans arguments peut être déclarée ou implémentée sans parenthèses vides :
  ```systemverilog
  function void uvm_component::m_do_pre_abort;
  pre_abort();
  ```
  Un tokenizer classique basé uniquement sur un lookahead `(` identifiait `pre_abort()` comme méthode, mais laissait `m_do_pre_abort` en texte ordinaire (`sv-ident`) !
- **Solution** :
  - Détection contextuelle bidirectionnelle (lookahead et lookbehind) :
    1. Si l'identifiant est immédiatement suivi d'une parenthèse ouvrante `(` -> `.sv-method`.
    2. Si l'identifiant est précédé de l'opérateur de portée `::` et que la ligne contient une déclaration `function` ou `task` ou se termine par `;` -> `.sv-method`.
    3. Si l'identifiant appartient au dictionnaire des méthodes canoniques du cycle de vie UVM (`KNOWN_UVM_METHODS` : `build_phase`, `connect_phase`, `run_phase`, `raise_objection`, `drop_objection`, `start_item`, `create`, etc.) -> `.sv-method`.

### Piège 12.4 : La Fragmentation des Opérateurs Multi-Caractères (`::`, `->`, `<=`, `&&`)
- **Symptôme** : Une expression comme `uvm_component::type_id` était découpée en :
  `<span class="sv-op">:</span><span class="sv-op">:</span>` au lieu d'un token unitaire `::`.
- **Cause racine** : Utilisation d'une classe de caractères Regex à un seul caractère `[#+\-*/%=&|~^!<>]` appliquée caractère par caractère.
- **Solution** :
  - Regex ordonné plaçant les opérateurs multi-caractères les plus longs en tête de l'alternative :
    ```python
    r'(?P<OP>::|->>|->|<=|>=|===|!==|==\?|!=\?|==|!=|&&|\|\||\+:|-:|\+:=|-:=|\+=|-=|\*=|/=|%=|&=|\|=|\^=|<<=|>>=|<<<=|>>>=|<<<|>>>|<<|>>|\+\+|--|\|->|\|=>|##|@@|#\(|[#+\-*/%=&|~^!<>?:;.,()\[\]{}])'
    ```
  - Les opérateurs composés sont ainsi émis sous un seul élément HTML propre et atomique (`<span class="sv-op">::</span>`).

### Piège 12.5 : Le Piège de l'Échappement des Apostrophes dans `html.escape()` (`8'hA5`)
- **Symptôme** : Les nombres basés SystemVerilog (`8'hA5`, `32'hDEAD_BEEF`, `'0`, `'1`) généraient `<span class="sv-number">8&#x27;hA5</span>`.
- **Cause racine** : En Python 3.8+, `html.escape(s, quote=True)` remplace par défaut l'apostrophe `'` par l'entité `&#x27;`.
- **Bonne pratique** :
  - S'assurer que le tokenizer capture le littéral basé dans sa globalité via `\b\d+\s*\'[sS]?[bBoOdDhH]\s*[0-9a-fA-F_xzXZ]+\b` pour que le nombre entier soit encapsulé dans un unique span `.sv-number`.
  - Dans les suites de tests unitaires, vérifier la compatibilité des assertions sur les deux formes de chaîne (`'8\'hA5'` et `'8&#x27;hA5'`).

### Piège 12.6 : La Duplication de Code de Coloration entre Scripts (`build_docs.py` vs `build_examples.py`)
- **Symptôme** : Initialement, `build_docs.py` possédait son propre tokenizer, et `build_examples.py` en possédait un second distinct. Les exemples interactifs n'avaient pas le même rendu que les sources officielles, et tout ajout de mot-clé devait être dupliqué dans deux fichiers.
- **Solution architecturale pérenne** :
  - Création d'un module unique et partagé `scripts/syntax_highlighter.py`.
  - `build_docs.py` et `build_examples.py` importent ce module comme source de vérité unique.
  - Ajout d'une suite de tests unitaires dédiée `scripts/test_syntax_highlighter.py` intégrée au cycle de recette automatisé.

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

## 14. Le Piège des Liens de Code Cliquables : Balises `<span>` vs `<a>` dans les Code Studios

### Le Symptôme Observé
> *"Les liens dans le code des fichiers du code studio ne fonctionnent pas non plus."*  
> Dans les exemples interactifs, les types et classes UVM (ex: `uvm_component`, `uvm_tlm_fifo`) mis en évidence dans le code source étaient visuellement indiqués comme cliquables (`cursor: pointer`, soulignement bleu au survol), mais un clic dessus ne déclenchait aucune action.

### L'Anatomie du Piège
1. **Nature des balises dans les tableaux de coloration syntaxique** :
   Dans [`scripts/syntax_highlighter.py`](file:///c:/Users/uf755lfr/Perso/UVM_doc/scripts/syntax_highlighter.py), les identifiants UVM cliquables dans les lignes de code sont générés sous forme de balises `<span>` :
   ```html
   <span class="sv-uvm-type clickable-uvm-sym" data-sym="uvm_component" title="Click to view uvm_component documentation">uvm_component</span>
   ```
   Cette utilisation de `<span>` plutôt que de `<a>` est volontaire : elle évite les conflits d'imbrication d'ancres avec les numéros de ligne (`<td class="ln"><a href="#L10">10</a>`) et maintient la conformité HTML5 dans les tables de code.
2. **Le piège de la délégation d'événements** :
   Dans le contrôleur unifié [`js/page_common.js`](file:///c:/Users/uf755lfr/Perso/UVM_doc/js/page_common.js), le gestionnaire central de clics débutait par :
   ```javascript
   const link = e.target.closest('a');
   if (!link) return;
   ```
   Puisque l'élément cliqué était un `<span>` et ne se trouvait à l'intérieur d'aucune balise `<a>`, `link` valait systématiquement `null` et le gestionnaire retournait immédiatement sans exécuter la moindre action.

### La Solution
Intercepter `.clickable-uvm-sym` au plus haut niveau de la chaîne de délégation d'événements, indépendamment du type de balise (`span` ou `a`) :
```javascript
// 1. Clickable UVM Symbols (spans in Code Studio or <a> badges in headers)
const symEl = e.target.closest('.clickable-uvm-sym');
if (symEl) {
  e.preventDefault();
  const sym = symEl.getAttribute('data-sym') || symEl.textContent.trim();
  if (sym && window.parent && window.parent !== window) {
    window.parent.postMessage({
      type: 'openDocView',
      symbol: sym,
      url: `docs_view/base/${sym}-svh.html`
    }, '*');
  }
  try {
    if (window.parent && window.parent.openDocView) {
      window.parent.openDocView(`docs_view/base/${sym}-svh.html`, sym);
    }
  } catch (err) { }
  return;
}

// 2. Traitement ultérieur réservé aux balises <a>
const link = e.target.closest('a');
if (!link) return;
```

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

## 16. L'Uniformisation des Conteneurs de Code (`src-code-container` & `studio-code-container`) : Factorisation Génération & Contrôleur Partagé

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

## 18. Le Piège du Scroll Horizontal Global sur la Barre d'Outils (`position: sticky` vs Défilement Interne)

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

## 19. Le Piège de la Gouttière Défilante & Les Numéros de Lignes Pinned (`position: sticky; left: 0`)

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

## 20. Le Piège des Ligatures Typographiques dans le Code Source (`!=` transformé en `≠`)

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

## 21. Architecture et Intégration d'Outils d'Éditeur de Code Hybrides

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
   - **Règle** : Pré-extraire via [`scripts/generate_quick_symbols.py`](file:///c:/Users/uf755lfr/Perso/UVM_doc/scripts/generate_quick_symbols.py) un dictionnaire compact [`js/uvm_symbol_quick.js`](file:///c:/Users/uf755lfr/Perso/UVM_doc/js/uvm_symbol_quick.js) (~440 Ko) contenant les classes, macros et méthodes clés avec leur fichier, ligne, signature et docstring.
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

## 22. Effondrement de Hauteur du Conteneur avec Monaco Editor en Position Absolue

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

## 31. Le Piège des Méthodes Communes Ambiguës dans le Code Studio & Inférence de Contexte Statique

### Le Symptôme Observé
> *"Dans le code d'un exemple, quand je clique sur une méthode courante comme `write()`, `get()`, `create()` ou `connect()`, le navigateur ne sait pas quelle classe ouvrir ou ouvre une classe sans rapport."*  
> De plus, des signaux matériels ou des ports de modules SystemVerilog portant des noms courants (ex. `.reset(reset)`, `.size(size)`, `.parent(this)`) risquaient d'être marqués à tort comme symboles UVM cliquables.

### L'Anatomie du Piège
En SystemVerilog et en programmation orientée objet, de nombreuses classes sans lien de parenté direct partagent des noms de méthodes identiques :
- `write()` est implémentée simultanément par `uvm_analysis_port`, `uvm_subscriber`, `uvm_tlm_analysis_fifo`, `uvm_reg`, `uvm_mem`, etc.
- Un tokenizer naïf basé sur un dictionnaire de mots-clés ne peut deviner l'objet receveur de l'appel.
- Par ailleurs, les connexions de ports matériels par nom (`.port_name(signal)`) et les arguments nommés de constructeurs ressemblent syntaxiquement à des invocations de méthodes, créant des faux-positifs perturbants dans la coloration syntaxique et l'interactivité.

### La Solution Appliquée
1. **Inférence statique de contexte dans `scripts/syntax_highlighter.py`** :
   - **Variables typées** : Détection des déclarations `Type variable;` (ex. `uvm_phase phase;`) afin d'assigner l'attribut `data-sym-owner="uvm_phase"` lors des appels ultérieurs `phase.raise_objection(...)`.
   - **Résolutions de portée statique** : Détection des syntaxes `Scope::method()` (ex. `uvm_config_db#(int)::set(...)`) pour associer directement `data-sym-owner="uvm_config_db"`.
   - **Classes dérivées englobantes** : Détection des définitions virtuelles au sein de `class my_test extends uvm_test; virtual task run_phase(...);` pour assigner `data-sym-base="uvm_test"`.
2. **Garde-fous stricts anti-faux-positifs** :
   - Exclusion systématique des connexions de ports matériels `.reset(reset)`.
   - Exclusion des déclarations de signaux ou variables primitives `logic`, `wire`, `int` ayant des noms partagés avec des méthodes UVM.
   - Exclusion des arguments nommés de constructeurs `.parent(this)`.
3. **Popover de désambiguïsation ergonomique (`sym-disambig-popover`)** :
   - Lorsque le contexte statique ne permet pas de déduire une classe unique pour une méthode polymorphe, le clic utilisateur fait apparaître un popover contextuel élégant listant l'ensemble des classes détentrices.
   - Prise en charge complète de l'accessibilité : focus automatique sur la première option, navigation au clavier (Flèches Haut/Bas, Entrée, Échap) et fermeture automatique lors d'un clic extérieur ou perte de focus.

### La Règle d'Or
Ne jamais naviguer à l'aveugle sur un identifiant polymorphe ou partagé. Combiner l'inférence lexicale statique en amont lors de la tokenisation et un menu de désambiguïsation interactif au runtime lorsque l'ambiguïté subsiste.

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

## 37. Le Piège de Dépendance Python `bs4` en CI (`verify_source_notes.py`)

### Le Symptôme Observé
> *"Le déploiement GitHub Actions échoue sur `scripts/verify_source_notes.py` avec `ModuleNotFoundError: No module named 'bs4'`."*

### L'Anatomie du Piège
Bien que toute la chaîne de build et de test repose sur la bibliothèque standard Python, `verify_source_notes.py` importait `BeautifulSoup` (`bs4`), absent de l'environnement CI minimal sans `pip install`.

### La Solution Appliquée (`scripts/verify_source_notes.py`)
Remplacement de `BeautifulSoup` par un parseur dédié `_SourceNotesParser(HTMLParser)` basé uniquement sur `html.parser.HTMLParser` (avec gestion explicite des balises auto-fermantes `VOID_TAGS`), éliminant la dépendance externe tout en réduisant le temps d'exécution de ~6,6 s à ~1,8 s.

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

## 39. Le Piège du `focus()` Bloqué par `transition: visibility` dans la Recherche Modale

### Le Symptôme Observé
> *"Lors du clic sur la recherche modale, le champ de recherche n'est pas actif / présélectionné pour taper directement au clavier."*

### L'Anatomie du Piège
`.search-modal-backdrop` utilisait `visibility: hidden` avec `transition: opacity 0.2s ease, visibility 0.2s ease`. Lors de l'ajout de `.open`, un `focus()` synchrone pouvait être ignoré par le navigateur tant que la visibilité ou le cycle de clic sur `#search-trigger` n'était pas finalisé.

### La Solution Appliquée (`css/style.css`, `js/app.js`)
- Sur `.search-modal-backdrop.open`, passage immédiat à `visibility: visible` (`transition: opacity 0.2s ease, visibility 0s`).
- Ajout de `focusSearchInput(selectAll)` dans `js/app.js`, exécutant `focus({ preventScroll: true })` et `select()` immédiatement, au `requestAnimationFrame`, puis à `+50 ms`.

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

## 42. Le Piège du Reset Global `* { margin: 0; padding: 0; }` sur les Listes à Puces (`.CBody`)

### Le Symptôme Observé
> *"Les bullet points sont affichés dans la marge."*

### L'Anatomie du Piège
Le reset CSS global `* { box-sizing: border-box; margin: 0; padding: 0; }` met à zéro le `padding-left` par défaut des navigateurs sur `<ul>` et `<ol>`. Comme `list-style-position` vaut `outside` par défaut et qu'aucune règle spécifique ne restaurait le retrait sur `.CBody ul` / `.CBody ol`, les puces des pages de documentation Natural Docs se retrouvaient projetées hors du bloc de texte, dans la marge gauche.

### La Solution Appliquée (`css/style.css`, `scripts/verify_shell_layout.py`)
- Ajout explicite de `padding-left: 1.5rem;`, `margin: 0.5rem 0 1rem 0;`, `list-style-type: disc;` / `decimal;` et d'un espacement de ligne sur `.CBody ul`, `.CBody ol`, `.CBody li` et les sous-listes imbriquées.
- Ajout d'une assertion de non-régression dans `scripts/verify_shell_layout.py` vérifiant la présence de `padding-left` sur `.CBody ul, .CBody ol`.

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

## 50. Architecture Duale de l'Éditeur de Code : Vue Classique par Défaut, Monaco à la Demande & Pièges de Cohabitation (`page_common.js`, `style.css`, `verify_code_editor_tools.py`)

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

