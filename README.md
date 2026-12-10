# UVM Interactive Documentation & Source Explorer (UVM 1.2 & IEEE 1800.2)

A modern, dynamic web documentation platform and SystemVerilog source code explorer covering **Accellera UVM 1.2** (default) as well as all **9 official IEEE 1800.2-2017 and IEEE 1800.2-2020 Accellera releases** (`2017-0.9`, `2017-1.0`, `2017-1.1`, `2020-1.0`, `2020-1.1`, `2020-2.0`, `2020-3.0`, `2020-3.1`, `2020-3.2`).

Ready for local browsing (including `file:///`) and automated continuous deployment to **GitHub Pages**.

---

## 🚀 Key Features

- **Multi-Version Portal & Standard Evolution (`UVM 1.2` + `IEEE 1800.2-2017 / 2020`)**:
  - **Unified Single-Doc Overlay (`docs_view/`)** across all **10 official Accellera UVM releases** (`1.2` default, `2017-0.9/1.0/1.1`, `2020-1.0/1.1/2.0/3.0/3.1/3.2`) using a 10-bit version bitmask (`vm`) for instant live in-place switching, dynamic signature/parent swapping, optional **"Show other versions"** ghost mode, and **10 dedicated `src_view/` trees** (`src_view/` + `versions/<id>/src_view/`).
  - Hybrid IEEE 1800.2 documentation combining SystemVerilog/C AST extraction (including package-level functions & added macros), NaturalDocs/Markdown prose formatting (`uvm_prose_bridge.py`), Accellera annotations (`@uvm-ieee`, `@uvm-accellera`, `@uvm-contrib`, `@uvm-compat`), and clearly badged UVM 1.2 inherited prose (Apache 2.0).
  - Interactive **Compare Versions (API Diff)** explorer (`compare_versions.html` / `#/compare`) with signature diffs, regex/subsystem/tag filters, and direct source deep links.
  - Enriched **UVM 1.2 → IEEE 1800.2 Migration Guide** (`migration_guide.html` / `#/migration`) featuring a 4-step migration roadmap, `localStorage`-persisted interactive checklist, before/after SystemVerilog patterns (`uvm_policy`, `uvm_init()`, `uvm_config_db`, `uvm_compat_pkg` from `compat/README.md`), known IEEE deviations summary, and live-searchable AST diff tables (48 added / 15 removed classes, 19 inheritance changes, 139 signature diffs, removed/added methods & macros).
  - Dedicated **Release Notes & IEEE 1800.2 Deviations** explorer (`release_notes.html` / `#/release-notes`) extracting all 9 Accellera `README.md` Mantis errata tables, `DEVIATIONS.md` entries, and upstream reporting guidelines, plus clickable **`IEEE Deviation`** badges (and ephemeral explanatory popovers on all `@uvm-*` / lifecycle badges) directly on affected APIs.
  - Unified **Search / Index A-Z (`6,113` items)**, **Quick Symbols (`uvm_symbol_quick.js`: 377 classes, 1,234 macros, 1,394 methods)**, and **RAG V2 (`data/rag_*`)** strictly filtered client-side to the active version (`vm` bitmask, including top-level functions and inherited RAG resolutions), plus shared **Interactive Tutorial** & **39 Example Studios**.
- **Dynamic Interactive Web Portal**: Fast, responsive layout with single-page navigation and deep-linking.
- **Interactive UVM 1.2 Step-by-Step Tutorial Course (13 Chapters)**:
  - Guided progression from verification fundamentals (V-Cycle, Architect / Designer / Verifier role split, Stimuli / Checks / Metrics separation) through minimal stimuli to production techniques (Factory, Scoreboard, SVA, Coverage, Layered & Virtual Sequences, Callbacks, Report Catcher, Phasing/Heartbeat, RAL, TLM-2.0 Sockets, DPI-C, and Vertical Reuse).
  - Interactive Cytoscape.js architecture diagrams, Mermaid sequence/flow diagrams, `diff2html` incremental diffs, self-check quizzes with `localStorage` progress tracking, and a **4-in-1 Dynamic Capstone Explorer** with layer build-up replay and click-back navigation.
  - Contextual `← Back to Tutorial` return navigation whenever jumping into reference docs or example studios.
