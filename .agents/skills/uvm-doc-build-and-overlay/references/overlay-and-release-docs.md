# Multi-Version Overlay, Navigation Tree & Release Docs



## Leçons Tirées sur l'Architecture d'Arborescence & Navigation Multi-Onglets

### L'Infiltration des En-Têtes de Licence / Copyright dans l'AST et les Pages Générées
- **Symptôme** : Dans les fichiers sources sans bloc de documentation NaturalDocs formel (ex. `uvm_sequencer_analysis_fifo.svh`, `uvm_spell_chkr.svh`, `uvm_resource_converter.svh`), le résumé de classe affichait le texte brut de la licence Apache et du copyright (`Copyright 2007-2011 Mentor Graphics... All Rights Reserved Worldwide`).
- **Cause racine** : L'analyseur AST Python (`build_uvm_source_db.py:parse_doc_above`) cherchait les commentaires immédiatement au-dessus de la ligne de déclaration `class ...`. Lorsque aucun commentaire de doc n'était présent, la remontée atteignait l'en-tête de fichier de licence/copyright et le capturait comme docstring de la classe.
- **Solution architecturale pérenne** :
  1. Détection systématique des en-têtes légaux dans `clean_doc_comment()` : si le bloc commence par `copyright`, `all rights reserved` ou `licensed under the apache license`, le bloc entier est ignoré sauf si une vraie balise de doc (`CLASS:`, `Function:`) apparaît plus bas.
  2. Garde-fou défensif dans le générateur HTML (`build_docs.py`) : toute description contenant des mentions légales est interceptée et remplacée par une description technique propre (`Class <name> defined in src/<file>`).
  3. Résultat : 0 mention de copyright parasite résiduelle dans les bases de données et les pages générées.

### Les Titres de Groupes comme Pages d'Accueil de Sections (Section Overviews)
- **Symptôme** : Cliquer sur le titre d'une grande section dans le menu de gauche ne faisait que déplier/replier la liste, forçant l'utilisateur à chercher et cliquer sur un élément enfant nommé "Overview".
- **Solution architecturale** :
  - Lors de l'analyse du menu (`build_docs.py:parse_snippet`), si le premier enfant d'un groupe est un fichier d'aperçu (`Overview`), son URL est attachée directement à l'en-tête du groupe sous la propriété `overviewHref`, et cet enfant est retiré de la liste des sous-éléments pour éviter la redondance.
  - L'en-tête du groupe dans le menu combine un lien cliquable (`.nav-group-title-link`) qui ouvre la page d'overview, et un bouton chevron distinct (`.nav-group-chevron-btn`) dédié au dépliement/repliement.

### Les Fils d'Ariane Intermédiaires Cliquables & Élimination du Segment Technique "Overviews"
- **Symptôme** : Les fils d'Ariane (`doc-breadcrumbs`) affichaient des catégories intermédiaires non cliquables (`<span>`) ou inséraient un segment technique `Overviews` sans valeur ajoutée pour l'utilisateur (`Home / Overviews / Core Base Classes`).
- **Solution** :
  - Construction d'un index ascendant hiérarchique reliant chaque page à la chaîne de ses groupes parents et à leurs pages d'overview respectives.
  - Suppression automatique du préfixe de dossier physique `overviews/` dans la hiérarchie affichée : les aperçus de premier niveau affichent `Home / Nom de la section`, tandis que les sous-groupes affichent `Home / Section Parente / Sous-Section`.
  - Clics interceptés dans `doc_page.js` pour communiquer via `window.parent.location.hash` sans recharger les iframes.

### Alignement et Hiérarchie de l'Arborescence dans la Barre Latérale
- **Symptôme** : Les sous-groupes imbriqués (comme `TLM1`, `TLM2`, `Register Model`) subissaient un décalage horizontal inline arbitraire (`margin-left: 0.5rem; font-size: 0.775rem`) causant un désalignement avec les éléments frères et parents.
- **Solution** :
  - Standardisation de la taille et de la structure de tous les en-têtes de groupes.
  - Utilisation d'un guide visuel d'arborescence CSS moderne : chaque conteneur de sous-éléments (`.nav-group-items`) possède une bordure fine à gauche (`border-left: 1px solid var(--border-subtle);`) avec une indentation maîtrisée (`0.85rem`).
  - Alignement au pixel près des éléments racine uniques (`.nav-single-item`) avec les en-têtes de groupes.

### La Sous-Barre de Navigation Pleine Largeur (Full-Width Navigation Sub-Bar)
- **Symptôme** : L'intégration des 4 onglets majeurs de navigation (`Documentation`, `Source Tree`, `Examples`, `Index A-Z`) dans la colonne latérale restreinte (320px) créait un encombrement visuel et comprimait les libellés.
- **Solution** :
  - Déplacement de ces 4 sections dans une sous-barre horizontale dédiée (`<nav class="app-subbar">`) occupant 100% de la largeur de l'écran directement sous le header principal.
  - Chaque section dispose d'une icône vectorielle explicite et d'un grand confort de lecture, tout en libérant l'intégralité de la hauteur de la barre latérale pour la recherche et l'arbre de navigation.

---

## Architecture Overlay Unifiée Multi-Versions (10 Releases), Rendu NaturalDocs/Markdown & Résolution des Liens Source (`uvm_version_overlay.py`, `uvm_prose_bridge.py`, `doc_page.js`, `app.js`, `app_utils.js`)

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

## Unification des Renderers 1.2 / 1800.2, Infobulles Éphémères & Exploitation des Markdown `uvm-versions/*/` (`uvm_version_overlay.py`, `build_docs.py`, `uvm_release_docs.py`, `build_release_notes.py`, `page_common.js`)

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

---
