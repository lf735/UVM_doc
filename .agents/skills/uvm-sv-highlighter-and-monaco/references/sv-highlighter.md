# SystemVerilog Syntax Highlighter & Clickable Symbols



## Pièges et Bonnes Pratiques de la Coloration Syntaxique SystemVerilog & Multi-Langages

### L'Écrasement Sémantique des Tokens et l'Uniformité Monotone (Le Piège du "Tout-en-Violet")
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

### Le Piège du Préfixe `$` des Tâches et Fonctions Système (`$display`, `$cast`, `$time`)
- **Symptôme** : Les appels système fondamentaux de SystemVerilog (`$display`, `$cast`, `$time`, `$sformatf`, `$finish`, `$urandom_range`) s'affichaient sans coloration : le caractère `$` était isolé comme un opérateur de ponctuation générique (`.sv-op`), tandis que le nom de la tâche était rendu en texte noir ordinaire (`.sv-ident`).
- **Cause racine** : L'expression régulière du tokenizer analysait les opérateurs via `[#+\-*/%=&|~^!<>?:;.,()\[\]{}]` (incluant ou excluant `$`), tandis que l'analyse des identifiants utilisait `[a-zA-Z_][a-zA-Z0-9_]*` sans prise en compte du préfixe `$`.
- **Solution** :
  - Introduction d'une règle de tokenisation prioritaire dédiée :
    ```python
    r'(?P<SYSTEM_TF>\$[a-zA-Z_][a-zA-Z0-9_$]*)'
    ```
  - Attribué à la classe `.sv-system-tf` stylisée dans une nuance ambrée/orange vive (`#b35900` en clair, `#f0883e` en sombre).

### La Détection Contextuelle des Méthodes sans Parenthèses en SystemVerilog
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

### La Fragmentation des Opérateurs Multi-Caractères (`::`, `->`, `<=`, `&&`)
- **Symptôme** : Une expression comme `uvm_component::type_id` était découpée en :
  `<span class="sv-op">:</span><span class="sv-op">:</span>` au lieu d'un token unitaire `::`.
- **Cause racine** : Utilisation d'une classe de caractères Regex à un seul caractère `[#+\-*/%=&|~^!<>]` appliquée caractère par caractère.
- **Solution** :
  - Regex ordonné plaçant les opérateurs multi-caractères les plus longs en tête de l'alternative :
    ```python
    r'(?P<OP>::|->>|->|<=|>=|===|!==|==\?|!=\?|==|!=|&&|\|\||\+:|-:|\+:=|-:=|\+=|-=|\*=|/=|%=|&=|\|=|\^=|<<=|>>=|<<<=|>>>=|<<<|>>>|<<|>>|\+\+|--|\|->|\|=>|##|@@|#\(|[#+\-*/%=&|~^!<>?:;.,()\[\]{}])'
    ```
  - Les opérateurs composés sont ainsi émis sous un seul élément HTML propre et atomique (`<span class="sv-op">::</span>`).

### Le Piège de l'Échappement des Apostrophes dans `html.escape()` (`8'hA5`)
- **Symptôme** : Les nombres basés SystemVerilog (`8'hA5`, `32'hDEAD_BEEF`, `'0`, `'1`) généraient `<span class="sv-number">8&#x27;hA5</span>`.
- **Cause racine** : En Python 3.8+, `html.escape(s, quote=True)` remplace par défaut l'apostrophe `'` par l'entité `&#x27;`.
- **Bonne pratique** :
  - S'assurer que le tokenizer capture le littéral basé dans sa globalité via `\b\d+\s*\'[sS]?[bBoOdDhH]\s*[0-9a-fA-F_xzXZ]+\b` pour que le nombre entier soit encapsulé dans un unique span `.sv-number`.
  - Dans les suites de tests unitaires, vérifier la compatibilité des assertions sur les deux formes de chaîne (`'8\'hA5'` et `'8&#x27;hA5'`).

### La Duplication de Code de Coloration entre Scripts (`build_docs.py` vs `build_examples.py`)
- **Symptôme** : Initialement, `build_docs.py` possédait son propre tokenizer, et `build_examples.py` en possédait un second distinct. Les exemples interactifs n'avaient pas le même rendu que les sources officielles, et tout ajout de mot-clé devait être dupliqué dans deux fichiers.
- **Solution architecturale pérenne** :
  - Création d'un module unique et partagé `scripts/syntax_highlighter.py`.
  - `build_docs.py` et `build_examples.py` importent ce module comme source de vérité unique.
  - Ajout d'une suite de tests unitaires dédiée `scripts/test_syntax_highlighter.py` intégrée au cycle de recette automatisé.

---

## Le Piège des Liens de Code Cliquables : Balises `<span>` vs `<a>` dans les Code Studios

### Le Symptôme Observé
> *"Les liens dans le code des fichiers du code studio ne fonctionnent pas non plus."*  
> Dans les exemples interactifs, les types et classes UVM (ex: `uvm_component`, `uvm_tlm_fifo`) mis en évidence dans le code source étaient visuellement indiqués comme cliquables (`cursor: pointer`, soulignement bleu au survol), mais un clic dessus ne déclenchait aucune action.

### L'Anatomie du Piège
1. **Nature des balises dans les tableaux de coloration syntaxique** :
   Dans [`scripts/syntax_highlighter.py`](../../../../scripts/syntax_highlighter.py), les identifiants UVM cliquables dans les lignes de code sont générés sous forme de balises `<span>` :
   ```html
   <span class="sv-uvm-type clickable-uvm-sym" data-sym="uvm_component" title="Click to view uvm_component documentation">uvm_component</span>
   ```
   Cette utilisation de `<span>` plutôt que de `<a>` est volontaire : elle évite les conflits d'imbrication d'ancres avec les numéros de ligne (`<td class="ln"><a href="#L10">10</a>`) et maintient la conformité HTML5 dans les tables de code.
2. **Le piège de la délégation d'événements** :
   Dans le contrôleur unifié [`js/page_common.js`](../../../../js/page_common.js), le gestionnaire central de clics débutait par :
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

## Le Piège des Méthodes Communes Ambiguës dans le Code Studio & Inférence de Contexte Statique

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