- **Interactive UVM 1.2 Examples Studio**:
  - Full interactive integration of **39 Accellera UVM 1.2 example suites** across `uvm-1.2/examples/`.
  - **Multi-File Code Studio**: Tabbed viewer across all project files with syntax highlighting, line anchors (`#Lxx`), and clickable UVM class references.
  - **Clickable UVM Symbols & Disambiguation Popover**: Enriched tokenization across all studios for UVM macros, types, methods, and constants with static context inference (owner/base class detection). When clicking ambiguous methods implemented across multiple classes, an interactive popover enables instant direct navigation to the exact class documentation.
  - **Visual Flow Stepper**: Interactive step-by-step execution timeline on the 5 pillar examples (*Phases, Objections, TLM-1 FIFO, TLM-2 Non-Blocking, RAL Primer*) with topology highlighting, synchronous code focusing, and terminal log inspection.
  - **Simulation Console**: Tabbed execution commands for Questa, VCS, and Xcelium with authentic Accellera UVM report simulation logs and severity filters.
  - **Dual File & Archive Downloads**: 1-click download of individual raw files or client-side ZIP archive creation for complete project suites.
  - **Bidirectional Linking**: Reference documentation pages feature contextual *"💡 Practical Example"* callouts linking directly into the interactive studios.
- **Interactive Inherited Class Members View**: Complete ancestor hierarchy display on class documentation pages (`docs_view`) showing all inherited tasks and functions in a unified oldest-to-newest list, with method signatures, version-aware ghost status, and direct links to exact parent definitions (`anc::member`).
- **AST-Augmented API & DPI Coverage**: Automatic completion of missing public APIs (`Additional APIs`), macros, orphan classes, and `uvm_dpi` SV↔C bindings from the SystemVerilog/C AST, collapsible `Internal / Implementation Details` sections for `m_*` symbols integrated into the TOC, and direct source links for undocumented members.
- **Interactive Wildcard Variant Resolver (`uvm_*_port / export / imp`)**: Integrated variant selector inside the floating breadcrumb pill to resolve wildcard TLM1 documentation pages into any of the 63 concrete implementations (updating headings, cross-references, asterisk-list blocks, TOC, copy-link anchors, and direct source links), plus an interactive disambiguation popover when clicking wildcard source links in `_*_` mode.
- **Deep Anchor Navigation & Auto-Expansion**: Intelligent auto-expansion of collapsed containers (inherited methods sections, `<details>`, derived classes cards) when navigating via anchor hashes, symbol clicks, or cross-frame `postMessage` requests.
- **Google Developers Inspired Design**: High-contrast, crystal-clear typography (Google Sans & Roboto) with a refined Google Blue color scheme matching official documentation such as Google Apps Script and Google Cloud reference docs.
- **Modern Vector UML & Architecture Diagrams**: All 21 legacy low-resolution Accellera `uvm_ref_*.gif` diagrams in `docs_view` are replaced by crisp, high-DPI inline SVGs (`scripts/doc_diagrams.py`) with layered z-order, standardized UML markers, and automatic semicircular line jumps at orthogonal crossings, plus a per-diagram **Modern / Classic** toggle to switch back to the original GIF.
- **Full Syntax Highlighting in Documentation**: Syntax-highlighted code blocks, command-line snippets, and API prototypes with language badges and 1-click clipboard copy buttons.
- **SystemVerilog Web Source Viewer**: Complete syntax highlighting, clickable line numbers (`#Lxx`), copy buttons, and raw downloads for all 155 source files (`.sv`, `.svh`, `.c`, `.h`).
- **Bidirectional Deep Linking**:
  - Class and macro reference pages include prominent **"View Source"** buttons jumping directly to their definition lines in the source code.
  - Source files include a **"Documentation"** button returning directly to the reference manual.
- **Split-Screen Mode**: View API documentation and SystemVerilog implementation side-by-side with an interactive resizable divider.
- **Instant Symbol & Full-Text Search**: Live search modal across 880+ classes, methods, macros, and source files with keyboard navigation (`/` or `Ctrl+K`).
- **Dark & Light Mode**: Seamless theme switching with local storage persistence and real-time iframe synchronization.
- **100% English Documentation**: All menus, titles, descriptions, and user interface elements in English.
- **Static Site Generation**: Pre-built via Python build scripts (`requirements-ci.txt`); runs on GitHub Pages or any static HTTP server without backend application servers.

---

## 📁 Repository Structure

