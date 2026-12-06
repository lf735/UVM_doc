---
description: CSS overlay, scroll isolation, typography, and layout invariants for UVM Interactive Documentation.
---

# CSS & Layout Invariants

1. **Modal & Overlay Triple-Lock**: Never rely solely on `opacity: 0` or parent `pointer-events: none` to hide overlays. Inactive modals/backdrops must combine `display: none; visibility: hidden; pointer-events: none; opacity: 0;`. Passive `<img>` elements inside zoom/lightbox modals must have `pointer-events: none`.
2. **No `scrollIntoView()` in Sidebars, TOC, or Studio Tabs**: Calling `scrollIntoView()` inside a child container cancels smooth scrolling on the main viewport. Always compute offsets and scroll only the target container (`scrollTop` / `scrollTo`).
3. **Sticky Headers & Anchors**: Use `overflow: clip` (never `overflow: hidden`) on shell/layout wrappers so `position: sticky` toolbars and breadcrumbs work. Keep `padding-bottom: 50vh`–`60vh` on `.doc-main-content` so bottom anchors can scroll to the top of the viewport.
4. **Code Containers & Monaco**:
   - Keep sticky `.studio-toolbar` outside the horizontally scrolling `.code-container`, and keep line-number gutters sticky (`position: sticky; left: 0`).
   - Disable typographic ligatures on code (`font-variant-ligatures: none`) so `!=` and `<=` stay literal.
   - Ensure `#monaco-editor-pane` has an explicit non-zero height when active (never collapse inside an `absolute` wrapper).
5. **CSS `@layer` & List Hygiene**: Place new rules inside `@layer base, layout, components, studio, states;` in `css/style.css` rather than appending unlayered blocks at the bottom. Never let global resets override `.CBody ul` / `.CBody ol` spacing.