```text
UVM_doc/
├── .github/
│   └── workflows/
│       └── deploy.yml        # GitHub Actions continuous deployment workflow
├── config/
│   ├── rag_intent_catalog.json # Curated UVM verification intent & synonym catalog
│   ├── rag_models.json       # Catalog of AI embedding models (ratings, sizes, paths)
│   └── rag_prompts.json      # 15 starter natural language queries
├── css/
│   └── style.css             # Unified stylesheet (theme variables, syntax colors, layout)
├── js/
│   ├── app.js                # Core SPA application (router, search, theme, split view)
│   ├── app_modals.js         # Search modal, Search Pilot & image zoom modal controllers
│   ├── app_utils.js          # URL normalization & shared SPA helpers
│   ├── code_studio.js        # On-demand Monaco Editor, find widget & quick-info hover
│   ├── compare_versions.js   # Cross-version API diff explorer controller
│   ├── doc_page.js           # Shared controller for docs_view reference pages
│   ├── example_page.js       # Controller for interactive example studios & ZIP downloads
│   ├── home.js               # Landing page workspace & recent items controller
│   ├── page_common.js        # Shared iframe controller (TOC, ScrollSpy, anchors, badges)
│   ├── rag_engine.js         # Client-side RAG & vector similarity search engine
│   ├── tutorial_page.js      # Controller for modular tutorial, Cytoscape, Mermaid, diff2html & quizzes
│   ├── tutorial_meta.js      # Generated tutorial manifest for home.html progress & featured cards
│   └── search_data.js        # Generated index (untracked, built at deployment & locally)
├── scripts/
│   ├── build_docs.py         # Python build script generating unified docs_view, 10 src_view trees, and nav data
│   ├── uvm_version_overlay.py # 10-bit vm overlay compiler, unified class/method renderers, and deviation/src maps
│   ├── uvm_release_docs.py   # Parses uvm-versions/*/ README.md, DEVIATIONS.md & compat/README.md
│   ├── uvm_prose_bridge.py   # Hybrid NaturalDocs/Markdown prose parser (lists, alpha lists, | code blocks, tables)
│   ├── build_1800_2_docs.py  # Generates per-version src_view/ trees under versions/<id>/src_view/
│   ├── build_version_diffs.py # Computes cross-version AST diff snapshots (data/version_diffs.json & js/version_diffs.js)
│   ├── build_migration_guide.py # Generates interactive migration_guide.html with checklist, compat guide & AST diff tables
│   ├── build_release_notes.py # Generates filterable release_notes.html from Accellera README.md & DEVIATIONS.md
│   ├── doc_diagrams.py       # Modern vector SVG UML/architecture diagrams replacing legacy uvm_ref_*.gif assets
│   ├── build_examples.py     # Python generator for all 39 interactive example studios
│   ├── build_tutorial.py     # Jinja2 + markdown-it-py + PyYAML modular generator for tutorial chapters
│   ├── build_rag_embeddings.py # Generates unified RAG chunks, graph & dense vector embeddings with vm masks
│   ├── build_uvm_source_db.py # Python parser extracting classes, methods, overrides, and macros
│   ├── generate_quick_symbols.py # Unified symbol extractor with vm masks, methods, constants & parentByVer
│   ├── query_uvm_db.py       # Interactive CLI explorer tool for terminal navigation
│   ├── run_tests.py          # Unified test runner executing all 14 verification suites
│   ├── syntax_highlighter.py # Unified high-fidelity tokenizer for SystemVerilog, UVM, C/DPI & Makefiles
│   ├── test_syntax_highlighter.py # Automated unit test suite for syntax tokenization & clickable symbols
│   ├── verify_code_editor_tools.py # Verification suite for code editor tools & clickable UVM symbols
│   ├── verify_examples.py    # Automated verification suite for interactive examples
│   ├── verify_tutorial.py    # Data-driven verification suite for tutorial chapters, Capstone & cross-links
│   ├── verify_inherited_members.py # Verification suite for class inheritance & inherited members
│   ├── verify_js_syntax.py   # V8 JavaScript syntax & redeclaration verification suite
│   ├── verify_multiversion.py # Verification suite for unified overlay, 10 src_view trees, RAG vm & UI
│   ├── verify_source_notes.py # Verification suite for source notes & Apache license hygiene
│   └── verify_stepper_calibration.py # Verification suite for stepper scenarios & terminal logs
├── data/
│   ├── uvm_source_database.json # Complete hierarchical, bidirectional & indexed database (5.55 MB)
│   ├── uvm_source_database.sqlite # Relational 3NF SQLite database with indexes (2.11 MB)
│   ├── uvm_source_database.js   # Browser JS bundle for local file:// execution (5.59 MB)
│   └── uvm_dpi_database.json    # Dedicated DPI SystemVerilog <-> C bindings database (24 KB)
├── docs_view/                # Modernized, responsive UVM 1.2 reference HTML pages
├── examples_view/            # 39 interactive UVM 1.2 multi-file example studios
├── tutorial_content/         # Modular tutorial manifest, capstone graph YAML, and per-chapter .md files
├── tutorial_src/             # Progressive SystemVerilog/C Packet-ALU sources
├── tutorial_view/            # Generated interactive UVM 1.2 tutorial pages (<slug>.html)
├── src_view/                 # Syntax-highlighted HTML views of all source files
├── uvm-1.2/                  # Official Accellera UVM 1.2 distribution
│   ├── src/                  # Raw SystemVerilog and C source tree
│   └── docs/                 # Original reference documentation assets
├── index.html                # Main application portal shell
├── uvm_database_explorer.html # Standalone interactive web explorer for class hierarchy & overrides
├── docs/                     # User guides, audits & architecture documentation
│   ├── RAG_USER_GUIDE.md     # End-user handbook for AI natural language search
│   ├── UVM_DATABASE_USER_GUIDE.md # End-user handbook, CLI commands & SQL query cookbook
│   ├── architecture_audit_and_roadmap.md # Architecture audit and roadmap
│   └── visual_flow_stepper_guide.md # Visual flow stepper guide
├── spec/                     # Technical & product specifications
│   ├── PRODUCT_SPEC_AND_METHODOLOGY.md # Reverse-engineered spec & engineering methodology
│   ├── RAG_SPECIFICATION.md  # Client-side RAG V1 technical specification
│   ├── RAG_V2_ARCHITECTURE_SPEC.md # Graph-enhanced client-side RAG V2 specification
│   └── UVM_DATABASE_SPECIFICATION.md # Technical specification & formal data model
├── LICENSE                   # Apache 2.0 open-source license
├── NOTICE                    # Legal attributions and third-party notices
└── README.md                 # Project documentation
```

---

## 💻 Local Preview

You can preview the site immediately using any local web server:

```bash
# Start a local HTTP server
python -m http.server 8000
```

Then open your browser at **[http://localhost:8000](http://localhost:8000)**.

---

## 🛠️ Rebuilding the Documentation

If you modify or update any files in `uvm-1.2/` or `uvm-versions/`, you can regenerate all AST databases, cross-version diffs, documentation views, and RAG indices:

```bash
# 1. Fetch/verify official IEEE 1800.2 Accellera releases under uvm-versions/
python scripts/fetch_uvm_versions.py --all

# 2. Parse SystemVerilog/C AST databases for all 10 versions
python scripts/build_uvm_source_db.py --all

# 3. Compute cross-version API diffs (data/version_diffs.json & js/version_diffs.js)
python scripts/build_version_diffs.py

# 4. Full rebuild: compiles the Unified Single-Doc Overlay (docs_view/ with all 10 versions), 10 src_view/ trees, unified search/symbols, manifest, and migration_guide.html
python scripts/build_docs.py --all

# Fast search-only build (< 1s): regenerates js/search_data.js from existing views
python scripts/build_docs.py --search-only

# 5. Generate the unified RAG intelligent chunk/graph index and dense vector embeddings (with 10-bit version masks)
python scripts/build_rag_embeddings.py
```

The build scripts will:
1. Parse all 155 source files in `uvm-1.2/src/` and all 9 Accellera IEEE 1800.2 source trees under `uvm-versions/`.
2. Generate syntax-highlighted HTML files across all 10 `src_view/` trees with clickable line anchors.
3. Map every class, method, and macro to its definition line number across all 10 releases.
4. Compile all 10 releases into the Unified Single-Doc Overlay under `docs_view/` (stamping 10-bit `vm` version masks, changed signatures/parents, and adding ~33 new IEEE 1800.2 pages) and inject per-version **"View Source"** deep links.
5. Generate unified `js/search_data.js` and `js/uvm_symbol_quick.js` containing `vm`-filtered category trees, per-version source trees, and search indices.
6. Generate unified `data/rag_chunks.json`, `data/rag_graph.json`, and `data/rag_embeddings*.bin` with `vm` bitmasks for client-side semantic vector search.

> **Note on version control:** `js/search_data.js` (~1.5 MB), `js/uvm_symbol_quick.js`, `js/doc_topics/` and `data/` (~5.8 MB) are excluded from Git tracking (`.gitignore`) to avoid repository bloat and diff churn. The GitHub Actions deployment workflow automatically builds these files upon deployment.

### Customizing the Step-by-Step Tutorial

The tutorial is driven by `tutorial_content/`:
- **Reorder, add, or remove chapters**: edit `tutorial_content/tutorial_manifest.yaml` (`parts` and ordered `chapters` slugs). Chapter numbers (`01..N`), diff inheritance (`inherit_from: auto`), sidebar navigation, `js/tutorial_meta.js` (`home.html` cards & counters), Capstone layers (`tutorial_content/tutorial_capstone_graph.yaml`), and `verify_tutorial.py` assertions adapt automatically.
- **Edit chapter content**: modify `tutorial_content/chapters/<slug>.md` (YAML frontmatter + Markdown prose, Mermaid diagrams, quizzes, steppers, and links).
- **Rebuild & verify**: run `python scripts/build_docs.py`, `python scripts/build_rag_embeddings.py`, and `python scripts/run_tests.py`.

---

## ✨ Natural Language Semantic Search (Client-Side RAG)

In addition to instant symbol and regex search, the portal includes an in-browser semantic retrieval engine:
- **Toggle mode**: Press `Alt+N` or click the `✨` button in the search modal (`Ctrl+K` or `/`).
- **Privacy & zero-server**: Query embeddings are computed locally in your browser using Transformers.js (`all-MiniLM-L6-v2` or configurable models in `config/rag_models.json`). No queries or data are sent to any external server.
- **Smart Snippets**: Automatically extracts the most relevant 1-2 sentences with key concept highlights.
- **Configurable Models & Prompts**: Add or modify models in `config/rag_models.json` and question suggestions in `config/rag_prompts.json`.
- **Memory & Cache Hygiene**: The AI model is cached permanently on disk (CacheStorage) but automatically unloaded from browser RAM after 3 minutes of inactivity or when the modal closes.

---

## 🌐 GitHub Pages Deployment

This repository is pre-configured with a GitHub Actions workflow (`.github/workflows/deploy.yml`).

1. Push your changes to GitHub:
   ```bash
   git add .
   git commit -m "Generate dynamic UVM 1.2 documentation"
   git push origin main
   ```
2. Enable GitHub Pages:
   - Navigate to **Settings** > **Pages** in your GitHub repository.
   - Under **Build and deployment** > **Source**, select **GitHub Actions**.
3. Every push to `main` automatically deploys the updated portal.

---

## 📚 Product Specification & Engineering Guidelines

For comprehensive technical specifications, user guides, reverse-engineered architecture, protocol catalogs, development rules, and post-mortem lessons learned:

- **[UVM Source Database Technical Specification](spec/UVM_DATABASE_SPECIFICATION.md)**: Architecture, data models (JSON, SQLite 3NF, JS, DPI), parsing rules for SystemVerilog multi-line definitions, bidirectional inheritance, method overrides resolution, and inclusion guard filters.
- **[UVM Source Database User Guide](docs/UVM_DATABASE_USER_GUIDE.md)**: Comprehensive user manual covering the CLI query tool (`scripts/query_uvm_db.py`), SQL cookbook recipes for `data/uvm_source_database.sqlite`, regeneration instructions, and the interactive web explorer.
- **[RAG Technical Specification & Architecture](spec/RAG_SPECIFICATION.md)**: Comprehensive specification of the client-side 2-level hierarchical RAG, intent catalog embedding enrichment, vector cosine similarity pipeline, and hybrid ranking.
- **[RAG V2 Architecture Specification](spec/RAG_V2_ARCHITECTURE_SPEC.md)**: Graph-enhanced client-side RAG V2 architecture leveraging the UVM source database.
- **[RAG User Guide (Recherche en Langage Naturel)](docs/RAG_USER_GUIDE.md)**: End-user handbook on using the AI natural language search, query examples by verification domain, interpreting deep-link results, and settings customization.
- **[Product Specification & Engineering Methodology](spec/PRODUCT_SPEC_AND_METHODOLOGY.md)**: Reverse-engineered specification, `postMessage` protocol catalog, 17 engineering rules, and 3-level verification strategy.
- **[Agent Rules & Skills](AGENTS.md)**: Universal cross-harness engineering invariants ([`AGENTS.md`](AGENTS.md)) and domain runbooks/guides ([`.agents/skills/`](.agents/skills/)) covering CSS `@layer`/scroll isolation, SPA/`file://` `postMessage`, SV highlighting/Monaco, multi-version build/overlay, and client-side RAG.

---

## 📄 License & Attribution

This project is licensed under the **[Apache License 2.0](LICENSE)**.

### UVM Standard Attribution
- **Universal Verification Methodology (UVM) 1.2** is an open-source standard developed and maintained by the **[Accellera Systems Initiative](https://www.accellera.org/)** under the Apache 2.0 License.
- In compliance with Section 4(d) of the Apache 2.0 License, all original contributor notices (Mentor Graphics Corporation, Cadence Design Systems, Inc., Synopsys, Inc., Cypress Semiconductor Corp., NVIDIA Corporation) are preserved in the **[NOTICE](NOTICE)** file.
