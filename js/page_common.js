/**
 * UVM 1.2 Universal Page Controller (js/page_common.js)
 * Comprehensive, modular client engine for documentation pages, interactive example studios,
 * and future custom page types.
 *
 * Capabilities:
 * - Immediate Anti-FOUC Theme Initialization & Dynamic Theme Synchronization
 * - Interactive In-Page Table of Contents (TOC) & Smooth ScrollSpy
 * - Heading Deep-Link Anchor Generator & Canonical URL Copying
 * - Multi-File Code Studio (Tabs, Dropdown Selector, Line-Number Deep Links, Code Copy)
 * - Zero-Dependency Client-Side Native ZIP Generator (Pure JavaScript PKZip)
 * - Simulation Console (Simulator Command Switcher, Real-Time Log Filtering)
 * - Interactive Visual Flow Stepper (Execution progression, Topology & Code Studio Sync)
 * - Collapsible Subclasses & Component Hierarchy Cards
 * - Media Lightbox Triggers & Code Block Clipboard Utilities
 * - Robust Cross-Frame postMessage Routing & Standalone Frame Restoration
 */

// 1. Immediate Theme Initialization (executes synchronously to prevent flash of unstyled content)
(function initImmediateTheme() {
  try {
    const parentTheme = window.parent && window.parent.document && window.parent.document.documentElement.getAttribute('data-theme');
    const localTheme = localStorage.getItem('theme');
    const theme = parentTheme || localTheme;
    if (theme) {
      document.documentElement.setAttribute('data-theme', theme);
      document.documentElement.style.colorScheme = theme;
    }
  } catch (e) { }
})();

// Create Universal Page Controller Namespace
window.PageCommon = (function () {
  'use strict';

  // =========================================================================
  // Central Cross-Frame Message Bus
  // =========================================================================

  const messageHandlers = [];
  let messageBusBound = false;

  function registerMessageHandler(handler) {
    if (typeof handler !== 'function') return;
    messageHandlers.push(handler);
    if (!messageBusBound) {
      messageBusBound = true;
      window.addEventListener('message', function (e) {
        if (!e.data || typeof e.data !== 'object') return;
        if (e.source && e.source !== window && e.source !== window.parent) return;
        for (let i = 0; i < messageHandlers.length; i++) {
          try {
            messageHandlers[i](e.data, e);
          } catch (err) { }
        }
      });
    }
  }

  function sendScrollAck(navToken, anchor, id) {
    if (typeof navToken !== 'number') return;
    try {
      if (window.parent && window.parent !== window) {
        window.parent.postMessage({
          type: 'scrollAck',
          navToken: navToken,
          anchor: anchor,
          id: id
        }, '*');
      }
    } catch (e) { }
  }

  let uvmSymbolsWaiters = null;

  function getPageVersionId() {
    const cleanPath = window.location.pathname.replace(/\\/g, '/');
    const verInUrl = cleanPath.match(/\/versions\/([^/]+)\//);
    if (verInUrl) return verInUrl[1];
    try {
      if (window.parent && window.parent !== window && window.parent.__UVM_ACTIVE_VERSION__ && window.parent.__UVM_ACTIVE_VERSION__.id) {
        return window.parent.__UVM_ACTIVE_VERSION__.id;
      }
    } catch (e) { }
    try {
      const qv = new URLSearchParams(window.location.search || '').get('v');
      if (qv) return qv;
    } catch (e) { }
    const attrVer = document.documentElement.getAttribute('data-active-version');
    if (attrVer) return attrVer;
    try {
      const stored = localStorage.getItem('uvm_active_version');
      if (stored) return stored;
    } catch (e) { }
    return document.documentElement.getAttribute('data-uvm-version') || 'uvm-1.2';
  }

  function getDocRootRel() {
    const vr = document.documentElement.getAttribute('data-version-root');
    if (vr) return vr;
    const cleanPath = window.location.pathname.replace(/\\/g, '/');
    const m = cleanPath.match(/(?:docs_view|src_view|examples_view|tutorial_view)\/(.*)$/);
    if (m && m[1]) {
      const parts = m[1].split('/').filter(Boolean);
      return '../'.repeat(parts.length);
    }
    return '../../';
  }

  function getSiteRootRel() {
    const sr = document.documentElement.getAttribute('data-site-root');
    if (sr) return sr;
    const cleanPath = window.location.pathname.replace(/\\/g, '/');
    const m = cleanPath.match(/(?:versions\/[^/]+\/)?(?:docs_view|src_view|examples_view|tutorial_view)\/(.*)$/);
    if (m && m[1]) {
      const verMatch = cleanPath.match(/\/versions\/[^/]+\//);
      const extra = verMatch ? 2 : 0;
      const parts = m[1].split('/').filter(Boolean);
      return '../'.repeat(parts.length + extra);
    }
    return '../../';
  }

  function getUvmSymbols() {
    if (window.UVM_SYMBOLS) return window.UVM_SYMBOLS;
    try {
      if (window.parent && window.parent !== window && window.parent.UVM_SYMBOLS) {
        window.UVM_SYMBOLS = window.parent.UVM_SYMBOLS;
        return window.UVM_SYMBOLS;
      }
    } catch (e) { }
    return null;
  }

  function ensureUvmSymbolsLoaded(cb) {
    const existing = getUvmSymbols();
    if (existing) {
      if (typeof cb === 'function') cb(existing);
      return;
    }
    if (!uvmSymbolsWaiters) {
      uvmSymbolsWaiters = [];
      const flushWaiters = function () {
        const syms = window.UVM_SYMBOLS || getUvmSymbols();
        if (syms) {
          try {
            if (window.parent && window.parent !== window) {
              window.parent.UVM_SYMBOLS = syms;
            }
          } catch (e) { }
        }
        const q = uvmSymbolsWaiters || [];
        uvmSymbolsWaiters = null;
        q.forEach(function (fn) {
          try { fn(syms); } catch (err) { }
        });
      };
      const existingTag = document.querySelector('script[src*="uvm_symbol_quick.js"]');
      if (existingTag) {
        existingTag.addEventListener('load', flushWaiters, { once: true });
        existingTag.addEventListener('error', flushWaiters, { once: true });
        setTimeout(flushWaiters, 1500);
      } else {
        const s = document.createElement('script');
        s.src = getSiteRootRel() + 'js/uvm_symbol_quick.js';
        s.async = true;
        s.onload = flushWaiters;
        s.onerror = flushWaiters;
        document.head.appendChild(s);
      }
    }
    if (typeof cb === 'function') {
      uvmSymbolsWaiters.push(cb);
    }
  }

  // =========================================================================
  // Clipboard Utilities
  // =========================================================================

  function execCommandFallback(text) {
    return new Promise(function (resolve, reject) {
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.left = '-9999px';
        ta.style.top = '-9999px';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.focus();
        ta.select();
        const successful = document.execCommand('copy');
        document.body.removeChild(ta);
        if (successful) resolve();
        else reject(new Error('execCommand copy failed'));
      } catch (e) {
        reject(e);
      }
    });
  }

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).catch(function () {
        return execCommandFallback(text);
      });
    }
    return execCommandFallback(text);
  }

  function bindCopyFeedback(buttonEl, originalText, successText, duration) {
    if (!buttonEl) return;
    const delay = duration || 2000;

    // Check if the button has SVG icon(s)
    const existingSvg = buttonEl.querySelector('svg');
    const existingSpan = buttonEl.querySelector('span');

    if (existingSvg) {
      // Icon-based button (e.g., toolbar studio-action-btn)
      const origHtml = buttonEl.innerHTML;
      const checkSvg = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"></polyline></svg>';

      buttonEl.innerHTML = checkSvg + (existingSpan ? ' <span>' + (successText || 'Copied!') + '</span>' : '');
      buttonEl.classList.add('btn-copied');

      setTimeout(function () {
        buttonEl.innerHTML = origHtml;
        buttonEl.classList.remove('btn-copied');
      }, delay);
    } else {
      // Text-only button
      const orig = originalText || buttonEl.textContent || 'Copy';
      buttonEl.textContent = successText || 'Copied!';
      buttonEl.classList.add('btn-copied');
      setTimeout(function () {
        buttonEl.textContent = orig;
        buttonEl.classList.remove('btn-copied');
      }, delay);
    }
  }

  // =========================================================================
  // Theme Synchronization
  // =========================================================================

  function initTheme() {
    registerMessageHandler(function (data) {
      if (data.theme) {
        document.documentElement.setAttribute('data-theme', data.theme);
        document.documentElement.style.colorScheme = data.theme;
      }
    });

    try {
      const parentTheme = window.parent && window.parent.document && window.parent.document.documentElement.getAttribute('data-theme');
      if (parentTheme) {
        document.documentElement.setAttribute('data-theme', parentTheme);
        document.documentElement.style.colorScheme = parentTheme;
      }
    } catch (e) { }
  }

  // =========================================================================
  // Retracted Zone & Collapsible Hierarchy Utilities
  // =========================================================================

  function expandAllRetractedAncestors(targetEl) {
    if (!targetEl || !targetEl.parentElement) return;
    let curr = targetEl;
    while (curr && curr !== document.body && curr !== document.documentElement) {
      // 1. Inherited methods section
      if (curr.classList && curr.classList.contains('inherited-methods-section')) {
        if (typeof curr._ensureExpandedAndRendered === 'function') {
          curr._ensureExpandedAndRendered();
        } else {
          const contentBox = curr.querySelector('.inherited-section-content');
          if (contentBox) contentBox.style.display = 'block';
          curr.classList.add('is-expanded');
          const toggleBtn = curr.querySelector('.inherited-section-header');
          if (toggleBtn) toggleBtn.setAttribute('aria-expanded', 'true');
          const chevron = curr.querySelector('.inherited-chevron');
          if (chevron) chevron.style.transform = 'rotate(0deg)';
        }
      }

      // 2. Derived classes card & hierarchy subclasses card
      if (curr.classList && (curr.classList.contains('derived-classes-card') || curr.classList.contains('hierarchy-subclasses-card'))) {
        curr.classList.remove('collapsed');
        const list = curr.querySelector('.derived-classes-list');
        if (list && list.style.display === 'none') {
          list.style.display = '';
        }
      }

      // 3. Native HTML5 details element
      if (curr.tagName === 'DETAILS' && !curr.open) {
        curr.open = true;
      }

      // 4. Any container with collapsed class
      if (curr.classList && curr.classList.contains('collapsed')) {
        curr.classList.remove('collapsed');
      }

      // 5. Elements with aria-expanded="false"
      if (curr.getAttribute && curr.getAttribute('aria-expanded') === 'false') {
        curr.setAttribute('aria-expanded', 'true');
      }

      // 6. Hidden elements or inline display: none
      if (curr.getAttribute && curr.hasAttribute('hidden')) {
        curr.removeAttribute('hidden');
      }
      if (curr.style && curr.style.display === 'none') {
        curr.style.display = '';
      }

      // 7. Accordion buttons controlling this element via aria-controls
      if (curr.id) {
        try {
          const controller = document.querySelector('[aria-controls="' + CSS.escape(curr.id) + '"]');
          if (controller && controller.getAttribute('aria-expanded') === 'false') {
            controller.setAttribute('aria-expanded', 'true');
          }
        } catch (e) { }
      }

      curr = curr.parentElement;
    }
  }

  function stripTypeParams(str) {
    if (!str) return '';
    let s = String(str);
    let prev;
    do {
      prev = s;
      s = s.replace(/\s*#\([^()]*\)/g, '');
    } while (s !== prev);
    return s.trim();
  }

  function findMatchingInheritedSection(targetId) {
    if (!targetId) return null;
    const cleanId = decodeURIComponent(String(targetId).replace(/^#/, '')).trim();
    if (!cleanId) return null;

    const allInhSecs = Array.from(document.querySelectorAll('.inherited-methods-section'));
    if (!allInhSecs.length) return null;

    allInhSecs.sort(function (a, b) {
      return (b.id ? b.id.length : 0) - (a.id ? a.id.length : 0);
    });

    const cleanLower = cleanId.toLowerCase();

    // 1. Direct ID match or generic inherited anchor match
    const isGenericInherited = (
      cleanLower === 'inherited_methods' ||
      cleanLower === 'inherited-methods' ||
      cleanLower === 'inherited_elements' ||
      cleanLower === 'inherited-elements' ||
      cleanLower === 'doc-nav-inherited' ||
      cleanLower.startsWith('doc-nav-inherited')
    );

    for (let s = 0; s < allInhSecs.length; s++) {
      const sec = allInhSecs[s];
      if (sec && typeof sec._ensureExpandedAndRendered === 'function') {
        if (cleanId === sec.id || cleanId.indexOf(sec.id + '-') === 0 || isGenericInherited) {
          return sec;
        }
      }
    }

    // 2. Ancestor class name match (e.g. targetId = "uvm_report_object" or "uvm_object")
    for (let s = 0; s < allInhSecs.length; s++) {
      const sec = allInhSecs[s];
      if (!sec || typeof sec._ensureExpandedAndRendered !== 'function') continue;

      if (Array.isArray(sec._ancestorList) && sec._ancestorList.includes(cleanId)) {
        return sec;
      }
      if (Array.isArray(sec._inheritedTocItems)) {
        const hasAnc = sec._inheritedTocItems.some(function (it) {
          return it.originClass === cleanId;
        });
        if (hasAnc) return sec;
      }
    }

    // 3. Class.member format (e.g. "uvm_report_object.get_report_handler" or "uvm_component.get_report_handler")
    const dotIdx = cleanId.lastIndexOf('.');
    if (dotIdx !== -1) {
      const rawCls = cleanId.slice(0, dotIdx).trim();
      const baseCls = stripTypeParams(rawCls);
      const rawMember = cleanId.slice(dotIdx + 1).trim();
      const safeCls = baseCls.replace(/[^A-Za-z0-9_]/g, '_');
      const expectedSecId = 'doc-nav-inherited-' + safeCls;

      // Pass 3a: Direct class match first (avoid matching a subclass on the same multi-class page)
      for (let s = 0; s < allInhSecs.length; s++) {
        const sec = allInhSecs[s];
        if (!sec || typeof sec._ensureExpandedAndRendered !== 'function') continue;
        const secCname = sec.getAttribute('data-cname');
        const isDirectSec = (sec.id === expectedSecId ||
          secCname === rawCls ||
          secCname === baseCls ||
          secCname === safeCls);
        if (Array.isArray(sec._inheritedTocItems)) {
          const hasDirectMatch = sec._inheritedTocItems.some(function (it) {
            return it.anchor === cleanId ||
              it.derivedAnchor === cleanId ||
              (isDirectSec && it.title === rawMember);
          });
          if (hasDirectMatch) return sec;
        }
        if (isDirectSec) {
          return sec;
        }
      }

      // Pass 3b: Origin/ancestor fallback if no direct class section matched
      for (let s = 0; s < allInhSecs.length; s++) {
        const sec = allInhSecs[s];
        if (!sec || typeof sec._ensureExpandedAndRendered !== 'function') continue;
        if (Array.isArray(sec._inheritedTocItems)) {
          const isAncSec = Array.isArray(sec._ancestorList) && (sec._ancestorList.includes(rawCls) || sec._ancestorList.includes(baseCls));
          const hasMatch = sec._inheritedTocItems.some(function (it) {
            return it.originAnchor === cleanId ||
              (isAncSec && it.title === rawMember) ||
              (it.title === rawMember && (it.originClass === rawCls || it.originClass === baseCls || it.originClass === safeCls));
          });
          if (hasMatch) return sec;
        }
      }
    }

    // 4. Member-only fallback (e.g. "get_report_handler" or "use_uvm_seeding")
    const memberPart = dotIdx !== -1 ? cleanId.slice(dotIdx + 1).trim() : cleanId;
    for (let s = 0; s < allInhSecs.length; s++) {
      const sec = allInhSecs[s];
      if (!sec || typeof sec._ensureExpandedAndRendered !== 'function') continue;
      if (Array.isArray(sec._inheritedTocItems)) {
        const hasMember = sec._inheritedTocItems.some(function (it) {
          return it.title === memberPart;
        });
        if (hasMember) return sec;
      }
    }

    return null;
  }

  // Pending scrollToSection target (replayed once doc_page.js injects inherited sections)
  let pendingSectionScroll = null;

  function retryPendingSectionScroll() {
    if (!pendingSectionScroll) return false;
    const req = pendingSectionScroll;
    pendingSectionScroll = null;
    window.postMessage({ type: 'scrollToSection', anchor: req.anchor, id: req.id, navToken: req.navToken }, '*');
    return true;
  }

  // =========================================================================
  // Sticky Breadcrumbs Metrics & Pinned State
  // =========================================================================

  function getBreadcrumbsHeight() {
    const bc = document.querySelector('.doc-breadcrumbs');
    if (!bc) return 0;
    const rect = bc.getBoundingClientRect();
    return rect.height > 0 ? Math.ceil(rect.height) : 0;
  }

  function initBreadcrumbs() {
    const bc = document.querySelector('.doc-breadcrumbs');
    if (!bc) {
      document.documentElement.style.setProperty('--doc-breadcrumbs-height', '0px');
      return;
    }

    function syncMetrics() {
      const h = getBreadcrumbsHeight();
      document.documentElement.style.setProperty('--doc-breadcrumbs-height', h + 'px');
    }

    function syncPinned() {
      const scrollY = window.pageYOffset || document.documentElement.scrollTop || document.body.scrollTop || 0;
      const rect = bc.getBoundingClientRect();
      bc.classList.toggle('is-pinned', scrollY > 4 && rect.top <= 1);
    }

    syncMetrics();
    syncPinned();

    if (typeof ResizeObserver === 'function') {
      if (window._uvmBreadcrumbsResizeObserver) {
        window._uvmBreadcrumbsResizeObserver.disconnect();
      }
      window._uvmBreadcrumbsResizeObserver = new ResizeObserver(function () {
        syncMetrics();
        syncPinned();
      });
      window._uvmBreadcrumbsResizeObserver.observe(bc);
    }

    if (window._uvmBreadcrumbsResizeHandler) {
      window.removeEventListener('resize', window._uvmBreadcrumbsResizeHandler);
    }
    window._uvmBreadcrumbsResizeHandler = function () {
      syncMetrics();
      syncPinned();
    };
    window.addEventListener('resize', window._uvmBreadcrumbsResizeHandler, { passive: true });

    if (window._uvmBreadcrumbsScrollHandler) {
      window.removeEventListener('scroll', window._uvmBreadcrumbsScrollHandler);
    }
    window._uvmBreadcrumbsScrollHandler = syncPinned;
    window.addEventListener('scroll', window._uvmBreadcrumbsScrollHandler, { passive: true });
  }

  // =========================================================================
  // Table of Contents (TOC) & ScrollSpy
  // =========================================================================

  function initTOC() {
    const contentEl = document.getElementById('Content');
    const tocSidebar = document.getElementById('doc-toc-sidebar');
    const tocNav = document.getElementById('doc-toc-nav');
    const toggleAllBtn = document.getElementById('doc-toc-toggle-all');
    if (!contentEl || !tocSidebar || !tocNav) return;

    const tocInner = tocSidebar.querySelector('.doc-toc-inner');
    if (tocInner && !tocInner.id) {
      tocInner.id = 'doc-toc-inner';
    }
    let mobileTriggerBtn = document.getElementById('doc-toc-mobile-trigger');
    if (!mobileTriggerBtn && tocInner) {
      mobileTriggerBtn = document.createElement('button');
      mobileTriggerBtn.className = 'doc-toc-mobile-trigger';
      mobileTriggerBtn.id = 'doc-toc-mobile-trigger';
      mobileTriggerBtn.type = 'button';
      mobileTriggerBtn.setAttribute('aria-expanded', 'false');
      mobileTriggerBtn.setAttribute('aria-controls', 'doc-toc-inner');
      mobileTriggerBtn.title = 'Toggle table of contents';
      mobileTriggerBtn.innerHTML =
        '<span class="doc-toc-mobile-left">' +
        '<svg class="doc-toc-mobile-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">' +
        '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/>' +
        '<line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>' +
        '</svg>' +
        '<span class="doc-toc-mobile-label">On this page</span>' +
        '<span class="doc-toc-mobile-sep" aria-hidden="true">&rsaquo;</span>' +
        '<span class="doc-toc-mobile-current" id="doc-toc-mobile-current">Overview</span>' +
        '</span>' +
        '<svg class="doc-toc-mobile-chevron" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">' +
        '<polyline points="6 9 12 15 18 9"/>' +
        '</svg>';
      tocSidebar.insertBefore(mobileTriggerBtn, tocInner);
    }
    const mobileCurrentEl = document.getElementById('doc-toc-mobile-current');

    let topicSeq = 0;
    const tocEntries = [];
    const allGroups = [];
    let currentGroup = null;

    function extractHeadingTitle(el, fallback) {
      if (!el) return fallback || '';
      const clone = el.cloneNode(true);
      clone.querySelectorAll('.heading-anchor-btn, .anchor-copy-tooltip').forEach(function (n) {
        n.remove();
      });
      const txt = (clone.innerText || clone.textContent || '').trim();
      return txt || fallback || '';
    }

    // Helper to process any inherited section and attach its items
    const processedInheritedSections = new Set();
    const processedSummaries = new Set();
    function createInheritedGroupEntry(sec) {
      if (!sec || !sec.id || processedInheritedSections.has(sec.id)) return null;
      if (sec.classList && sec.classList.contains('uvm-ver-hidden')) return null;
      if (!Array.isArray(sec._inheritedTocItems) || sec._inheritedTocItems.length === 0) return null;
      processedInheritedSections.add(sec.id);
      return {
        id: sec.id,
        anchor: sec.id,
        title: sec._inheritedTocTitle || 'Inherited Methods & Elements',
        el: sec,
        items: sec._inheritedTocItems,
        isInheritedGroup: true,
        isGhost: !!(sec.classList && sec.classList.contains('uvm-ver-absent-ghost'))
      };
    }

    // 1. Process Main Topic & top-level summary/inherited section
    const mainTopicEl = contentEl.querySelector('#MainTopic');
    const mainWrap = (mainTopicEl && (mainTopicEl.closest('#doc-nav-main') || mainTopicEl.parentElement)) || null;
    if (mainTopicEl) {
      const mainTitleEl = mainTopicEl.querySelector('.CTitle, h1, h2');
      if (mainTitleEl) {
        const safeId = 'doc-nav-main';
        if (!mainTitleEl.id) mainTitleEl.id = 'doc-nav-main-title';
        const mainA = mainTitleEl.querySelector('a[name]');
        const mainAnchor = mainA ? mainA.getAttribute('name') : 'MainTopic';
        mainTitleEl.setAttribute('data-anchor', mainAnchor);
        tocEntries.push({
          kind: 'item',
          data: {
            id: safeId,
            anchor: mainAnchor,
            title: extractHeadingTitle(mainTitleEl, 'Overview'),
            type: 'main',
            el: mainTitleEl,
            isGhost: !!(mainWrap && mainWrap.classList && mainWrap.classList.contains('uvm-ver-absent-ghost'))
          }
        });
      }

      // Check for Summary strictly scoped to MainTopic / #doc-nav-main (or direct ContentsSummary)
      let topSummaryEl = mainTopicEl.querySelector('.Summary, .ContentsSummary') ||
        (mainWrap && mainWrap !== contentEl ? mainWrap.querySelector(':scope > .Summary, :scope > .ContentsSummary') : null);
      if (!topSummaryEl && mainWrap) {
        const directSummary = contentEl.querySelector(':scope > .Summary, :scope > .ContentsSummary');
        if (directSummary) {
          const firstClass = contentEl.querySelector(':scope > .CClass');
          if (!firstClass || (directSummary.compareDocumentPosition(firstClass) & Node.DOCUMENT_POSITION_FOLLOWING)) {
            topSummaryEl = directSummary;
          }
        }
      }
      if (topSummaryEl) {
        processedSummaries.add(topSummaryEl);
        const sTitleEl = topSummaryEl.querySelector('.STitle');
        const sTitleText = extractHeadingTitle(sTitleEl, '');
        const isContents = sTitleText.toLowerCase() === 'contents';
        const safeId = isContents ? 'doc-nav-contents' : 'doc-nav-summary';
        const safeAnchor = isContents ? 'Contents' : 'Summary';
        const label = isContents ? 'Contents' : 'Summary';

        topSummaryEl.id = topSummaryEl.id || safeId;
        const resolvedSummaryAnchor = topSummaryEl.getAttribute('data-anchor') || safeAnchor;
        topSummaryEl.setAttribute('data-anchor', resolvedSummaryAnchor);
        tocEntries.push({
          kind: 'item',
          data: {
            id: topSummaryEl.id,
            anchor: resolvedSummaryAnchor,
            title: label,
            type: isContents ? 'contents' : 'summary',
            el: topSummaryEl
          }
        });
      }

      // Check for Inherited Methods section strictly inside MainTopic / #doc-nav-main (or directly after topSummaryEl)
      const inhSecInMain = mainTopicEl.querySelector('.inherited-methods-section') ||
        (mainWrap && mainWrap !== contentEl ? mainWrap.querySelector(':scope > .inherited-methods-section') : null) ||
        (topSummaryEl && topSummaryEl.nextElementSibling && topSummaryEl.nextElementSibling.classList && topSummaryEl.nextElementSibling.classList.contains('inherited-methods-section') ? topSummaryEl.nextElementSibling : null);
      if (inhSecInMain) {
        const inhGroup = createInheritedGroupEntry(inhSecInMain);
        if (inhGroup) {
          tocEntries.push({ kind: 'group', data: inhGroup, el: inhGroup.el });
          allGroups.push(inhGroup);
        }
      }
    }

    // 2. Scan all topics under #Content (excluding #doc-nav-main / MainTopic)
    const topicWrappers = contentEl.querySelectorAll('#Content > div, #Content > details.internal-details-section');

    topicWrappers.forEach(function (wrap) {
      if (wrap.id === 'doc-nav-main' || wrap.querySelector('#MainTopic')) return;
      const cls = wrap.className || '';
      const isCClass = cls.indexOf('CClass') !== -1 || cls.indexOf('CSection') !== -1;
      if (isCClass) {
        currentGroup = null;
      }
      if (wrap.classList && wrap.classList.contains('uvm-ver-hidden')) return;

      if (wrap.matches && wrap.matches('details.internal-details-section')) {
        const intId = wrap.id || ('doc-nav-internal-' + (++topicSeq));
        wrap.id = intId;
        const headerSpan = wrap.querySelector('.internal-header-title > span:last-child');
        const rawIntTitle = headerSpan ? headerSpan.textContent.replace(/\s*\(\d+\)\s*$/, '').trim() : 'Internal Details';
        const intGroup = {
          id: intId,
          anchor: intId,
          title: rawIntTitle,
          el: wrap,
          items: [],
          isCollapsedByDefault: true
        };
        wrap.querySelectorAll('.internal-section-body > div').forEach(function (subEl) {
          if (subEl.classList && subEl.classList.contains('uvm-ver-hidden')) return;
          const subTitleEl = subEl.querySelector('.CTitle');
          const subTitle = extractHeadingTitle(subTitleEl, '');
          if (!subTitle) return;
          const subId = subEl.id || subEl.getAttribute('data-doc-topic') || ('doc-nav-item-' + (++topicSeq));
          subEl.id = subId;
          subEl.setAttribute('data-doc-topic', subId);
          const subAnchor = subEl.getAttribute('data-anchor') || subId;
          intGroup.items.push({
            id: subId,
            anchor: subAnchor,
            title: subTitle,
            el: subEl,
            isGroupHeader: false,
            type: 'subitem',
            isGhost: !!(subEl.classList && subEl.classList.contains('uvm-ver-absent-ghost'))
          });
        });
        if (intGroup.items.length > 0) {
          tocEntries.push({ kind: 'group', data: intGroup, el: wrap });
          allGroups.push(intGroup);
        }
        return;
      }

      const isCGroup = cls.indexOf('CGroup') !== -1;

      const topic = wrap.querySelector('.CTopic');
      if (!topic) return;

      const titleEl = topic.querySelector('.CTitle');
      if (!titleEl) return;
      const rawTitle = extractHeadingTitle(titleEl, '');
      if (!rawTitle) return;

      const safeId = wrap.id || wrap.getAttribute('data-doc-topic') || ('doc-nav-item-' + (++topicSeq));
      wrap.id = safeId;
      wrap.setAttribute('data-doc-topic', safeId);
      if (topic) topic.id = topic.id || (safeId + '-topic');

      const aTag = wrap.querySelector('a[name]');
      const aName = wrap.getAttribute('data-anchor') || (aTag ? aTag.getAttribute('name') : '');
      if (aName) {
        wrap.setAttribute('data-anchor', aName);
      }

      // Multi-class / multi-section page: encountering another class/section
      if (isCClass) {
        currentGroup = null;
        tocEntries.push({
          kind: 'item',
          data: {
            id: safeId,
            anchor: aName || safeId,
            title: rawTitle,
            type: 'class-header',
            el: wrap,
            isGhost: !!(wrap.classList && wrap.classList.contains('uvm-ver-absent-ghost'))
          }
        });

        // Check if this class has its own Summary table (deduplicated)
        const classSummary = wrap.querySelector('.Summary, .ClassSummary');
        if (classSummary && !processedSummaries.has(classSummary)) {
          processedSummaries.add(classSummary);
          classSummary.id = classSummary.id || ('doc-nav-summary-' + safeId);
          classSummary.setAttribute('data-anchor', classSummary.getAttribute('data-anchor') || (aName ? (aName + '.Summary') : 'Summary'));
          tocEntries.push({
            kind: 'item',
            data: {
              id: classSummary.id,
              anchor: classSummary.getAttribute('data-anchor') || classSummary.id,
              title: 'Summary',
              type: 'summary',
              el: classSummary
            }
          });
        }

        // Check if this class has an Inherited section
        const classInhSec = wrap.querySelector('.inherited-methods-section');
        if (classInhSec) {
          const inhGroup = createInheritedGroupEntry(classInhSec);
          if (inhGroup) {
            tocEntries.push({ kind: 'group', data: inhGroup, el: inhGroup.el });
            allGroups.push(inhGroup);
          }
        }
        return;
      }

      // Group header (Ports, Methods, Configuration Interface, etc.)
      if (isCGroup) {
        currentGroup = {
          id: safeId,
          anchor: aName || safeId,
          title: rawTitle,
          el: wrap,
          items: []
        };
        tocEntries.push({ kind: 'group', data: currentGroup, el: wrap });
        allGroups.push(currentGroup);
        return;
      }

      // Member topic (CPort, CMethod, CVariable, etc.)
      const itemObj = {
        id: safeId,
        anchor: aName || safeId,
        title: rawTitle,
        el: wrap,
        isGroupHeader: false,
        type: 'subitem',
        isGhost: !!(wrap.classList && wrap.classList.contains('uvm-ver-absent-ghost'))
      };

      if (currentGroup) {
        currentGroup.items.push(itemObj);
      } else {
        // Standalone topic defined before any CGroup (e.g. `new` in uvm_component)
        tocEntries.push({ kind: 'item', data: itemObj, el: wrap });
      }
    });

    // 3. Fallback for any uncaptured inherited sections
    contentEl.querySelectorAll('.inherited-methods-section').forEach(function (sec) {
      const inhGroup = createInheritedGroupEntry(sec);
      if (inhGroup) {
        let insertIdx = -1;
        for (let i = tocEntries.length - 1; i >= 0; i--) {
          const entryEl = tocEntries[i].el;
          if (entryEl && (entryEl.compareDocumentPosition(sec) & Node.DOCUMENT_POSITION_FOLLOWING)) {
            insertIdx = i + 1;
            break;
          }
        }
        if (insertIdx !== -1) {
          tocEntries.splice(insertIdx, 0, { kind: 'group', data: inhGroup, el: inhGroup.el });
        } else {
          tocEntries.push({ kind: 'group', data: inhGroup, el: inhGroup.el });
        }
        allGroups.push(inhGroup);
      }
    });

    const filteredTocEntries = tocEntries.filter(function (entry) {
      if (entry.kind === 'group' && entry.data && !entry.data.isInheritedGroup) {
        if (entry.el && entry.el.classList && entry.el.classList.contains('uvm-ver-hidden')) return false;
        if (Array.isArray(entry.data.items) && entry.data.items.length === 0 && entry.el && entry.el.hasAttribute('data-uvm-vm')) {
          return false;
        }
      }
      return true;
    });

    const filteredGroups = allGroups.filter(function (g) {
      return filteredTocEntries.some(function (e) { return e.kind === 'group' && e.data === g; });
    });

    const totalItemsCount = filteredTocEntries.length + filteredGroups.reduce(function (acc, g) { return acc + g.items.length; }, 0);
    if (totalItemsCount <= 1) {
      tocNav.innerHTML = '';
      tocSidebar.style.display = 'none';
      return;
    }
    tocSidebar.style.display = '';

    if (toggleAllBtn) {
      toggleAllBtn.style.display = (filteredGroups.length === 0) ? 'none' : 'inline-flex';
    }

    // Render TOC HTML as a single continuous list
    let tocHtml = '<ul class="doc-toc-list">';

    filteredTocEntries.forEach(function (entry) {
      if (entry.kind === 'item') {
        const item = entry.data;
        const cleanTitle = item.title.replace(/"/g, '&quot;');
        const typeCls = item.type ? (' doc-toc-type-' + item.type) : '';
        const isMono = item.type === 'subitem' ? ' doc-toc-subitem' : '';
        const ghostCls = item.isGhost ? ' uvm-nav-absent-ghost' : '';
        const itemAnchorAttr = item.anchor ? ' data-anchor="' + escapeHtml(item.anchor) + '"' : '';
        const itemHref = escapeHtml(item.anchor || item.id);
        tocHtml += '<li class="doc-toc-item' + typeCls + isMono + '">';
        tocHtml += '<a href="#' + itemHref + '" data-target-id="' + item.id + '"' + itemAnchorAttr + ' class="doc-toc-link' + ghostCls + '" title="' + cleanTitle + '">';
        tocHtml += cleanTitle;
        tocHtml += '</a></li>';
        return;
      }

      const group = entry.data;
      const cleanGroupTitle = group.title.replace(/"/g, '&quot;');
      const hasSubItems = group.items.length > 0;
      const defaultCollapsedCls = (hasSubItems && (group.isInheritedGroup || group.isCollapsedByDefault)) ? ' collapsed' : '';
      const groupGhostCls = group.isGhost ? ' uvm-nav-absent-ghost' : '';
      const groupAnchorAttr = group.anchor ? ' data-anchor="' + escapeHtml(group.anchor) + '"' : '';
      const groupHref = escapeHtml(group.anchor || group.id);
      tocHtml += '<li class="doc-toc-item doc-toc-group-item doc-toc-group-block' + (hasSubItems ? '' : ' no-children') + defaultCollapsedCls + '" id="block-' + group.id + '">';
      tocHtml += '<div class="doc-toc-group-header">';
      if (hasSubItems) {
        tocHtml += '<button class="doc-toc-chevron-btn" type="button" aria-label="Toggle group ' + cleanGroupTitle + '" title="Toggle group">';
        tocHtml += '<svg class="doc-toc-chevron" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg>';
        tocHtml += '</button>';
      } else {
        tocHtml += '<span class="doc-toc-dot-indicator"></span>';
      }
      tocHtml += '<a href="#' + groupHref + '" data-target-id="' + group.id + '"' + groupAnchorAttr + ' class="doc-toc-link doc-toc-group-title' + groupGhostCls + '" title="' + cleanGroupTitle + '">';
      tocHtml += cleanGroupTitle;
      tocHtml += '</a>';
      if (hasSubItems) {
        tocHtml += '<span class="doc-toc-badge">' + group.items.length + '</span>';
      }
      tocHtml += '</div>';

      if (hasSubItems) {
        tocHtml += '<ul class="doc-toc-subitems">';
        group.items.forEach(function (sub) {
          const cleanSubTitle = sub.title.replace(/"/g, '&quot;');
          const extraCls = sub.isGroupHeader ? ' doc-toc-subgroup-header' : '';
          const subGhostCls = sub.isGhost ? ' uvm-nav-absent-ghost' : '';
          const inhAttr = sub.inheritedSectionId ? ' data-inherited-section-id="' + sub.inheritedSectionId + '"' : '';
          const anchorAttr = sub.anchor ? ' data-anchor="' + escapeHtml(sub.anchor) + '"' : '';
          const subHref = escapeHtml(sub.anchor || sub.id);
          tocHtml += '<li class="doc-toc-item doc-toc-subitem' + extraCls + '">';
          tocHtml += '<a href="#' + subHref + '" data-target-id="' + sub.id + '"' + inhAttr + anchorAttr + ' class="doc-toc-link' + (sub.isGroupHeader ? ' doc-toc-subgroup-link' : '') + subGhostCls + '" title="' + cleanSubTitle + '">';
          tocHtml += cleanSubTitle;
          tocHtml += '</a></li>';
        });
        tocHtml += '</ul>';
      }
      tocHtml += '</li>';
    });

    tocHtml += '</ul>';
    tocNav.innerHTML = tocHtml;

    if (typeof wildcardManifest !== 'undefined' && wildcardManifest && currentWildcardVariant) {
      const curPat = wildcardManifest.pattern;
      const w = document.createTreeWalker(tocNav, NodeFilter.SHOW_TEXT, null);
      let tn;
      while ((tn = w.nextNode())) {
        if (tn.nodeValue && tn.nodeValue.indexOf(currentWildcardVariant) !== -1) {
          tn.__wildcardOrig = tn.nodeValue.split(currentWildcardVariant).join(curPat);
        }
      }
      tocNav.querySelectorAll('a.doc-toc-link[title]').forEach(a => {
        const t = a.getAttribute('title') || '';
        if (t.indexOf(currentWildcardVariant) !== -1) {
          a.dataset.wildcardOrigTitle = t.split(currentWildcardVariant).join(curPat);
        }
      });
    }
    if (typeof wildcardManifest !== 'undefined' && wildcardManifest && currentWildcardVariant) {
      applyWildcardVariant(currentWildcardVariant, false);
    }

    const allNavItems = [];
    filteredTocEntries.forEach(function (entry) {
      if (entry.kind === 'item') {
        const item = entry.data;
        const link = tocNav.querySelector('.doc-toc-link[data-target-id="' + item.id + '"]');
        allNavItems.push({ id: item.id, anchor: item.anchor || item.id, title: item.title, el: item.el, link: link });
      } else {
        const group = entry.data;
        const groupLink = tocNav.querySelector('.doc-toc-link[data-target-id="' + group.id + '"]');
        allNavItems.push({ id: group.id, anchor: group.anchor || group.id, title: group.title, el: group.el, link: groupLink });
        group.items.forEach(function (sub) {
          const subLink = tocNav.querySelector('.doc-toc-link[data-target-id="' + sub.id + '"]');
          allNavItems.push({ id: sub.id, anchor: sub.anchor || sub.id, title: sub.title, el: sub.el, link: subLink });
        });
      }
    });

    let isManualScrolling = false;
    let manualScrollTimer = null;
    let pendingTargetEl = null;

    function isCompactTocMode() {
      return window.innerWidth <= 1000 && tocSidebar && tocSidebar.style.display !== 'none';
    }

    function getScrollOffset() {
      return getBreadcrumbsHeight() + (isCompactTocMode() ? 56 : 24);
    }

    function updateMobileCurrentLabel(title) {
      if (!mobileCurrentEl || !title) return;
      if (typeof wildcardManifest !== 'undefined' && wildcardManifest) {
        let orig = title;
        if (currentWildcardVariant && orig.indexOf(currentWildcardVariant) !== -1) {
          orig = orig.split(currentWildcardVariant).join(wildcardManifest.pattern);
        }
        if (orig.indexOf(wildcardManifest.pattern) !== -1) {
          mobileCurrentEl.dataset.wildcardOrig = orig;
          mobileCurrentEl.textContent = currentWildcardVariant
            ? orig.split(wildcardManifest.pattern).join(currentWildcardVariant)
            : orig;
          return;
        }
        delete mobileCurrentEl.dataset.wildcardOrig;
      }
      mobileCurrentEl.textContent = title;
    }

    function updatePinnedState() {
      if (!tocSidebar) return;
      if (!isCompactTocMode()) {
        tocSidebar.classList.remove('is-pinned');
        return;
      }
      const rect = tocSidebar.getBoundingClientRect();
      tocSidebar.classList.toggle('is-pinned', rect.top <= getBreadcrumbsHeight() + 12);
    }

    function onManualScrollDone() {
      isManualScrolling = false;
      pendingTargetEl = null;
      updateScrollSpy();
      updatePinnedState();
    }

    function startManualScroll(duration) {
      isManualScrolling = true;
      clearTimeout(manualScrollTimer);
      manualScrollTimer = setTimeout(checkAndCorrectScroll, duration || 1800);
    }

    function getTargetScrollY(targetEl) {
      if (!targetEl) return 0;
      const rect = targetEl.getBoundingClientRect();
      const currentScroll = window.pageYOffset || document.documentElement.scrollTop || document.body.scrollTop || 0;
      return Math.max(0, currentScroll + rect.top - getScrollOffset());
    }

    function performScroll(targetY, instant) {
      const behavior = instant ? 'auto' : 'smooth';
      try {
        window.scrollTo({ top: targetY, behavior: behavior });
      } catch (e) {
        window.scrollTo(0, targetY);
      }
    }

    let lastHighlightEl = null;
    let lastHighlightTime = 0;

    function triggerTargetHighlight(targetEl) {
      if (!targetEl) return;
      let elToHighlight = targetEl;
      if (elToHighlight.classList && elToHighlight.classList.contains('inherited-methods-section')) {
        elToHighlight = elToHighlight.querySelector('.inherited-section-header') || elToHighlight;
      } else if (elToHighlight.tagName === 'A' || elToHighlight.tagName === 'SPAN') {
        const wrap = elToHighlight.closest('.inherited-topic-entry') ||
          elToHighlight.closest('.inherited-section-header') ||
          elToHighlight.closest('#Content > div') ||
          elToHighlight.closest('tr') ||
          elToHighlight.closest('.CTopic') ||
          elToHighlight;
        elToHighlight = wrap;
      }

      const now = Date.now();
      // Remove any lingering browser focus ring from anchor tags or buttons
      if (document.activeElement && document.activeElement !== document.body &&
        document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'TEXTAREA') {
        try {
          document.activeElement.blur();
        } catch (e) { }
      }

      // Prevent double animation / overlapping if triggered repeatedly within 1.2s
      if (lastHighlightEl === elToHighlight && (now - lastHighlightTime) < 1200) {
        return;
      }
      lastHighlightEl = elToHighlight;
      lastHighlightTime = now;

      document.querySelectorAll('.doc-target-highlight').forEach(function (prev) {
        if (prev !== elToHighlight) {
          prev.classList.remove('doc-target-highlight');
          if (prev._hlTimer) {
            clearTimeout(prev._hlTimer);
            delete prev._hlTimer;
          }
        }
      });

      elToHighlight.classList.remove('doc-target-highlight');
      // Force synchronous reflow so browser plays the keyframe animation cleanly
      void elToHighlight.offsetWidth;
      elToHighlight.classList.add('doc-target-highlight');

      if (elToHighlight._hlTimer) {
        clearTimeout(elToHighlight._hlTimer);
      }
      elToHighlight._hlTimer = setTimeout(function () {
        elToHighlight.classList.remove('doc-target-highlight');
        delete elToHighlight._hlTimer;
        if (lastHighlightEl === elToHighlight) {
          lastHighlightEl = null;
        }
      }, 1650);
    }

    function checkAndCorrectScroll() {
      if (!pendingTargetEl) {
        onManualScrollDone();
        return;
      }
      const targetEl = pendingTargetEl;
      const currentScroll = window.pageYOffset || document.documentElement.scrollTop || document.body.scrollTop || 0;
      const adjustedY = getTargetScrollY(targetEl);
      if (Math.abs(adjustedY - currentScroll) > 6) {
        performScroll(adjustedY, true);
        pendingTargetEl = null;
        setTimeout(onManualScrollDone, 60);
      } else {
        onManualScrollDone();
      }
    }

    function scrollToElement(targetEl) {
      if (!targetEl) return;
      if (targetEl === document.body || targetEl === document.documentElement) {
        performScroll(0);
        return;
      }
      expandAllRetractedAncestors(targetEl);
      const targetY = getTargetScrollY(targetEl);
      const currentScroll = window.pageYOffset || document.documentElement.scrollTop || document.body.scrollTop || 0;
      const distance = Math.abs(currentScroll - targetY);

      if (distance <= 6) {
        clearTimeout(manualScrollTimer);
        onManualScrollDone();
        triggerTargetHighlight(targetEl);
        return;
      }

      pendingTargetEl = targetEl;
      startManualScroll(Math.min(2400, Math.max(600, distance * 0.15 + 400)));
      performScroll(targetY);

      triggerTargetHighlight(targetEl);
    }

    let lastActiveTocLink = null;
    let lastTocUserInteract = 0;
    if (tocSidebar) {
      if (window._uvmTocWheelHandler) {
        tocSidebar.removeEventListener('wheel', window._uvmTocWheelHandler);
      }
      window._uvmTocWheelHandler = function (e) {
        lastTocUserInteract = Date.now();
        if (e.ctrlKey) return;
        const compact = isCompactTocMode();
        if (compact && (!tocInner || !tocInner.contains(e.target))) return;
        const scrollBox = tocInner || tocSidebar;
        if (!scrollBox) return;

        const maxScroll = scrollBox.scrollHeight - scrollBox.clientHeight;
        if (maxScroll <= 1) {
          e.preventDefault();
          return;
        }
        if ((e.deltaY < 0 && scrollBox.scrollTop <= 0) ||
          (e.deltaY > 0 && scrollBox.scrollTop >= maxScroll - 1)) {
          e.preventDefault();
        }
      };
      tocSidebar.addEventListener('wheel', window._uvmTocWheelHandler, { passive: false });

      if (window._uvmTocTouchMoveHandler) {
        tocSidebar.removeEventListener('touchmove', window._uvmTocTouchMoveHandler);
      }
      window._uvmTocTouchMoveHandler = function (e) {
        lastTocUserInteract = Date.now();
        const compact = isCompactTocMode();
        if (compact && (!tocInner || !tocInner.contains(e.target))) return;
        const scrollBox = tocInner || tocSidebar;
        if (scrollBox && scrollBox.scrollHeight <= scrollBox.clientHeight + 1) {
          e.preventDefault();
        }
      };
      tocSidebar.addEventListener('touchmove', window._uvmTocTouchMoveHandler, { passive: false });
    }

    function scrollTocToItem(linkEl, opts) {
      if (!linkEl || !tocSidebar) return;
      if (linkEl.offsetParent === null) return;
      const scrollBox = tocInner || tocSidebar;
      const options = opts || {};
      if (!options.force && (Date.now() - lastTocUserInteract < 1500 || scrollBox.matches(':hover'))) {
        return;
      }
      const sidebarRect = scrollBox.getBoundingClientRect();
      const linkRect = linkEl.getBoundingClientRect();
      if (linkRect.height === 0 || sidebarRect.height === 0) return;

      const pad = 16;
      const isAbove = linkRect.top < sidebarRect.top + pad;
      const isBelow = linkRect.bottom > sidebarRect.bottom - pad;
      if (!isAbove && !isBelow) return;

      const currentScroll = scrollBox.scrollTop;
      let targetOffset;
      if (options.center) {
        targetOffset = linkRect.top - sidebarRect.top + currentScroll - (sidebarRect.height / 2) + (linkRect.height / 2);
      } else if (isAbove) {
        targetOffset = currentScroll + (linkRect.top - sidebarRect.top) - pad;
      } else {
        targetOffset = currentScroll + (linkRect.bottom - sidebarRect.bottom) + pad;
      }
      targetOffset = Math.max(0, targetOffset);

      if (options.smooth) {
        try {
          scrollBox.scrollTo({ top: targetOffset, behavior: 'smooth' });
        } catch (e) {
          scrollBox.scrollTop = targetOffset;
        }
      } else {
        scrollBox.scrollTop = targetOffset;
      }
    }

    function setMobileTocOpen(isOpen) {
      if (!tocSidebar || !mobileTriggerBtn) return;
      const nextState = !!isOpen && isCompactTocMode();
      tocSidebar.classList.toggle('toc-mobile-open', nextState);
      mobileTriggerBtn.setAttribute('aria-expanded', nextState ? 'true' : 'false');
      if (nextState && lastActiveTocLink) {
        requestAnimationFrame(function () {
          scrollTocToItem(lastActiveTocLink, { force: true, smooth: false, center: true });
        });
      }
    }

    if (mobileTriggerBtn) {
      mobileTriggerBtn.onclick = function (e) {
        e.stopPropagation();
        setMobileTocOpen(!tocSidebar.classList.contains('toc-mobile-open'));
      };
    }

    if (window._uvmTocMobileDocClickHandler) {
      document.removeEventListener('click', window._uvmTocMobileDocClickHandler);
    }
    window._uvmTocMobileDocClickHandler = function (e) {
      if (tocSidebar.classList.contains('toc-mobile-open') && !tocSidebar.contains(e.target)) {
        setMobileTocOpen(false);
      }
    };
    document.addEventListener('click', window._uvmTocMobileDocClickHandler);

    if (window._uvmTocMobileKeyHandler) {
      document.removeEventListener('keydown', window._uvmTocMobileKeyHandler);
    }
    window._uvmTocMobileKeyHandler = function (e) {
      if (e.key === 'Escape' && tocSidebar.classList.contains('toc-mobile-open')) {
        setMobileTocOpen(false);
        if (mobileTriggerBtn) mobileTriggerBtn.focus();
      }
    };
    document.addEventListener('keydown', window._uvmTocMobileKeyHandler);

    if (window._uvmTocMobileResizeHandler) {
      window.removeEventListener('resize', window._uvmTocMobileResizeHandler);
    }
    window._uvmTocMobileResizeHandler = function () {
      if (!isCompactTocMode() && tocSidebar.classList.contains('toc-mobile-open')) {
        setMobileTocOpen(false);
      }
      updatePinnedState();
    };
    window.addEventListener('resize', window._uvmTocMobileResizeHandler, { passive: true });

    function resolveScrollContainer(el) {
      if (!el || !el.closest) return el;
      if (el.classList && (el.classList.contains('inherited-methods-section') || el.classList.contains('Summary') || el.classList.contains('rn-dev-card'))) return el;
      const inhEntry = el.closest('.inherited-topic-entry');
      if (inhEntry) return inhEntry;
      const inhSec = el.closest('.inherited-methods-section');
      if (inhSec) return inhSec;
      const summarySec = el.closest('.Summary');
      if (summarySec) return summarySec;
      return el.closest('#Content > div') || el.closest('.CTopic') || el;
    }

    function syncUrlAndParentDocNav(link, target, targetId) {
      if (!target) return;
      const semanticAnchor = (link && link.getAttribute('data-anchor')) ||
        target.getAttribute('data-anchor') ||
        (targetId && !targetId.startsWith('doc-nav-item-') && targetId !== 'doc-nav-main' ? targetId : '');
      const realId = semanticAnchor || target.id || targetId;
      if (!realId) return;
      try {
        history.replaceState(null, null, '#' + realId);
      } catch (err) { }
      if (window.parent && window.parent !== window) {
        try {
          const docMatch = window.location.pathname.match(/(docs_view\/.*)$/);
          if (docMatch) {
            const docRel = docMatch[1];
            window.parent.postMessage({ type: 'docNavigated', url: docRel + '#' + realId }, '*');
          }
        } catch (err) { }
      }
    }

    // Click on TOC link
    const tocLinks = tocNav.querySelectorAll('.doc-toc-link');
    tocLinks.forEach(function (link) {
      link.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        const targetId = link.getAttribute('data-target-id');
        const target = document.getElementById(targetId) || document.querySelector('[data-doc-topic="' + targetId + '"]');

        tocLinks.forEach(function (l) { l.classList.remove('active'); });
        link.classList.add('active');
        lastActiveTocLink = link;
        updateMobileCurrentLabel((link.textContent || '').trim());
        setMobileTocOpen(false);

        const parentGroupBlock = link.closest('.doc-toc-group-block');
        if (parentGroupBlock && parentGroupBlock.classList.contains('collapsed')) {
          parentGroupBlock.classList.remove('collapsed');
          updateToggleAllBtn();
        }

        const inhSecId = link.getAttribute('data-inherited-section-id');
        if (inhSecId) {
          const inhSec = document.getElementById(inhSecId);
          if (inhSec && typeof inhSec._ensureExpandedAndRendered === 'function') {
            inhSec._ensureExpandedAndRendered(function () {
              requestAnimationFrame(function () {
                const resolvedTarget = document.getElementById(targetId);
                if (resolvedTarget) {
                  scrollToElement(resolvedTarget);
                  syncUrlAndParentDocNav(link, resolvedTarget, targetId);
                }
              });
            });
            return;
          }
        }

        if (target) {
          scrollToElement(target);
          syncUrlAndParentDocNav(link, target, targetId);
        }
      });
    });

    // Content in-page link click handling (bind once across TOC rebuilds)
    if (window._uvmTocContentClickHandler) {
      contentEl.removeEventListener('click', window._uvmTocContentClickHandler);
    }
    window._uvmTocContentClickHandler = function (e) {
      const link = e.target.closest('a[href*="#"]');
      if (!link) return;
      const href = link.getAttribute('href');
      if (!href || href === '#' || href.startsWith('javascript:')) return;
      if (link.classList.contains('src-code-link') || href.includes('src_view/')) return;

      if (href.startsWith('#')) {
        const targetId = link.getAttribute('data-target-id') || href.substring(1);
        let target = findDocTargetElement(null, targetId);
        let inhSec = null;
        if (target) {
          const parentInh = target.closest ? target.closest('.inherited-methods-section') : null;
          if (parentInh) {
            inhSec = parentInh;
          }
        } else {
          inhSec = findMatchingInheritedSection(targetId);
        }

        if (target) {
          target = resolveScrollContainer(target);
        }

        if (inhSec && typeof inhSec._ensureExpandedAndRendered === 'function') {
          e.preventDefault();
          inhSec._ensureExpandedAndRendered(function () {
            const memberSafe = (targetId && targetId.includes('.')) ? targetId.slice(targetId.lastIndexOf('.') + 1).replace(/[^A-Za-z0-9_]/g, '_') : '';
            let resolvedTarget = document.getElementById(targetId);
            if (!resolvedTarget) {
              try {
                resolvedTarget = inhSec.querySelector('[data-anchor="' + CSS.escape(targetId) + '"]') ||
                  inhSec.querySelector('a[name="' + CSS.escape(targetId) + '"]') ||
                  document.querySelector('[data-anchor="' + CSS.escape(targetId) + '"]');
              } catch (err) { }
            }
            if (!resolvedTarget && memberSafe) {
              resolvedTarget = document.getElementById(inhSec.id + '-' + memberSafe);
            }
            if (!resolvedTarget) {
              resolvedTarget = target || inhSec;
            }
            if (resolvedTarget) {
              resolvedTarget = resolveScrollContainer(resolvedTarget);
              scrollToElement(resolvedTarget);
            }
          });
          return;
        }
        if (target) {
          e.preventDefault();
          scrollToElement(target);

          const semanticAnchor = target.getAttribute('data-anchor') ||
            (targetId && !targetId.startsWith('doc-nav-item-') && targetId !== 'doc-nav-main' ? targetId : '') ||
            (target.id && !target.id.startsWith('doc-nav-item-') && target.id !== 'doc-nav-main' ? target.id : '');
          const realId = semanticAnchor || target.id || target.getAttribute('data-doc-topic') || targetId;
          try {
            history.replaceState(null, null, '#' + realId);
          } catch (err) { }

          if (window.parent && window.parent !== window) {
            try {
              const docMatch = window.location.pathname.match(/(docs_view\/.*)$/);
              if (docMatch && realId) {
                const docRel = docMatch[1];
                window.parent.postMessage({ type: 'docNavigated', url: docRel + '#' + realId }, '*');
              }
            } catch (err) { }
          }

          if (tocNav && realId) {
            const mLink = tocNav.querySelector('.doc-toc-link[data-target-id="' + (target.id || realId) + '"]') ||
              tocNav.querySelector('.doc-toc-link[data-anchor="' + CSS.escape(realId) + '"]');
            if (mLink) {
              tocLinks.forEach(function (l) { l.classList.remove('active'); });
              mLink.classList.add('active');
              const pB = mLink.closest('.doc-toc-group-block');
              if (pB && pB.classList.contains('collapsed')) {
                pB.classList.remove('collapsed');
                updateToggleAllBtn();
              }
              scrollTocToItem(mLink, { force: true, smooth: true, center: true });
            }
          }
        }
      }
    };
    contentEl.addEventListener('click', window._uvmTocContentClickHandler);

    // Group chevron toggles
    const chevronBtns = tocNav.querySelectorAll('.doc-toc-chevron-btn');
    chevronBtns.forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        const block = btn.closest('.doc-toc-group-block, .doc-toc-group-item');
        if (block) {
          block.classList.toggle('collapsed');
          updateToggleAllBtn();
        }
      });
    });

    const groupHeaders = tocNav.querySelectorAll('.doc-toc-group-header');
    groupHeaders.forEach(function (header) {
      header.addEventListener('click', function (e) {
        if (e.target.closest('.doc-toc-chevron-btn') || e.target.closest('.doc-toc-link')) return;
        const btn = header.querySelector('.doc-toc-chevron-btn');
        if (btn) btn.click();
      });
    });

    function updateToggleAllBtn() {
      if (!toggleAllBtn) return;
      const allBlocks = tocNav.querySelectorAll('.doc-toc-group-block');
      if (allBlocks.length === 0) return;
      const allCollapsed = Array.from(allBlocks).every(function (b) { return b.classList.contains('collapsed'); });
      const textSpan = toggleAllBtn.querySelector('.toc-toggle-text');
      const icon = toggleAllBtn.querySelector('.toc-toggle-icon');
      if (allCollapsed) {
        if (textSpan) textSpan.textContent = 'Expand all';
        if (icon) icon.innerHTML = '<polyline points="4 6 12 14 20 6"/>';
      } else {
        if (textSpan) textSpan.textContent = 'Collapse all';
        if (icon) icon.innerHTML = '<polyline points="4 14 12 6 20 14"/>';
      }
    }

    if (toggleAllBtn) {
      toggleAllBtn.onclick = function () {
        const allBlocks = tocNav.querySelectorAll('.doc-toc-group-block');
        const anyExpanded = Array.from(allBlocks).some(function (b) { return !b.classList.contains('collapsed'); });
        if (anyExpanded) {
          allBlocks.forEach(function (b) { b.classList.add('collapsed'); });
        } else {
          allBlocks.forEach(function (b) { b.classList.remove('collapsed'); });
        }
        updateToggleAllBtn();
      };
    }

    // ScrollSpy
    let scrollTimer = null;
    function updateScrollSpy() {
      if (isManualScrolling) return;

      const spyThreshold = getBreadcrumbsHeight() + (isCompactTocMode() ? 100 : 76);
      const scrollTop = window.pageYOffset || document.documentElement.scrollTop || document.body.scrollTop || 0;
      const atBottom = (window.innerHeight + scrollTop) >= (document.documentElement.scrollHeight - 4);
      let activeItem = null;
      let lastVisibleItem = null;
      for (let i = 0; i < allNavItems.length; i++) {
        const item = allNavItems[i];
        const el = item.el || document.getElementById(item.id);
        if (!el || el.offsetParent === null) continue;
        lastVisibleItem = item;
        const rect = el.getBoundingClientRect();
        if (rect.top <= spyThreshold) {
          activeItem = item;
        }
      }

      if (atBottom && lastVisibleItem) {
        activeItem = lastVisibleItem;
      } else if (!activeItem && allNavItems.length > 0) {
        activeItem = allNavItems[0];
      }

      if (activeItem && activeItem.link) {
        let visualLink = activeItem.link;
        const parentBlock = activeItem.link.closest('.doc-toc-group-block');
        if (parentBlock && parentBlock.classList.contains('collapsed') && !activeItem.link.classList.contains('doc-toc-group-title')) {
          const groupTitleLink = parentBlock.querySelector('.doc-toc-group-title');
          if (groupTitleLink) visualLink = groupTitleLink;
        }
        updateMobileCurrentLabel((visualLink.textContent || activeItem.title || '').trim());

        const linkChanged = visualLink !== lastActiveTocLink;
        lastActiveTocLink = visualLink;

        tocLinks.forEach(function (link) {
          link.classList.toggle('active', link === visualLink);
        });

        if (linkChanged) {
          scrollTocToItem(visualLink, { smooth: false, center: false });

          if (window.parent && window.parent !== window) {
            try {
              window.parent.postMessage({
                type: 'docSectionChanged',
                anchor: activeItem.anchor || activeItem.id,
                id: activeItem.id,
                title: activeItem.title
              }, '*');
            } catch (err) { }
          }
        }
      }
    }

    if (window._uvmTocScrollEndHandler) {
      window.removeEventListener('scrollend', window._uvmTocScrollEndHandler);
    }
    window._uvmTocScrollEndHandler = function () {
      if (isManualScrolling) {
        clearTimeout(manualScrollTimer);
        checkAndCorrectScroll();
      }
    };
    window.addEventListener('scrollend', window._uvmTocScrollEndHandler);

    if (window._uvmTocScrollHandler) {
      window.removeEventListener('scroll', window._uvmTocScrollHandler);
    }
    window._uvmTocScrollHandler = function () {
      updatePinnedState();
      if (isManualScrolling) {
        clearTimeout(manualScrollTimer);
        manualScrollTimer = setTimeout(checkAndCorrectScroll, 160);
        return;
      }
      if (scrollTimer) return;
      scrollTimer = requestAnimationFrame(function () {
        updateScrollSpy();
        scrollTimer = null;
      });
    };
    window.addEventListener('scroll', window._uvmTocScrollHandler, { passive: true });

    function findDocTargetElement(anchor, targetId, exactOnly) {
      if (!anchor && !targetId) return null;
      const idToTry = targetId || anchor;
      const rawAnchor = anchor || targetId;

      // Special top-level anchors
      if (idToTry === 'MainTopic' || idToTry === 'Overview' || idToTry === 'doc-nav-main') {
        return document.getElementById('doc-nav-main') || document.getElementById('MainTopic') || document.body;
      }
      if (idToTry === 'Contents' || idToTry === 'doc-nav-contents') {
        return document.getElementById('doc-nav-contents') || document.querySelector('.ContentsSummary');
      }
      if (idToTry === 'Summary' || idToTry === 'doc-nav-summary') {
        return document.getElementById('doc-nav-summary') || document.querySelector('.ClassSummary, .Summary');
      }

      // Build list of string variants to search (handling decoded URL, backticks, percent-encoding)
      const variants = new Set();
      [idToTry, rawAnchor].forEach(str => {
        if (!str) return;
        variants.add(str);
        try {
          const dec = decodeURIComponent(str);
          variants.add(dec);
          variants.add(dec.replace(/^`/, ''));
          variants.add('`' + dec.replace(/^`/, ''));
          variants.add(stripTypeParams(dec));
        } catch (e) { }
        if (str.includes('%60')) {
          const unpct = str.replace(/%60/g, '`');
          variants.add(unpct);
          variants.add(unpct.replace(/^`/, ''));
        }
        if (str.includes('%23')) {
          const unpct = str.replace(/%23/g, '#');
          variants.add(unpct);
          variants.add(stripTypeParams(unpct));
        }
        variants.add(str.replace(/^`/, ''));
        variants.add('`' + str.replace(/^`/, ''));
        variants.add(stripTypeParams(str));
      });

      const contentScope = document.getElementById('Content') || document;
      function isTocLinkEl(el) {
        return !!(el && ((el.classList && el.classList.contains('doc-toc-link')) || (el.closest && el.closest('#doc-toc-sidebar'))));
      }

      // 1. Direct getElementById with variants
      for (const v of variants) {
        try {
          const el = document.getElementById(v);
          if (el && !isTocLinkEl(el)) return el;
        } catch (e) { }
      }

      // 2. Exact attribute matches on data-anchor, data-doc-topic, a[name] (scoped away from TOC sidebar)
      for (const v of variants) {
        try {
          const safe = CSS.escape(v);
          const el = contentScope.querySelector(`[data-anchor="${safe}"]`) ||
            contentScope.querySelector(`[data-doc-topic="${safe}"]`) ||
            contentScope.querySelector(`a[name="${safe}"]`);
          if (el && !isTocLinkEl(el)) return el;
        } catch (e) { }
        try {
          const safe = v.replace(/"/g, '\\"');
          const el = contentScope.querySelector(`[data-anchor="${safe}"]`) ||
            contentScope.querySelector(`[data-doc-topic="${safe}"]`) ||
            contentScope.querySelector(`a[name="${safe}"]`);
          if (el && !isTocLinkEl(el)) return el;
        } catch (e) { }
      }

      // 3. Fallback: linear scan of elements with data-anchor, data-doc-topic, or a[name]
      const candidates = Array.from(contentScope.querySelectorAll('[data-anchor], [data-doc-topic], a[name]')).filter(function (c) {
        return !isTocLinkEl(c);
      });
      for (let i = 0; i < candidates.length; i++) {
        const c = candidates[i];
        const da = c.getAttribute('data-anchor') || '';
        const dt = c.getAttribute('data-doc-topic') || '';
        const nm = c.getAttribute('name') || '';
        const daClean = stripTypeParams(da);
        for (const v of variants) {
          if (da === v || dt === v || nm === v || daClean === v) {
            return c;
          }
        }
      }

      // 4. Case-insensitive or stripped suffix fallback (e.g. "uvm_component.accept_tr" -> method "accept_tr")
      if (!exactOnly) {
        for (const v of variants) {
          const dotIdx = v.lastIndexOf('.');
          if (dotIdx !== -1) {
            const shortName = v.slice(dotIdx + 1);
            for (let i = 0; i < candidates.length; i++) {
              const c = candidates[i];
              const da = c.getAttribute('data-anchor') || '';
              const nm = c.getAttribute('name') || '';
              if (da === shortName || nm === shortName || da.endsWith('.' + shortName)) {
                return c;
              }
            }
          }
        }
      }

      return null;
    }

    // Cross-frame scrollToSection listener (register once across TOC rebuilds)
    if (!window._uvmTocScrollMsgRegistered) {
      window._uvmTocScrollMsgRegistered = true;
      registerMessageHandler(function (data) {
        if (data.type === 'scrollToSection') {
          let anchor = data.anchor;
          let targetId = data.id || anchor;
          try { if (anchor) anchor = decodeURIComponent(String(anchor)); } catch (e) { }
          try { if (targetId) targetId = decodeURIComponent(String(targetId)); } catch (e) { }
          const navToken = data.navToken;

          if (wildcardManifest && wildcardManifest.variants) {
            const wResolved = resolveWildcardTarget(targetId) || resolveWildcardTarget(anchor);
            if (wResolved) {
              applyWildcardVariant(wResolved.variant ? wResolved.variant.name : '', false);
              if (wResolved.resolvedId) {
                anchor = wResolved.resolvedId;
                targetId = wResolved.resolvedId;
              }
            } else if (targetId === 'MainTopic' && currentWildcardVariant) {
              applyWildcardVariant('', false);
            }
          }

          // 1. Check exact native element first so own members of parameterized/multi-class pages aren't hijacked by inherited fallback
          const nativeTarget = findDocTargetElement(anchor, targetId, true);
          const nativeInhSec = nativeTarget && nativeTarget.closest ? nativeTarget.closest('.inherited-methods-section') : null;
          const inhSec = nativeInhSec || ((nativeTarget && !(targetId && targetId.indexOf('doc-nav-inherited') === 0))
            ? null
            : (findMatchingInheritedSection(targetId) || findMatchingInheritedSection(anchor)));

          if (inhSec && typeof inhSec._ensureExpandedAndRendered === 'function') {
            pendingSectionScroll = null;
            inhSec._ensureExpandedAndRendered(function () {
              const memberSafe = (targetId && targetId.includes('.'))
                ? targetId.slice(targetId.lastIndexOf('.') + 1).replace(/[^A-Za-z0-9_]/g, '_')
                : (targetId ? targetId.replace(/[^A-Za-z0-9_]/g, '_') : '');

              let resolvedTarget = document.getElementById(targetId);
              if (!resolvedTarget) {
                try {
                  resolvedTarget = inhSec.querySelector('[data-origin-anchor="' + CSS.escape(targetId) + '"]') ||
                    inhSec.querySelector('[data-anchor="' + CSS.escape(targetId) + '"]') ||
                    inhSec.querySelector('a[name="' + CSS.escape(targetId) + '"]') ||
                    document.querySelector('[data-origin-anchor="' + CSS.escape(targetId) + '"]') ||
                    document.querySelector('[data-anchor="' + CSS.escape(targetId) + '"]');
                } catch (err) { }
              }
              if (!resolvedTarget && memberSafe) {
                resolvedTarget = document.getElementById(inhSec.id + '-' + memberSafe) ||
                  inhSec.querySelector('.inherited-topic-entry[id$="-' + CSS.escape(memberSafe) + '"]') ||
                  inhSec.querySelector('[data-member-name="' + CSS.escape(memberSafe) + '"]');
              }
              if (!resolvedTarget) {
                resolvedTarget = inhSec.querySelector('.inherited-topic-entry[data-origin-class="' + CSS.escape(targetId) + '"]');
              }
              if (!resolvedTarget) {
                resolvedTarget = inhSec;
              }
              if (resolvedTarget) {
                resolvedTarget = resolveScrollContainer(resolvedTarget);
              }

              requestAnimationFrame(function () {
                setTimeout(function () {
                  expandAllRetractedAncestors(resolvedTarget);
                  scrollToElement(resolvedTarget);
                  sendScrollAck(navToken, anchor, targetId);
                  const liveTocNav = document.getElementById('doc-toc-nav');
                  if (liveTocNav) {
                    const targetNavId = resolvedTarget.id || resolvedTarget.getAttribute('data-doc-topic');
                    const targetAnchor = resolvedTarget.getAttribute('data-anchor') || anchor || targetId;
                    const mLink = (memberSafe && liveTocNav.querySelector('.doc-toc-link[data-target-id="' + inhSec.id + '-' + memberSafe + '"]')) ||
                      (targetNavId && liveTocNav.querySelector('.doc-toc-link[data-target-id="' + targetNavId + '"]')) ||
                      (targetAnchor && liveTocNav.querySelector('.doc-toc-link[data-anchor="' + CSS.escape(targetAnchor) + '"]')) ||
                      (targetId && liveTocNav.querySelector('.doc-toc-link[data-anchor="' + CSS.escape(targetId) + '"]')) ||
                      liveTocNav.querySelector('.doc-toc-link[data-target-id="' + inhSec.id + '"]');
                    if (mLink) {
                      liveTocNav.querySelectorAll('.doc-toc-link').forEach(function (l) { l.classList.remove('active'); });
                      mLink.classList.add('active');
                      const pB = mLink.closest('.doc-toc-group-block');
                      if (pB && pB.classList.contains('collapsed')) {
                        pB.classList.remove('collapsed');
                      }
                      scrollTocToItem(mLink, { force: true, smooth: true, center: true });
                    }
                  }
                }, 40);
              });
            });
            return;
          }

          // 2. Otherwise find native element on page
          let target = findDocTargetElement(anchor, targetId);
          if (target) {
            pendingSectionScroll = null;
            target = resolveScrollContainer(target);
            expandAllRetractedAncestors(target);
            requestAnimationFrame(function () {
              setTimeout(function () {
                scrollToElement(target);
                sendScrollAck(navToken, anchor, targetId);
                const liveTocNav = document.getElementById('doc-toc-nav');
                if (liveTocNav) {
                  const targetNavId = target.id || target.getAttribute('data-doc-topic');
                  const targetAnchor = target.getAttribute('data-anchor') || anchor || targetId;
                  const mLink = (targetNavId && liveTocNav.querySelector('.doc-toc-link[data-target-id="' + targetNavId + '"]')) ||
                    (targetAnchor && liveTocNav.querySelector('.doc-toc-link[data-anchor="' + CSS.escape(targetAnchor) + '"]')) ||
                    (targetId && liveTocNav.querySelector('.doc-toc-link[data-anchor="' + CSS.escape(targetId) + '"]'));
                  if (mLink) {
                    liveTocNav.querySelectorAll('.doc-toc-link').forEach(function (l) { l.classList.remove('active'); });
                    mLink.classList.add('active');
                    const pB = mLink.closest('.doc-toc-group-block');
                    if (pB && pB.classList.contains('collapsed')) {
                      pB.classList.remove('collapsed');
                    }
                    scrollTocToItem(mLink, { force: true, smooth: true, center: true });
                  }
                }
              }, 40);
            });
          } else if (targetId || anchor) {
            // Inherited sections may not be injected yet (e.g. deferred uvm_symbol_quick.js)
            pendingSectionScroll = { anchor: anchor, id: targetId, navToken: navToken };
          }
        }
      });
    }

    window._uvmTocUpdateScrollSpy = updateScrollSpy;

    function handleHashNav(hashVal) {
      if (!hashVal) return;
      const raw = decodeURIComponent(hashVal.replace(/^#/, ''));
      if (!raw) return;
      setTimeout(function () {
        window.postMessage({ type: 'scrollToSection', anchor: raw, id: raw }, '*');
      }, 160);
    }

    if (!window._uvmTocHashHandlersBound) {
      window._uvmTocHashHandlersBound = true;
      if (window.location.hash) handleHashNav(window.location.hash);
      window.addEventListener('hashchange', function () { handleHashNav(window.location.hash); });
      window.addEventListener('load', function () { if (window.location.hash) handleHashNav(window.location.hash); });
    }
    setTimeout(function () {
      updateScrollSpy();
      updatePinnedState();
    }, 120);
  }

  // =========================================================================
  // Scroll Position & Reading Level Preserver (on resize, split toggle, reflow)
  // =========================================================================

  let activeAnchorEl = null;
  let activeAnchorOffset = 0;
  let activeScrollRatio = 0;
  let isAnchorUpdating = false;

  function findTopmostVisibleElement() {
    // 1. Check headings and section landmarks first (invariant height, perfect anchors)
    const headings = document.querySelectorAll(
      '.CTitle, .STitle, h1, h2, h3, .topo-header, .studio-header, .sim-header, .doc-source-banner, .example-source-banner, .file-code-pane.active tr, .sv-code-table tr'
    );
    let bestEl = null;
    let minDistance = Infinity;
    const viewportHeight = window.innerHeight || document.documentElement.clientHeight || 800;

    const topTarget = getBreadcrumbsHeight() + 24;
    for (let i = 0; i < headings.length; i++) {
      const el = headings[i];
      const rect = el.getBoundingClientRect();
      if (rect.top >= -40 && rect.top <= viewportHeight * 0.6) {
        const dist = Math.abs(rect.top - topTarget);
        if (dist < minDistance) {
          minDistance = dist;
          bestEl = el;
        }
      }
    }
    if (bestEl) return bestEl;

    // 2. Fallback to compact content blocks
    const blocks = document.querySelectorAll('.CTopic, .CBody > p, .topo-card, .doc-source-banner');
    for (let i = 0; i < blocks.length; i++) {
      const el = blocks[i];
      const rect = el.getBoundingClientRect();
      if (rect.bottom > 20 && rect.top <= viewportHeight * 0.5) {
        return el;
      }
    }
    return null;
  }

  function saveScrollAnchor() {
    if (isAnchorUpdating) return;
    const scrollEl = document.scrollingElement || document.documentElement || document.body;
    const scrollY = window.pageYOffset || document.documentElement.scrollTop || document.body.scrollTop || 0;
    const maxScroll = Math.max(1, scrollEl.scrollHeight - window.innerHeight);
    activeScrollRatio = scrollY / maxScroll;

    const el = findTopmostVisibleElement();
    if (el) {
      activeAnchorEl = el;
      activeAnchorOffset = el.getBoundingClientRect().top;
    }
  }

  function restoreScrollAnchor() {
    isAnchorUpdating = true;
    const scrollEl = document.scrollingElement || document.documentElement || document.body;
    const currentScroll = window.pageYOffset || document.documentElement.scrollTop || document.body.scrollTop || 0;

    // Force instantaneous non-animated repositioning to eliminate laggy/strange gliding transitions
    const docEl = document.documentElement;
    const prevScrollBehavior = docEl.style.scrollBehavior;
    docEl.style.scrollBehavior = 'auto';

    if (activeAnchorEl && activeAnchorEl.isConnected) {
      const rect = activeAnchorEl.getBoundingClientRect();
      const diff = rect.top - activeAnchorOffset;
      if (Math.abs(diff) > 1) {
        const targetY = Math.max(0, currentScroll + diff);
        window.scrollTo(0, targetY);
        if (scrollEl) scrollEl.scrollTop = targetY;
      }
    } else if (activeScrollRatio > 0) {
      const maxScroll = Math.max(1, scrollEl.scrollHeight - window.innerHeight);
      const targetY = Math.round(activeScrollRatio * maxScroll);
      window.scrollTo(0, targetY);
      if (scrollEl) scrollEl.scrollTop = targetY;
    }

    requestAnimationFrame(function () {
      docEl.style.scrollBehavior = prevScrollBehavior || '';
      isAnchorUpdating = false;
      saveScrollAnchor();
    });
  }

  function initScrollAnchor() {
    let lastWidth = window.innerWidth;

    function handleResize() {
      const currentWidth = window.innerWidth;
      if (Math.abs(currentWidth - lastWidth) < 2) return;
      lastWidth = currentWidth;
      restoreScrollAnchor();
    }

    window.addEventListener('resize', handleResize, { passive: true });

    let scrollAnchorRaf = null;
    window.addEventListener('scroll', function () {
      if (isAnchorUpdating) return;
      if (scrollAnchorRaf) return;
      scrollAnchorRaf = requestAnimationFrame(function () {
        saveScrollAnchor();
        scrollAnchorRaf = null;
      });
    }, { passive: true });

    setTimeout(saveScrollAnchor, 150);

    registerMessageHandler(function (data) {
      if (data.type === 'saveScrollAnchor') {
        saveScrollAnchor();
      } else if (data.type === 'restoreScrollAnchor') {
        restoreScrollAnchor();
      }
    });
  }

  // =========================================================================
  // Heading Anchors & Canonical Link Sharing
  // =========================================================================

  function initHeadingAnchors() {
    const LINK_ICON_SVG = '<svg viewBox="0 0 24 24"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"></path><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"></path></svg>';
    const CHECK_ICON_SVG = '<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"></polyline></svg>';

    function getHeadingAnchor(headingEl) {
      if (!headingEl) return '';
      if (headingEl.id && headingEl.id !== 'IFirstHeading') return headingEl.id;

      const inhWrap = headingEl.closest('.inherited-topic-entry');
      if (inhWrap) {
        const inhAnchor = inhWrap.getAttribute('data-anchor');
        if (inhAnchor) return inhAnchor;
      }

      const aTag = headingEl.querySelector('a[name], a[id]');
      if (aTag) {
        const name = aTag.getAttribute('name') || aTag.getAttribute('id');
        if (name && !name.startsWith('link')) return name;
      }

      const wrap = headingEl.closest('[data-anchor], [data-doc-topic], .CClass, .CMethod, .CGroup, .Summary');
      if (wrap) {
        const anchor = wrap.getAttribute('data-anchor');
        if (anchor) return anchor;
        const topicId = wrap.id || wrap.getAttribute('data-doc-topic');
        if (topicId) return topicId;
      }

      const cleanText = headingEl.textContent.trim();
      return cleanText ? encodeURIComponent(cleanText) : '';
    }

    function setupHeading(heading) {
      if (heading.querySelector('.heading-anchor-btn')) return;
      const isPageTitle = heading.tagName === 'H1' && !!heading.closest('#doc-nav-main, #MainTopic');
      const anchor = isPageTitle ? '' : getHeadingAnchor(heading);
      if (!isPageTitle && !anchor) return;

      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'heading-anchor-btn';
      btn.setAttribute('aria-label', isPageTitle ? 'Copy link to this page' : 'Copy link to this section');
      btn.setAttribute('title', isPageTitle ? 'Copy link to this page' : 'Copy link to this section');
      if (isPageTitle) {
        btn.setAttribute('data-page-link', '1');
      } else {
        btn.setAttribute('data-anchor', anchor);
      }
      btn.innerHTML = LINK_ICON_SVG;

      const tip = document.createElement('span');
      tip.className = 'anchor-copy-tooltip';
      tip.textContent = 'Link copied!';
      btn.appendChild(tip);

      const titleMain = heading.querySelector('.inherited-title-main');
      if (titleMain) {
        titleMain.appendChild(btn);
      } else {
        const metaEl = heading.querySelector('.inherited-title-meta');
        if (metaEl) {
          heading.insertBefore(btn, metaEl);
        } else {
          heading.appendChild(btn);
        }
      }
    }

    function scanHeadings(container) {
      const root = container || document;
      root.querySelectorAll('.CTitle, .STitle, .IHeading').forEach(setupHeading);
    }
    window._scanHeadingAnchors = scanHeadings;

    scanHeadings();
    setTimeout(scanHeadings, 150);

    document.addEventListener('click', function (e) {
      const btn = e.target.closest('.heading-anchor-btn');
      if (!btn) return;

      e.preventDefault();
      e.stopPropagation();
      try {
        btn.blur();
      } catch (err) { }

      const isPageLink = btn.getAttribute('data-page-link') === '1';
      let anchor = btn.getAttribute('data-anchor') || '';
      if (!isPageLink && !anchor) return;
      anchor = resolveWildcardCopyAnchor(anchor, isPageLink);

      const hash = anchor ? ('#' + anchor) : '';
      if (window.parent && window.parent !== window) {
        if (anchor) {
          window.parent.postMessage({ type: 'syncDocAnchor', anchor }, '*');
        }
      } else {
        try {
          history.pushState(null, '', hash || (window.location.pathname + window.location.search));
        } catch (err) {
          if (hash) window.location.hash = hash;
        }
      }

      let fullUrl = '';
      const isExample = window.location.pathname.includes('examples_view/') || window.location.href.includes('examples_view/');
      const exMatch = window.location.pathname.match(/(examples_view\/.*)$/);
      const docMatch = window.location.pathname.match(/(docs_view\/.*)$/);
      const exRel = exMatch ? exMatch[1] : '';
      const docRel = docMatch ? docMatch[1] : '';

      if (window.parent && window.parent !== window) {
        try {
          let parentBase = '';
          try {
            parentBase = (window.parent.location.origin || '') + (window.parent.location.pathname || '');
          } catch (err) {
            parentBase = window.location.href.split(isExample ? '/examples_view/' : '/docs_view/')[0] + '/index.html';
          }
          if (isExample) {
            const exClean = exRel.replace(/^examples_view\//, '');
            fullUrl = `${parentBase}#/example/${exClean}${hash}`;
            window.parent.postMessage({ type: 'exampleNavigated', url: exRel + hash }, '*');
          } else {
            const docClean = docRel.replace(/^docs_view\//, '');
            const ver = getPageVersionId() || 'uvm-1.2';
            const verSeg = `/v/${encodeURIComponent(ver)}`;
            fullUrl = `${parentBase}#${verSeg}/doc/${docClean}${hash}`;
            window.parent.postMessage({ type: 'docNavigated', url: docRel + hash }, '*');
          }
        } catch (err) {
          fullUrl = window.location.href.split('#')[0] + hash;
        }
      } else {
        fullUrl = window.location.href.split('#')[0] + hash;
      }

      const tip = btn.querySelector('.anchor-copy-tooltip');
      copyText(fullUrl).then(function () {
        btn.classList.add('copied');
        btn.innerHTML = CHECK_ICON_SVG;
        if (tip) {
          tip.textContent = 'Link copied!';
          btn.appendChild(tip);
          tip.classList.add('show');
        }

        setTimeout(function () {
          btn.classList.remove('copied');
          btn.innerHTML = LINK_ICON_SVG;
          if (tip) {
            btn.appendChild(tip);
            tip.classList.remove('show');
          }
        }, 1800);
      }).catch(function (err) {
        console.error('Failed to copy link:', err);
      });
    });
  }

  // Code Studio & Editor Tools moved to js/code_studio.js (loaded on code-bearing views)
  function initCodeStudio() {
    if (currentStudioController) return currentStudioController;
    if (window.CodeStudio && typeof window.CodeStudio.init === 'function') {
      currentStudioController = window.CodeStudio.init();
      return currentStudioController;
    }
    return null;
  }

  // =========================================================================
  // UVM Symbol Resolution, Disambiguation Popover & Cross-Frame Routing
  // =========================================================================

  const HOVERABLE_TOKEN_CLASSES = ['sv-ident', 'sv-type', 'sv-uvm-type', 'sv-method', 'sv-macro', 'sv-constant'];

  function isHoverableToken(el) {
    if (!el || !el.classList) return false;
    for (let i = 0; i < HOVERABLE_TOKEN_CLASSES.length; i++) {
      if (el.classList.contains(HOVERABLE_TOKEN_CLASSES[i])) return true;
    }
    return false;
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function getCurrentBackContext() {
    try {
      const p = window.location.pathname.replace(/\\/g, '/');
      const tutMatch = p.match(/(tutorial_view\/[^/]+\.html)$/);
      if (tutMatch) {
        return { kind: 'tutorial', url: tutMatch[1], title: document.title.split('|')[0].trim() };
      }
      const exMatch = p.match(/(examples_view\/[^/]+\/[^/]+\.html)$/);
      if (exMatch) {
        return { kind: 'example', url: exMatch[1], title: document.title.split('|')[0].trim() };
      }
    } catch (e) { }
    return null;
  }

  function dispatchOpenDoc(docUrl, symbol, ownerClass) {
    const fromCtx = getCurrentBackContext();
    if (window.parent && window.parent !== window) {
      if (!fromCtx) {
        try {
          if (window.parent.openDocView) {
            window.parent.openDocView(docUrl || undefined, symbol, ownerClass || undefined);
            return;
          }
        } catch (err) { }
      }
      window.parent.postMessage({
        type: 'openDocView',
        symbol: symbol,
        ownerClass: ownerClass || undefined,
        url: docUrl || undefined,
        fromTutorial: fromCtx || undefined
      }, '*');
      return;
    }
    if (docUrl) {
      window.location.href = '../' + docUrl.replace(/^(\.\.\/)+/, '');
    }
  }

  function dispatchOpenSource(srcUrl) {
    if (!srcUrl) return;
    if (window.parent && window.parent !== window) {
      try {
        if (window.parent.openSourceView) {
          window.parent.openSourceView(srcUrl);
          return;
        }
      } catch (err) { }
      window.parent.postMessage({ type: 'openSourceView', url: srcUrl }, '*');
      return;
    }
    window.location.href = '../' + srcUrl.replace(/^(\.\.\/)+/, '');
  }

  function getUvmAncestorChain(clsName) {
    const chain = [];
    const seen = new Set();
    let curr = clsName;
    let nodes = null;
    try {
      nodes = window.parent && window.parent.UVM_DATA && window.parent.UVM_DATA.classHierarchy
        ? window.parent.UVM_DATA.classHierarchy.nodes
        : null;
    } catch (err) {
      nodes = null;
    }
    while (curr && !seen.has(curr)) {
      seen.add(curr);
      chain.push(curr);
      if (nodes && nodes[curr]) {
        curr = nodes[curr].parent;
      } else {
        const syms = getUvmSymbols();
        curr = (syms && syms.classParents && syms.classParents[curr]) ? syms.classParents[curr].parent : null;
      }
    }
    return chain;
  }

  const SV_NATIVE_METHODS_JS = new Set([
    'size', 'exists', 'delete', 'first', 'last', 'next', 'prev',
    'find', 'find_index', 'find_first', 'find_last', 'min', 'max', 'sum',
    'sort', 'rsort', 'shuffle', 'reverse', 'unique',
    'pop_front', 'pop_back', 'push_front', 'push_back', 'insert',
    'num', 'len', 'substr', 'atoi', 'atohex', 'atooct', 'atobin', 'itoa', 'hextoa', 'octtoa', 'bintoa',
    'toupper', 'tolower', 'getc', 'putc', 'compare', 'icompare'
  ]);

  function isKnownUvmOwnerClass(clsName, syms) {
    if (!clsName) return false;
    if (clsName === 'Global' || clsName === 'Globals') return true;
    return Boolean((syms.classes && syms.classes[clsName]) || (syms.classParents && syms.classParents[clsName]));
  }

  function resolveUvmClassField(clsName, fieldName, syms) {
    if (!clsName || !fieldName || !syms || !syms.classFields) return null;
    const chain = getUvmAncestorChain(clsName);
    for (let i = 0; i < chain.length; i++) {
      const cmap = syms.classFields[chain[i]];
      if (cmap && cmap[fieldName]) {
        return Object.assign({ class: chain[i] }, cmap[fieldName]);
      }
    }
    return null;
  }

  const PRIORITY_DISAMBIG_CLASSES = new Set([
    'Global', 'Globals', 'uvm_object', 'uvm_component', 'uvm_objection',
    'uvm_phase', 'uvm_config_db', 'uvm_reg', 'uvm_reg_field', 'uvm_mem',
    'uvm_reg_block', 'uvm_analysis_port', 'uvm_tlm_fifo', 'uvm_sequence_base',
    'uvm_sequencer_base', 'uvm_root', 'uvm_factory', 'uvm_report_object'
  ]);

  function formatSingleSymbol(name, type, entry) {
    return {
      isAmbiguous: false,
      name: name,
      type: (entry && entry.type) || type || 'symbol',
      kind: (entry && (entry.kind || entry.type)) || type || 'symbol',
      ownerClass: (entry && entry.class) || '',
      ret: (entry && entry.ret) || '',
      file: (entry && entry.file) || '',
      line: (entry && entry.line) || 1,
      doc: (entry && entry.doc) || '',
      doc_url: (entry && entry.doc_url) || '',
      entry: entry
    };
  }

  function resolveMethodEntry(cleanToken, candidates, ownerClass, baseClass) {
    if (!Array.isArray(candidates) || candidates.length === 0) return null;
    const publicCands = candidates.filter(c => c.class && !c.class.startsWith('m_uvm_'));
    const pool = publicCands.length > 0 ? publicCands : candidates;

    function wrapCandidate(c) {
      return {
        isAmbiguous: false,
        name: cleanToken,
        type: c.kind || 'method',
        kind: c.kind || 'method',
        ownerClass: c.class || '',
        ret: c.ret || '',
        file: c.file || '',
        line: c.line || 1,
        doc: c.doc || '',
        doc_url: c.doc_url || '',
        entry: c
      };
    }

    if (ownerClass) {
      if (ownerClass === 'Global' || ownerClass === 'Globals') {
        const gMatch = pool.find(c => c.class === 'Global' || c.class === 'Globals')
          || candidates.find(c => c.class === 'Global' || c.class === 'Globals');
        if (gMatch) return wrapCandidate(gMatch);
      } else {
        const chain = getUvmAncestorChain(ownerClass);
        for (let i = 0; i < chain.length; i++) {
          const match = pool.find(c => c.class === chain[i]) || candidates.find(c => c.class === chain[i]);
          if (match) return wrapCandidate(match);
        }
      }
    }

    if (baseClass) {
      const chain = getUvmAncestorChain(baseClass);
      for (let i = 0; i < chain.length; i++) {
        const match = pool.find(c => c.class === chain[i]) || candidates.find(c => c.class === chain[i]);
        if (match) return wrapCandidate(match);
      }
    }

    if (pool.length === 1) {
      return wrapCandidate(pool[0]);
    }

    // Deduplicate by distinct doc target when every candidate points to the exact same anchored doc item
    const distinctDocUrls = new Set(pool.map(c => c.doc_url || (c.file + ':' + c.line)));
    if (distinctDocUrls.size === 1) {
      const onlyDocUrl = pool[0].doc_url || '';
      if (onlyDocUrl.includes('#doc-nav-')) {
        const best = pool.find(c => c.class === 'uvm_component' || c.class === 'uvm_object') || pool[0];
        return wrapCandidate(best);
      }
    }

    const sorted = pool.slice().sort((a, b) => {
      const ap = PRIORITY_DISAMBIG_CLASSES.has(a.class) ? 0 : 1;
      const bp = PRIORITY_DISAMBIG_CLASSES.has(b.class) ? 0 : 1;
      if (ap !== bp) return ap - bp;
      return String(a.class).localeCompare(String(b.class));
    });

    const primary = wrapCandidate(sorted[0]);
    return {
      isAmbiguous: true,
      name: cleanToken,
      type: primary.type,
      kind: primary.kind,
      candidates: sorted,
      primary: primary
    };
  }

  function lookupUvmSymbol(token, ownerClass, baseClass, symKind) {
    const cleanToken = String(token || '').trim().replace(/^`/, '');
    const syms = getUvmSymbols();
    if (!cleanToken || !syms) return null;

    const ownerIsKnownUvm = isKnownUvmOwnerClass(ownerClass, syms);
    const baseIsKnownUvm = isKnownUvmOwnerClass(baseClass, syms);
    // Reject explicitly non-UVM receivers (e.g. vif.reset(), my_queue.size())
    if (ownerClass && !ownerIsKnownUvm && !baseIsKnownUvm) {
      return null;
    }

    function canResolveMethod() {
      if (cleanToken === 'new' && !ownerIsKnownUvm && !baseIsKnownUvm) {
        return false;
      }
      if (SV_NATIVE_METHODS_JS.has(cleanToken) && !ownerIsKnownUvm && !baseIsKnownUvm) {
        return false;
      }
      return true;
    }

    if (symKind === 'method' && syms.methods && syms.methods[cleanToken]) {
      return canResolveMethod() ? resolveMethodEntry(cleanToken, syms.methods[cleanToken], ownerClass, baseClass) : null;
    }
    if (symKind === 'macro' && syms.macros && syms.macros[cleanToken]) {
      return formatSingleSymbol(cleanToken, 'macro', syms.macros[cleanToken]);
    }
    if (symKind === 'constant' && syms.constants && syms.constants[cleanToken]) {
      return formatSingleSymbol(cleanToken, 'constant', syms.constants[cleanToken]);
    }
    if (symKind === 'type' && syms.types && syms.types[cleanToken]) {
      return formatSingleSymbol(cleanToken, 'type', syms.types[cleanToken]);
    }
    if (symKind === 'var' && syms.vars && syms.vars[cleanToken]) {
      return formatSingleSymbol(cleanToken, 'variable', syms.vars[cleanToken]);
    }

    if (syms.classes && syms.classes[cleanToken]) {
      return formatSingleSymbol(cleanToken, 'class', syms.classes[cleanToken]);
    }
    if (syms.macros && syms.macros[cleanToken]) {
      return formatSingleSymbol(cleanToken, 'macro', syms.macros[cleanToken]);
    }
    if (syms.types && syms.types[cleanToken]) {
      return formatSingleSymbol(cleanToken, 'type', syms.types[cleanToken]);
    }
    if (syms.constants && syms.constants[cleanToken]) {
      return formatSingleSymbol(cleanToken, 'constant', syms.constants[cleanToken]);
    }
    if (ownerIsKnownUvm || baseIsKnownUvm) {
      const targetCls = ownerIsKnownUvm ? ownerClass : baseClass;
      const cf = resolveUvmClassField(targetCls, cleanToken, syms);
      if (cf) {
        return formatSingleSymbol(cleanToken, cf.kind || 'variable', cf);
      }
    }

    if (syms.vars && syms.vars[cleanToken]) {
      const vEntry = syms.vars[cleanToken];
      const isGlobalUvmVar = /^(?:uvm_|ovm_|\+UVM_|\+uvm_)/.test(cleanToken);
      if (isGlobalUvmVar) {
        return formatSingleSymbol(cleanToken, 'variable', vEntry);
      }
      if (ownerIsKnownUvm || baseIsKnownUvm) {
        const targetCls = ownerIsKnownUvm ? ownerClass : baseClass;
        const chain = getUvmAncestorChain(targetCls);
        if (!vEntry.class || chain.includes(vEntry.class)) {
          return formatSingleSymbol(cleanToken, 'variable', vEntry);
        }
      }
    }
    if (syms.methods && syms.methods[cleanToken]) {
      return canResolveMethod() ? resolveMethodEntry(cleanToken, syms.methods[cleanToken], ownerClass, baseClass) : null;
    }
    return null;
  }

  let activeDisambigPopover = null;

  function closeSymbolDisambigPopover() {
    if (activeDisambigPopover) {
      activeDisambigPopover.classList.remove('visible');
    }
  }

  function showSymbolDisambigPopover(anchorEl, resolved) {
    if (!anchorEl || !resolved || !resolved.candidates || !resolved.candidates.length) return;
    let popover = document.getElementById('sym-disambig-popover');
    if (!popover) {
      popover = document.createElement('div');
      popover.id = 'sym-disambig-popover';
      popover.className = 'sym-disambig-popover';
      popover.setAttribute('role', 'dialog');
      popover.setAttribute('aria-label', 'Choose UVM symbol class');
      document.body.appendChild(popover);

      document.addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') closeSymbolDisambigPopover();
      });
      document.addEventListener('mousedown', function (ev) {
        if (popover.classList.contains('visible') && !popover.contains(ev.target) && !ev.target.closest('.clickable-uvm-sym, .wildcard-src-trigger')) {
          closeSymbolDisambigPopover();
        }
      });
      window.addEventListener('scroll', function (ev) {
        if (popover.classList.contains('visible') && ev.target && popover.contains(ev.target)) return;
        closeSymbolDisambigPopover();
      }, { passive: true, capture: true });
    }
    activeDisambigPopover = popover;

    const kindLabel = resolved.kind || resolved.type || 'method';
    const itemsHtml = resolved.candidates.map((cand, idx) => {
      const clsName = cand.class || 'Global';
      const qualified = (clsName === 'Global' || clsName === 'Globals')
        ? resolved.name
        : `${clsName}::${resolved.name}`;
      const retHtml = cand.ret ? `<span class="sdp-ret">${escapeHtml(cand.ret)}</span>` : '';
      const fileHtml = cand.file ? `<span class="sdp-loc">${escapeHtml(cand.file)}:${cand.line || 1}</span>` : '';
      return `
        <div class="sdp-item" data-cand-idx="${idx}">
          <button type="button" class="sdp-doc-btn" title="Open documentation for ${escapeHtml(qualified)}">
            <span class="sdp-name">${escapeHtml(qualified)}</span>
            ${retHtml}
            ${fileHtml}
          </button>
          ${cand.file ? `<button type="button" class="sdp-src-btn" title="Open source at ${escapeHtml(cand.file)}:${cand.line || 1}">Src</button>` : ''}
        </div>
      `;
    }).join('');

    popover.innerHTML = `
      <div class="sdp-header">
        <div class="sdp-title-wrap">
          <span class="sdp-badge">${escapeHtml(kindLabel)}</span>
          <span class="sdp-title">${escapeHtml(resolved.name)}</span>
          <span class="sdp-count">${resolved.candidates.length} classes</span>
        </div>
        <button type="button" class="sdp-close" aria-label="Close">&times;</button>
      </div>
      <div class="sdp-list">${itemsHtml}</div>
    `;

    popover.querySelector('.sdp-close').addEventListener('click', closeSymbolDisambigPopover);
    popover.querySelectorAll('.sdp-item').forEach((rowEl) => {
      const idx = parseInt(rowEl.getAttribute('data-cand-idx'), 10);
      const cand = resolved.candidates[idx];
      if (!cand) return;
      const docBtn = rowEl.querySelector('.sdp-doc-btn');
      if (docBtn) {
        docBtn.addEventListener('click', function () {
          closeSymbolDisambigPopover();
          if (resolved.preferSource && cand.file) {
            dispatchOpenSource('src_view/' + cand.file + '.html#L' + (cand.line || 1));
          } else {
            dispatchOpenDoc(cand.doc_url || undefined, resolved.name, cand.class || '');
          }
        });
      }
      const srcBtn = rowEl.querySelector('.sdp-src-btn');
      if (srcBtn && cand.file) {
        srcBtn.addEventListener('click', function (ev) {
          ev.stopPropagation();
          closeSymbolDisambigPopover();
          dispatchOpenSource('src_view/' + cand.file + '.html#L' + (cand.line || 1));
        });
      }
    });

    popover.classList.add('visible');
    const aRect = anchorEl.getBoundingClientRect();
    const pRect = popover.getBoundingClientRect();
    const vw = window.innerWidth || document.documentElement.clientWidth;
    const vh = window.innerHeight || document.documentElement.clientHeight;

    let top = aRect.bottom + 6;
    if (top + pRect.height > vh - 12 && aRect.top - pRect.height - 6 >= 12) {
      top = aRect.top - pRect.height - 6;
    }
    top = Math.max(10, Math.min(top, vh - pRect.height - 10));

    let left = aRect.left;
    if (left + pRect.width > vw - 12) {
      left = Math.max(10, vw - pRect.width - 12);
    }
    popover.style.top = top + 'px';
    popover.style.left = Math.max(10, left) + 'px';
  }

  function initLinks() {
    // Intercept clicks on links pointing to source code, example studios, or UVM symbols
    document.addEventListener('click', function (e) {
      // 1. Clickable UVM Symbols (spans in Code Studio or <a> badges in headers)
      const symEl = e.target.closest('.clickable-uvm-sym');
      if (symEl) {
        if (e.ctrlKey || e.metaKey) return;
        e.preventDefault();
        const sym = symEl.getAttribute('data-sym') || symEl.textContent.trim();
        const customUrl = symEl.getAttribute('data-doc') || symEl.getAttribute('data-url');
        const owner = symEl.getAttribute('data-sym-owner') || '';
        const base = symEl.getAttribute('data-sym-base') || '';
        const symKind = symEl.getAttribute('data-sym-kind') || '';
        if (customUrl) {
          dispatchOpenDoc(customUrl, sym, owner);
          return;
        }
        const resolved = lookupUvmSymbol(sym, owner, base, symKind);
        if (resolved && resolved.isAmbiguous) {
          showSymbolDisambigPopover(symEl, resolved);
        } else if (resolved) {
          dispatchOpenDoc(resolved.doc_url || undefined, sym, resolved.ownerClass || owner);
        } else if (sym) {
          dispatchOpenDoc(undefined, sym, owner);
        }
        return;
      }

      const link = e.target.closest('a');
      if (!link || link.closest('#doc-toc-nav')) return;

      const href = link.getAttribute('href');
      if (!href || href === '#' || href.startsWith('javascript:')) return;

      // 1b. In-page hash links pointing to inherited items or collapsed zones
      if (href.startsWith('#') && href.length > 1) {
        const rawTarget = decodeURIComponent(href.replace(/^#/, ''));
        const inhMatch = findMatchingInheritedSection(rawTarget);
        let directTarget = null;
        try {
          directTarget = document.getElementById(rawTarget) || document.querySelector('[name="' + CSS.escape(rawTarget) + '"]');
        } catch (e) { }
        if (inhMatch || (directTarget && (directTarget.closest('.derived-classes-card.collapsed') || directTarget.closest('.hierarchy-subclasses-card.collapsed') || directTarget.closest('details:not([open])')))) {
          e.preventDefault();
          if (window.parent && window.parent !== window) {
            window.parent.postMessage({ type: 'syncDocAnchor', anchor: rawTarget }, '*');
          } else {
            try {
              history.pushState(null, '', '#' + rawTarget);
            } catch (err) { }
          }
          window.postMessage({ type: 'scrollToSection', anchor: rawTarget, id: rawTarget }, '*');
          return;
        }
      }

      // 2. Example Studio Callouts & Links
      if (link.classList.contains('example-callout-link') || href.includes('examples_view/')) {
        e.preventDefault();
        const exTarget = link.getAttribute('data-example-url') || link.getAttribute('href');
        const targetHref = new URL(exTarget, window.location.href).href;
        const backCtx = getCurrentBackContext();
        const fromTut = backCtx && backCtx.kind === 'tutorial' ? backCtx : null;
        if (window.parent && window.parent !== window) {
          window.parent.postMessage({ type: 'openExampleView', url: targetHref, fromTutorial: fromTut || undefined }, '*');
          return;
        }
        try {
          if (window.parent && window.parent.openExampleView) {
            window.parent.openExampleView(targetHref);
          }
        } catch (err) { }
        return;
      }

      // 2b. Tutorial Links
      const tutHrefAttr = link.getAttribute('data-tutorial-href');
      if (tutHrefAttr || link.classList.contains('tutorial-link') || href.includes('tutorial_view/')) {
        e.preventDefault();
        const relTut = tutHrefAttr || (href.match(/(tutorial_view\/.*)$/) ? href.match(/(tutorial_view\/.*)$/)[1] : '');
        if (relTut && window.parent && window.parent !== window) {
          window.parent.postMessage({ type: 'openTutorialView', url: relTut }, '*');
        } else {
          window.location.href = new URL(href, window.location.href).href;
        }
        return;
      }

      // 3. Source Code Links
      if (link.classList.contains('src-code-link') || href.includes('src_view/')) {
        if (link.classList.contains('uvm-src-link-disabled') || !link.hasAttribute('href') || link.closest('.uvm-ver-absent-ghost, .uvm-ver-hidden')) {
          e.preventDefault();
          e.stopPropagation();
          return;
        }
        if (link.classList.contains('wildcard-src-trigger') && !currentWildcardVariant) {
          e.preventDefault();
          e.stopPropagation();
          showWildcardDisambigPopover(link);
          return;
        }
        e.preventDefault();
        saveScrollAnchor();
        const targetHref = new URL(link.getAttribute('href'), window.location.href).href;
        if (window.parent && window.parent !== window) {
          dispatchOpenSource(targetHref);
        } else {
          window.location.href = targetHref;
        }
        return;
      }

      // 3b. Cross-doc links inside inherited blocks or explicit data-doc-href links
      const docHrefAttr = link.getAttribute('data-doc-href');
      if (docHrefAttr || (!link.classList.contains('doc-breadcrumb-link') && href.includes('docs_view/'))) {
        e.preventDefault();
        const relDoc = docHrefAttr || (href.match(/(docs_view\/.*)$/) ? href.match(/(docs_view\/.*)$/)[1] : '');
        if (relDoc && window.parent && window.parent !== window) {
          dispatchOpenDoc(relDoc);
        } else {
          window.location.href = new URL(href, window.location.href).href;
        }
        return;
      }

      const rnLinkBtn = e.target.closest('.uvm-badge-rn-link[data-rn-anchor]');
      if (rnLinkBtn && window.parent && window.parent !== window) {
        e.preventDefault();
        const rnAnc = rnLinkBtn.getAttribute('data-rn-anchor') || '';
        window.parent.postMessage({ type: 'openReleaseNotes', anchor: rnAnc }, '*');
        return;
      }

      const compareBtn = e.target.closest('[data-compare-from]');
      if (compareBtn) {
        e.preventDefault();
        const fromV = compareBtn.getAttribute('data-compare-from') || 'uvm-1.2';
        const toV = compareBtn.getAttribute('data-compare-to') || '2020-3.2';
        const q = compareBtn.getAttribute('data-compare-query') || '';
        if (window.parent && window.parent !== window) {
          window.parent.postMessage({ type: 'openCompareView', from: fromV, to: toV, query: q }, '*');
        } else {
          window.location.href = getSiteRootRel() + 'compare_versions.html?from=' + encodeURIComponent(fromV) + '&to=' + encodeURIComponent(toV) + (q ? '&q=' + encodeURIComponent(q) : '');
        }
        return;
      }

      // 4. Breadcrumb Navigation
      if (link.classList.contains('doc-breadcrumb-link')) {
        e.preventDefault();
        const rawHref = link.getAttribute('href') || '';
        if (rawHref.includes('#/tutorial')) {
          if (window.parent && window.parent !== window) {
            window.parent.postMessage({ type: 'switchSidebarTab', tab: 'tutorial' }, '*');
            return;
          }
        } else if (rawHref.includes('#/examples')) {
          if (window.parent && window.parent !== window) {
            window.parent.postMessage({ type: 'switchSidebarTab', tab: 'examples' }, '*');
            return;
          }
        }
        const docHref = link.getAttribute('data-doc-href') || 'docs_view/overviews/intro-txt.html';
        const cleanHashDoc = docHref.replace(/^docs_view\//, '');
        const fromCtx = getCurrentBackContext();
        if (window.parent && window.parent !== window) {
          if (fromCtx) {
            window.parent.postMessage({ type: 'openDocView', url: docHref, fromTutorial: fromCtx }, '*');
            return;
          }
          window.parent.postMessage({ type: 'openDocView', url: docHref }, '*');
          return;
        }
        window.top.location.href = link.getAttribute('href');
      }
    });

    // Auto-restore into main app if opened directly outside iframe
    try {
      if (window.self === window.top) {
        const isExample = window.location.pathname.includes('examples_view/');
        const isTutorial = window.location.pathname.includes('tutorial_view/');
        const isSrc = window.location.pathname.includes('src_view/');
        const match = window.location.pathname.match(/(?:docs_view|examples_view|tutorial_view|src_view)\/(.*)$/);
        if (match) {
          const relPath = match[1];
          const siteRoot = getSiteRootRel();
          const ver = getPageVersionId() || 'uvm-1.2';
          const verSeg = (!isExample && !isTutorial) ? `v/${encodeURIComponent(ver)}/` : '';
          const routePrefix = isExample ? '#/example/' : (isTutorial ? '#/tutorial/' : (isSrc ? `#/${verSeg}src/` : `#/${verSeg}doc/`));
          window.location.replace(siteRoot + 'index.html' + routePrefix + relPath + window.location.hash);
        }
      }
    } catch (e) { }

    // Notify parent when document/example/tutorial/source is loaded
    try {
      if (window.parent && window.parent !== window) {
        const isExample = window.location.pathname.includes('examples_view/');
        const isTutorial = window.location.pathname.includes('tutorial_view/');
        const isSrc = window.location.pathname.includes('src_view/');
        if (isExample) {
          const match = window.location.pathname.match(/(examples_view\/.*)$/);
          const exRel = match ? (match[1] + (window.location.hash || '')) : '';
          window.parent.postMessage({ type: 'exampleNavigated', url: exRel, title: document.title }, '*');
        } else if (isTutorial) {
          const match = window.location.pathname.match(/(tutorial_view\/.*)$/);
          const tutRel = match ? (match[1] + (window.location.hash || '')) : '';
          window.parent.postMessage({ type: 'tutorialNavigated', url: tutRel, title: document.title }, '*');
        } else if (isSrc) {
          const match = window.location.pathname.match(/(src_view\/.*)$/);
          const srcRel = match ? (match[1] + (window.location.hash || '')) : '';
          window.parent.postMessage({ type: 'srcNavigated', url: srcRel, title: document.title }, '*');
        } else {
          const match = window.location.pathname.match(/(docs_view\/.*)$/);
          const docRel = match ? (match[1] + (window.location.hash || '')) : '';
          window.parent.postMessage({ type: 'docNavigated', url: docRel, title: document.title }, '*');
        }
      }
    } catch (e) { }
  }

  // =========================================================================
  // Media Lightbox & Code Blocks
  // =========================================================================

  function serializeSvgToDataUrl(svgEl) {
    if (!svgEl) return '';
    const clone = svgEl.cloneNode(true);
    if (!clone.getAttribute('xmlns')) {
      clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    }
    const rect = svgEl.getBoundingClientRect();
    const curW = clone.getAttribute('width');
    const curH = clone.getAttribute('height');
    const wNum = (!curW || curW.includes('%')) ? Math.round(rect.width) : parseFloat(curW);
    const hNum = (!curH || curH.includes('%')) ? Math.round(rect.height) : parseFloat(curH);
    if ((!curW || curW.includes('%')) && rect.width > 0) {
      clone.setAttribute('width', String(wNum));
    }
    if ((!curH || curH.includes('%')) && rect.height > 0) {
      clone.setAttribute('height', String(hNum));
    }
    if (!clone.getAttribute('viewBox') && wNum > 0 && hNum > 0) {
      clone.setAttribute('viewBox', `0 0 ${wNum} ${hNum}`);
    }
    clone.style.maxWidth = 'none';
    const xml = new XMLSerializer().serializeToString(clone);
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(xml);
  }

  function initDiagramZoom() {
    document.addEventListener('click', function (e) {
      const zoomBtn = e.target.closest('.doc-img-zoom-btn, .tut-svg-zoom-btn');
      const img = e.target.closest('.doc-diagram-img');
      const svgEl = e.target.closest('.tut-mermaid-wrap svg, .doc-diagram-card svg');
      if (zoomBtn || img || svgEl) {
        e.preventDefault();
        e.stopPropagation();
        const card = (zoomBtn || img || svgEl).closest('.doc-diagram-card, .tut-mermaid-wrap');
        const targetImg = card ? card.querySelector('.doc-diagram-img') : img;
        const targetSvg = card ? card.querySelector('svg:not(.zoom-icon)') : svgEl;
        const isClassic = !card || card.classList.contains('is-classic-diagram') || !targetSvg;
        let fullSrc = '';
        let title = 'UVM Diagram';

        if (isClassic && targetImg && targetImg.src && !targetImg.hidden) {
          fullSrc = targetImg.src;
          const titleEl = card ? card.querySelector('.doc-diagram-caption-text, .doc-diagram-caption, .doc-diagram-label span') : null;
          title = titleEl ? titleEl.textContent.trim() : (targetImg.alt || 'UVM Diagram');
        } else if (targetSvg) {
          fullSrc = serializeSvgToDataUrl(targetSvg);
          const topic = targetSvg.closest('.CTopic');
          const headingEl = topic ? topic.querySelector('.CTitle') : null;
          title = (targetSvg.getAttribute('aria-label') || (headingEl ? headingEl.textContent.trim() : '') || 'Diagram');
        }

        if (fullSrc) {
          if (window.parent && window.parent !== window) {
            window.parent.postMessage({ type: 'openImageModal', src: fullSrc, title: title }, '*');
          } else {
            window.open(fullSrc, '_blank');
          }
        }
      }
    });

    window.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && window.parent && window.parent !== window) {
        window.parent.postMessage({ type: 'closeImageModal' }, '*');
      }
    });
  }

  function initDiagramModeToggle() {
    document.addEventListener('click', function (e) {
      const btn = e.target.closest('.doc-diagram-mode-btn');
      if (!btn) return;
      const card = btn.closest('.doc-diagram-card');
      if (!card) return;
      const mode = btn.dataset.diagramMode === 'classic' ? 'classic' : 'modern';
      const svgWrap = card.querySelector('.doc-diagram-svg-wrap');
      const legacyImg = card.querySelector('.doc-diagram-legacy-img');
      const isClassic = mode === 'classic';

      card.classList.toggle('is-classic-diagram', isClassic);
      if (svgWrap) svgWrap.hidden = isClassic;
      if (legacyImg) legacyImg.hidden = !isClassic;

      card.querySelectorAll('.doc-diagram-mode-btn').forEach(function (b) {
        const active = b.dataset.diagramMode === mode;
        b.classList.toggle('active', active);
        b.setAttribute('aria-pressed', active ? 'true' : 'false');
      });
    });
  }

  function initCodeBlocks() {
    const checkSvg = '<svg class="copy-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>';
    document.addEventListener('click', function (e) {
      const btn = e.target.closest('.code-copy-btn');
      if (!btn) return;
      const container = btn.closest('.code-block-container');
      if (!container) return;
      const codeEl = container.querySelector('code');
      if (!codeEl) return;
      const text = codeEl.innerText || codeEl.textContent;
      copyText(text).then(function () {
        const copyTextSpan = btn.querySelector('.copy-text');
        if (copyTextSpan) {
          const orig = copyTextSpan.textContent;
          btn.classList.add('copied');
          copyTextSpan.textContent = 'Copied!';
          setTimeout(function () {
            btn.classList.remove('copied');
            copyTextSpan.textContent = orig;
          }, 2000);
        } else {
          if (!btn.dataset.origHtml) btn.dataset.origHtml = btn.innerHTML;
          const origTitle = btn.getAttribute('title') || 'Copy code';
          btn.classList.add('copied');
          btn.innerHTML = checkSvg;
          btn.setAttribute('title', 'Copied!');
          setTimeout(function () {
            btn.classList.remove('copied');
            if (btn.dataset.origHtml) btn.innerHTML = btn.dataset.origHtml;
            btn.setAttribute('title', origTitle);
          }, 2000);
        }
      });
    });
  }

  // =========================================================================
  // Wildcard Variant Selector & Disambiguation (TLM1 uvm_*_port/export/imp)
  // =========================================================================

  let currentWildcardVariant = '';
  let wildcardManifest = null;

  function showWildcardDisambigPopover(anchorEl) {
    if (!wildcardManifest || !wildcardManifest.variants) return;
    const grp = anchorEl.getAttribute('data-wildcard-group') || '';
    const member = anchorEl.getAttribute('data-wildcard-member') || '';
    const list = grp
      ? wildcardManifest.variants.filter(v => v.group === grp)
      : wildcardManifest.variants;
    const candidates = (list.length ? list : wildcardManifest.variants).map(v => ({
      class: v.name,
      file: v.file,
      line: v.line,
      ret: v.params ? `#(${v.params})` : '',
      doc_url: `docs_view/${wildcardManifest.page}#${v.docTopic}`
    }));
    showSymbolDisambigPopover(anchorEl, {
      name: member ? `${wildcardManifest.pattern}::${member}` : wildcardManifest.pattern,
      kind: member ? 'method' : 'class',
      preferSource: true,
      candidates: candidates
    });
  }

  function replaceAllWildcardPatterns(text, variant, pattern) {
    if (!text || !variant) return text;
    const m = variant.name.match(/^uvm_(.+)_(port|export|imp)$/);
    if (!m) return text.split(pattern).join(variant.name);
    const stem = m[1];
    return text
      .split('uvm_*_port').join(`uvm_${stem}_port`)
      .split('uvm_*_export').join(`uvm_${stem}_export`)
      .split('uvm_*_imp').join(`uvm_${stem}_imp`);
  }

  function collectWildcardTextNodes(rootEl) {
    const nodes = [];
    if (!rootEl) return nodes;
    const walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT, null);
    let node;
    while ((node = walker.nextNode())) {
      if (node.parentElement && node.parentElement.closest('#wildcard-selector-bar, #wildcard-variant-select, script, style')) continue;
      if (node.__wildcardOrig !== undefined || (node.nodeValue && /uvm_\*_(?:port|export|imp)/.test(node.nodeValue))) {
        if (node.__wildcardOrig === undefined) {
          node.__wildcardOrig = node.nodeValue;
        }
        nodes.push(node);
      }
    }
    return nodes;
  }

  function applyWildcardVariant(variantName, savePref) {
    if (!wildcardManifest) return;
    const pattern = wildcardManifest.pattern;
    const variant = wildcardManifest.variants.find(v => v.name === variantName) || null;
    currentWildcardVariant = variant ? variant.name : '';

    const selectEl = document.getElementById('wildcard-variant-select');
    if (selectEl && selectEl.value !== currentWildcardVariant) {
      selectEl.value = currentWildcardVariant;
    }
    const pageSelectEl = document.getElementById('wildcard-page-variant-select');
    if (pageSelectEl && pageSelectEl.value !== currentWildcardVariant) {
      pageSelectEl.value = currentWildcardVariant;
    }

    const contentEl = document.getElementById('Content');
    const hiddenTopicIds = new Set();
    if (contentEl) {
      const classEls = Array.from(contentEl.querySelectorAll(':scope > .CClass'));
      classEls.forEach(cEl => {
        const shouldHide = Boolean(variant && variant.docTopic && cEl.id !== variant.docTopic);
        let cur = cEl;
        while (cur && (cur === cEl || !cur.classList.contains('CClass'))) {
          if (shouldHide) {
            cur.classList.add('wildcard-group-hidden');
            if (cur.id) hiddenTopicIds.add(cur.id);
            cur.querySelectorAll('[id]').forEach(desc => {
              if (desc.id) hiddenTopicIds.add(desc.id);
            });
          } else {
            cur.classList.remove('wildcard-group-hidden');
          }
          cur = cur.nextElementSibling;
        }
      });
    }

    const roots = [contentEl, document.getElementById('doc-toc-sidebar'), document.querySelector('.doc-breadcrumbs')];
    if (document.title && (window.__wildcardOrigDocTitle !== undefined || /uvm_\*_(?:port|export|imp)/.test(document.title))) {
      if (window.__wildcardOrigDocTitle === undefined) window.__wildcardOrigDocTitle = document.title;
      document.title = variant
        ? replaceAllWildcardPatterns(window.__wildcardOrigDocTitle, variant, pattern)
        : window.__wildcardOrigDocTitle;
    }
    roots.forEach(r => {
      collectWildcardTextNodes(r).forEach(node => {
        node.nodeValue = variant
          ? replaceAllWildcardPatterns(node.__wildcardOrig, variant, pattern)
          : node.__wildcardOrig;
      });
    });

    if (contentEl) {
      contentEl.querySelectorAll('.CBody > p').forEach(p => {
        if (p.classList.contains('wildcard-resolved-iface')) return;
        const txt = (p.textContent || '').toLowerCase();
        const nextEl = p.nextElementSibling;
        if (txt.includes('asterisk') && nextEl && nextEl.classList.contains('code-block-container')) {
          let resolvedEl = nextEl.nextElementSibling;
          if (!resolvedEl || !resolvedEl.classList.contains('wildcard-resolved-iface')) {
            resolvedEl = document.createElement('p');
            resolvedEl.className = 'wildcard-resolved-iface wildcard-group-hidden';
            nextEl.parentNode.insertBefore(resolvedEl, nextEl.nextSibling);
          }
          if (variant) {
            const m = variant.name.match(/^uvm_(.+)_(port|export|imp)$/);
            const stem = m ? m[1] : variant.name;
            p.classList.add('wildcard-group-hidden');
            nextEl.classList.add('wildcard-group-hidden');
            resolvedEl.innerHTML = `Interface type: <code>${escapeHtml(stem)}</code> (resolved for <code>${escapeHtml(variant.name)}</code>).`;
            resolvedEl.classList.remove('wildcard-group-hidden');
          } else {
            p.classList.remove('wildcard-group-hidden');
            nextEl.classList.remove('wildcard-group-hidden');
            resolvedEl.classList.add('wildcard-group-hidden');
          }
        }
      });
      contentEl.querySelectorAll('a[href*="uvm_*_"]:not(.wildcard-src-trigger)').forEach(a => {
        if (a.dataset.wildcardOrigHref === undefined) {
          a.dataset.wildcardOrigHref = a.getAttribute('href') || '';
        }
        if (variant) {
          const m = variant.name.match(/^uvm_(.+)_(port|export|imp)$/);
          const stem = m ? m[1] : '';
          a.setAttribute('href', stem
            ? a.dataset.wildcardOrigHref.replace(/uvm_\*_(port|export|imp)(?:#\([^)]*\))?/, `uvm_${stem}_$1`)
            : a.dataset.wildcardOrigHref);
        } else {
          a.setAttribute('href', a.dataset.wildcardOrigHref);
        }
      });
    }

    if (contentEl) {
      contentEl.querySelectorAll('.ContentsSummary tr.SSMethod').forEach(tr => {
        const link = tr.querySelector('a[data-target-id], a[href^="#"]');
        const tid = link ? (link.getAttribute('data-target-id') || '').replace(/^#/, '') : '';
        const targetEl = tid ? contentEl.querySelector(`[data-anchor="${CSS.escape(tid)}"]`) : null;
        if (variant && targetEl && targetEl.classList.contains('wildcard-group-hidden')) {
          tr.classList.add('wildcard-group-hidden');
        } else {
          tr.classList.remove('wildcard-group-hidden');
        }
      });
    }

    const tocSidebar = document.getElementById('doc-toc-sidebar');
    if (tocSidebar) {
      tocSidebar.querySelectorAll('.doc-toc-group-block, .doc-toc-item').forEach(el => {
        const link = el.querySelector(':scope > .doc-toc-link, :scope > .doc-toc-group-header > .doc-toc-link');
        const tid = link ? link.getAttribute('data-target-id') : '';
        if (tid && hiddenTopicIds.has(tid)) {
          el.classList.add('wildcard-group-hidden');
        } else {
          el.classList.remove('wildcard-group-hidden');
        }
      });
      tocSidebar.querySelectorAll('a.doc-toc-link[title]').forEach(a => {
        if (a.dataset.wildcardOrigTitle === undefined) {
          const t = a.getAttribute('title') || '';
          if (t.indexOf(pattern) !== -1) {
            a.dataset.wildcardOrigTitle = t;
          }
        }
        if (a.dataset.wildcardOrigTitle !== undefined) {
          a.setAttribute('title', variant
            ? replaceAllWildcardPatterns(a.dataset.wildcardOrigTitle, variant, pattern)
            : a.dataset.wildcardOrigTitle);
        }
      });
      const mobileCurr = document.getElementById('doc-toc-mobile-current');
      if (mobileCurr && mobileCurr.dataset.wildcardOrig) {
        mobileCurr.textContent = variant
          ? replaceAllWildcardPatterns(mobileCurr.dataset.wildcardOrig, variant, pattern)
          : mobileCurr.dataset.wildcardOrig;
      }
    }

    document.querySelectorAll('a.wildcard-src-trigger').forEach(link => {
      if (!link.dataset.origHref) {
        link.dataset.origHref = link.getAttribute('href') || '';
        link.dataset.origSrcLine = link.getAttribute('data-src-line') || '1';
      }
      if (variant) {
        const prefix = link.dataset.origHref.split('src_view/')[0] || '';
        link.setAttribute('href', `${prefix}src_view/${variant.file}.html#L${variant.line}`);
        link.setAttribute('data-src-line', String(variant.line));
        link.setAttribute('title', `Open ${variant.name} source at line ${variant.line}`);
      } else {
        link.setAttribute('href', link.dataset.origHref);
        link.setAttribute('data-src-line', link.dataset.origSrcLine);
        link.removeAttribute('title');
      }
    });

    const hintEl = document.getElementById('wildcard-hint');
    if (hintEl) {
      hintEl.textContent = variant
        ? `Showing ${variant.name} (${variant.file}:${variant.line}) — links open this class directly`
        : 'All variants shown — click any source link to choose implementation';
    }

    if (savePref) {
      try {
        const nextUrl = currentWildcardVariant
          ? '#' + encodeURIComponent(currentWildcardVariant)
          : window.location.pathname + window.location.search;
        if (window.history && window.history.replaceState) {
          window.history.replaceState(null, '', nextUrl);
        }
      } catch (e) { }
      if (window.parent && window.parent !== window) {
        try {
          window.parent.postMessage({
            type: 'wildcardVariantChanged',
            docRel: wildcardManifest.page,
            variant: currentWildcardVariant
          }, '*');
        } catch (e) { }
      }
    }
  }

  function resolveWildcardCopyAnchor(anchor, isPageLink) {
    if (!wildcardManifest || !currentWildcardVariant) {
      return isPageLink ? '' : anchor;
    }
    if (isPageLink) return currentWildcardVariant;
    if (anchor && anchor.indexOf(wildcardManifest.pattern) !== -1) {
      const escaped = wildcardManifest.pattern.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      return anchor.replace(new RegExp(escaped + '(?:#\\([^)]*\\))?'), currentWildcardVariant);
    }
    return anchor;
  }

  function resolveWildcardTarget(rawTarget) {
    if (!wildcardManifest || !wildcardManifest.variants || !rawTarget) return null;
    if (wildcardManifest.pattern && rawTarget.indexOf(wildcardManifest.pattern) === 0) {
      let resolvedId = 'doc-nav-main';
      try {
        const exactEl = document.querySelector(`[data-anchor="${CSS.escape(rawTarget)}"]`);
        if (exactEl && exactEl.id) {
          resolvedId = exactEl.id;
        } else {
          const wantReqRsp = rawTarget.indexOf('REQ') !== -1 && rawTarget.indexOf('RSP') !== -1;
          const matchVar = wildcardManifest.variants.find(item => wantReqRsp ? item.group === 'REQ_RSP' : item.group === 'T') || wildcardManifest.variants[0];
          if (matchVar && matchVar.docTopic) resolvedId = matchVar.docTopic;
        }
      } catch (e) { }
      return { variant: null, suffix: '', resolvedId: resolvedId };
    }
    const dotIdx = rawTarget.indexOf('.');
    const base = dotIdx !== -1 ? rawTarget.slice(0, dotIdx) : rawTarget;
    const suffix = dotIdx !== -1 ? rawTarget.slice(dotIdx + 1) : '';
    const v = wildcardManifest.variants.find(item => item.name === base);
    if (!v) return null;
    let resolvedId = v.docTopic || 'doc-nav-main';
    if (suffix) {
      let classAnchor = '';
      if (v.docTopic) {
        const topicEl = document.getElementById(v.docTopic);
        classAnchor = topicEl ? topicEl.getAttribute('data-anchor') : '';
      }
      let memberEl = null;
      if (classAnchor) {
        try {
          memberEl = document.querySelector(`[data-anchor="${CSS.escape(classAnchor + '.' + suffix)}"]`);
        } catch (e) { }
      }
      if (memberEl && memberEl.id) {
        resolvedId = memberEl.id;
      } else {
        resolvedId = (classAnchor || base) + '.' + suffix;
      }
    }
    return { variant: v, suffix: suffix, resolvedId: resolvedId };
  }

  function syncWildcardFromHash() {
    if (!wildcardManifest) return;
    const rawHash = decodeURIComponent((window.location.hash || '').replace(/^#/, ''));
    if (!rawHash) return;
    const wResolved = resolveWildcardTarget(rawHash);
    if (wResolved) {
      applyWildcardVariant(wResolved.variant ? wResolved.variant.name : '', false);
      if (wResolved.resolvedId) {
        window.postMessage({ type: 'scrollToSection', anchor: wResolved.resolvedId, id: wResolved.resolvedId }, '*');
      }
    }
  }

  function initWildcardVariantController() {
    const manifestEl = document.getElementById('uvm-wildcard-variants');
    const selectEl = document.getElementById('wildcard-variant-select');
    const pageSelectEl = document.getElementById('wildcard-page-variant-select');
    if (!manifestEl || (!selectEl && !pageSelectEl)) return;
    try {
      wildcardManifest = JSON.parse(manifestEl.textContent);
    } catch (e) {
      return;
    }

    if (selectEl) {
      selectEl.addEventListener('change', function () {
        applyWildcardVariant(selectEl.value, true);
      });
    }
    if (pageSelectEl) {
      pageSelectEl.addEventListener('change', function () {
        applyWildcardVariant(pageSelectEl.value, true);
      });
    }

    const rawHash = decodeURIComponent((window.location.hash || '').replace(/^#/, ''));
    const hashResolved = rawHash ? resolveWildcardTarget(rawHash) : null;
    if (hashResolved) {
      applyWildcardVariant(hashResolved.variant ? hashResolved.variant.name : '', false);
    } else {
      applyWildcardVariant('', false);
    }

    window.addEventListener('hashchange', syncWildcardFromHash);
  }

  // =========================================================================
  // Universal Initializer (Executes for any page type on DOMContentLoaded)
  // =========================================================================

  function updateVersionContextBanner(versionId, label) {
    const p = (window.location.pathname || '').replace(/\\/g, '/');
    const isShared = p.includes('examples_view/') || p.includes('tutorial_view/');
    if (!isShared) return;

    let banner = document.getElementById('version-context-banner');
    if (!versionId || versionId === 'uvm-1.2') {
      if (banner) banner.style.display = 'none';
      return;
    }

    if (!banner) {
      banner = document.createElement('div');
      banner.id = 'version-context-banner';
      banner.className = 'version-context-banner';
      const container = document.querySelector('.doc-page-container') || document.body;
      const anchor = container.querySelector('.doc-source-banner') || container.querySelector('.doc-breadcrumbs');
      if (anchor && anchor.nextSibling) {
        container.insertBefore(banner, anchor.nextSibling);
      } else {
        container.insertBefore(banner, container.firstChild);
      }
    }
    const safeLabel = escapeHtml(label || versionId);
    banner.style.display = 'flex';
    banner.innerHTML =
      `<svg class="version-context-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>` +
      `<span>Written for <strong>UVM 1.2</strong> &middot; Active standard: <strong>${safeLabel}</strong> &mdash; UVM symbol links resolve to <code>${escapeHtml(versionId)}</code> when available.</span>`;
  }

  function initVersionContextBanner() {
    registerMessageHandler(function (msg) {
      if (msg && msg.type === 'versionChanged') {
        updateVersionContextBanner(msg.versionId, msg.label);
      }
    });
    try {
      if (window.parent && window.parent !== window && window.parent.__UVM_ACTIVE_VERSION__) {
        const av = window.parent.__UVM_ACTIVE_VERSION__;
        updateVersionContextBanner(av.id, av.label);
      }
    } catch (e) { }
  }

  let currentStudioController = null;
  let badgeTooltipsBound = false;

  function initBadgeTooltips() {
    if (badgeTooltipsBound) return;
    badgeTooltipsBound = true;

    const BADGE_SELECTOR = [
      '.badge-ieee[title]',
      '.badge-ieee[data-badge-tip]',
      '.badge-accellera[title]',
      '.badge-accellera[data-badge-tip]',
      '.badge-contrib[title]',
      '.badge-contrib[data-badge-tip]',
      '.badge-compat[title]',
      '.badge-compat[data-badge-tip]',
      '.uvm-ver-badge-inline[title]',
      '.uvm-ver-badge-inline[data-badge-tip]',
      '.uvm-ver-ghost-pill[title]',
      '.uvm-ver-ghost-pill[data-badge-tip]',
      '.badge-internal[title]',
      '.badge-internal[data-badge-tip]',
      '.badge-override[title]',
      '.badge-override[data-badge-tip]',
      '.badge-subclass[title]',
      '.badge-subclass[data-badge-tip]',
      '.badge-deviation[title]',
      '.badge-deviation[data-badge-tip]',
      '.mig-badge-removed[title]',
      '.mig-badge-removed[data-badge-tip]'
    ].join(', ');

    let popoverEl = null;
    let activeBadge = null;
    let dismissTimer = null;

    function promoteBadgeAttrs(badge) {
      if (!badge) return '';
      if (badge.hasAttribute('title')) {
        const t = badge.getAttribute('title') || '';
        if (t && !badge.getAttribute('data-badge-tip')) {
          badge.setAttribute('data-badge-tip', t);
        }
        badge.removeAttribute('title');
      }
      const tip = badge.getAttribute('data-badge-tip') || '';
      if (tip) {
        if (!badge.hasAttribute('role')) badge.setAttribute('role', 'button');
        if (!badge.hasAttribute('tabindex')) badge.setAttribute('tabindex', '0');
        if (!badge.hasAttribute('aria-label')) {
          badge.setAttribute('aria-label', (badge.textContent || '').trim() + ': ' + tip);
        }
      }
      return tip;
    }

    function hidePopover() {
      if (dismissTimer) {
        clearTimeout(dismissTimer);
        dismissTimer = null;
      }
      if (popoverEl) {
        popoverEl.classList.remove('is-visible');
      }
      if (activeBadge) {
        activeBadge.removeAttribute('aria-expanded');
        activeBadge = null;
      }
    }

    function scheduleDismiss() {
      if (dismissTimer) clearTimeout(dismissTimer);
      if (popoverEl && popoverEl.classList.contains('is-expanded')) return;
      dismissTimer = setTimeout(hidePopover, 4500);
    }

    function positionPopover(badge) {
      if (!popoverEl || !badge) return;
      popoverEl.classList.remove('is-below');
      popoverEl.style.left = '0px';
      popoverEl.style.top = '0px';

      const rect = badge.getBoundingClientRect();
      const popRect = popoverEl.getBoundingClientRect();
      const margin = 8;
      let left = rect.left + (rect.width / 2) - (popRect.width / 2);
      left = Math.max(margin, Math.min(left, window.innerWidth - popRect.width - margin));

      let top = rect.top - popRect.height - 8;
      if (top < margin) {
        top = rect.bottom + 8;
        popoverEl.classList.add('is-below');
      }

      popoverEl.style.left = Math.round(left) + 'px';
      popoverEl.style.top = Math.round(top) + 'px';
    }

    function showPopover(badge) {
      const tip = promoteBadgeAttrs(badge);
      if (!tip) return;
      if (activeBadge === badge && popoverEl && popoverEl.classList.contains('is-visible')) {
        hidePopover();
        return;
      }

      if (!popoverEl) {
        popoverEl = document.createElement('div');
        popoverEl.className = 'uvm-badge-popover';
        popoverEl.setAttribute('role', 'status');
        popoverEl.setAttribute('aria-live', 'polite');
        popoverEl.addEventListener('mouseenter', function () {
          if (dismissTimer) {
            clearTimeout(dismissTimer);
            dismissTimer = null;
          }
        });
        popoverEl.addEventListener('mouseleave', scheduleDismiss);
        popoverEl.addEventListener('click', function (ev) {
          ev.stopPropagation();
        });
        document.body.appendChild(popoverEl);
      }

      const label = (badge.textContent || '').trim();
      const fullHtml = badge.getAttribute('data-badge-full-html') || '';
      const rnAnchor = badge.getAttribute('data-badge-rn-anchor') || '';
      const rnVer = badge.getAttribute('data-badge-rn-ver') || document.documentElement.getAttribute('data-active-version') || '';
      const siteRoot = document.documentElement.getAttribute('data-site-root') || document.documentElement.getAttribute('data-version-root') || '../../';

      let actionsHtml = '';
      if (fullHtml || rnAnchor) {
        actionsHtml += '<div class="uvm-badge-popover-actions">';
        if (fullHtml) {
          actionsHtml += '<button type="button" class="uvm-badge-expand-btn">Read more</button>';
        }
        if (rnAnchor) {
          const inSpa = (window.parent && window.parent !== window);
          const isHttp = (window.location.protocol === 'http:' || window.location.protocol === 'https:');
          const spaBase = isHttp ? siteRoot : (siteRoot + 'index.html');
          const rnHref = (inSpa && rnVer)
            ? (spaBase + '#/v/' + encodeURIComponent(rnVer) + '/release-notes#' + rnAnchor)
            : (inSpa ? (spaBase + '#/v/uvm-1.2/release-notes#' + rnAnchor) : (siteRoot + 'release_notes.html#' + rnAnchor));
          actionsHtml += '<a href="' + escapeHtml(rnHref) + '" class="uvm-badge-rn-link" data-rn-anchor="' + escapeHtml(rnAnchor) + '">View in Release Notes &rarr;</a>';
        }
        actionsHtml += '</div>';
      }

      popoverEl.classList.remove('is-expanded');
      popoverEl.innerHTML =
        '<div class="uvm-badge-popover-title">' + escapeHtml(label) + '</div>' +
        '<div class="uvm-badge-popover-body">' + escapeHtml(tip) + '</div>' +
        actionsHtml;

      const expandBtn = popoverEl.querySelector('.uvm-badge-expand-btn');
      const bodyEl = popoverEl.querySelector('.uvm-badge-popover-body');
      if (expandBtn && bodyEl && fullHtml) {
        expandBtn.addEventListener('click', function (ev) {
          ev.preventDefault();
          ev.stopPropagation();
          const nowExpanded = !popoverEl.classList.contains('is-expanded');
          popoverEl.classList.toggle('is-expanded', nowExpanded);
          if (nowExpanded) {
            if (dismissTimer) {
              clearTimeout(dismissTimer);
              dismissTimer = null;
            }
            bodyEl.innerHTML = fullHtml;
            expandBtn.textContent = 'Show less';
          } else {
            bodyEl.textContent = tip;
            expandBtn.textContent = 'Read more';
            scheduleDismiss();
          }
          positionPopover(badge);
        });
      }

      const rnLink = popoverEl.querySelector('.uvm-badge-rn-link');
      if (rnLink && rnAnchor) {
        rnLink.addEventListener('click', function (ev) {
          if (window.parent && window.parent !== window) {
            ev.preventDefault();
            ev.stopPropagation();
            hidePopover();
            try {
              window.parent.postMessage({ type: 'openReleaseNotes', anchor: rnAnchor }, '*');
            } catch (e) { }
          }
        });
      }

      popoverEl.classList.add('is-visible');
      positionPopover(badge);

      if (activeBadge && activeBadge !== badge) {
        activeBadge.removeAttribute('aria-expanded');
      }
      activeBadge = badge;
      activeBadge.setAttribute('aria-expanded', 'true');
      scheduleDismiss();
    }

    document.addEventListener('mouseover', function (e) {
      const b = e.target && e.target.closest ? e.target.closest(BADGE_SELECTOR) : null;
      if (b) promoteBadgeAttrs(b);
    }, true);

    document.addEventListener('focusin', function (e) {
      const b = e.target && e.target.closest ? e.target.closest(BADGE_SELECTOR) : null;
      if (b) promoteBadgeAttrs(b);
    }, true);

    document.addEventListener('click', function (e) {
      const b = e.target && e.target.closest ? e.target.closest(BADGE_SELECTOR) : null;
      if (b) {
        e.preventDefault();
        e.stopPropagation();
        showPopover(b);
        return;
      }
      if (activeBadge) hidePopover();
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && activeBadge) {
        hidePopover();
        return;
      }
      if (e.key === 'Enter' || e.key === ' ') {
        const b = e.target && e.target.closest ? e.target.closest(BADGE_SELECTOR) : null;
        if (b) {
          e.preventDefault();
          showPopover(b);
        }
      }
    });

    window.addEventListener('scroll', function (ev) {
      if (activeBadge && !(popoverEl && popoverEl.contains(ev.target))) {
        hidePopover();
      }
    }, { passive: true, capture: true });
  }

  function initAll() {
    initTheme();
    initLinks();
    initBreadcrumbs();
    initVersionContextBanner();

    if (document.getElementById('doc-toc-sidebar')) {
      initTOC();
    }
    initWildcardVariantController();

    const studio = initCodeStudio();
    currentStudioController = studio;

    // Yield to browser paint/input before initializing secondary interactive enhancements (reduces TBT/INP)
    setTimeout(function () {
      initCodeBlocks();
      initDiagramZoom();
      initDiagramModeToggle();
      initScrollAnchor();
      initBadgeTooltips();
      if (document.querySelector('.CTitle, .STitle, .IHeading')) {
        initHeadingAnchors();
      }
    }, 0);

    // Source Notes File Badge click -> switch file in Code Studio
    const notesBadge = document.querySelector('.notes-file-badge');
    if (notesBadge && studio) {
      notesBadge.addEventListener('click', function () {
        const targetFile = notesBadge.getAttribute('data-file');
        if (targetFile) {
          studio.switchFile(targetFile);
          const studioEl = document.getElementById('doc-nav-studio') ||
            document.getElementById('doc-nav-code') ||
            document.querySelector('.studio-section') ||
            document.querySelector('.code-studio-section');
          if (studioEl) {
            studioEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }
        }
      });
    }

    // Immediate check for hash navigation to retracted zones or anchors on load
    try {
      const curHash = (window.location.hash || '').replace(/^#/, '');
      if (curHash) {
        const decHash = decodeURIComponent(curHash);
        const inhMatch = findMatchingInheritedSection(decHash);
        if (inhMatch && typeof inhMatch._ensureExpandedAndRendered === 'function') {
          inhMatch._ensureExpandedAndRendered(function () {
            window.postMessage({ type: 'scrollToSection', anchor: decHash, id: decHash }, '*');
          });
        } else {
          let directTarget = null;
          try {
            directTarget = document.getElementById(decHash) || document.querySelector('[name="' + CSS.escape(decHash) + '"]');
          } catch (e) { }
          if (directTarget) {
            expandAllRetractedAncestors(directTarget);
          }
        }
      }
    } catch (e) { }
  }

  if (document.readyState === 'loading' || (document.currentScript && document.currentScript.defer)) {
    document.addEventListener('DOMContentLoaded', initAll);
  } else {
    initAll();
  }

  return {
    clipboard: { copyText: copyText, bindCopyFeedback: bindCopyFeedback },
    copyText: copyText,
    bindCopyFeedback: bindCopyFeedback,
    registerMessageHandler: registerMessageHandler,
    dispatchOpenDoc: dispatchOpenDoc,
    dispatchOpenSource: dispatchOpenSource,
    sendScrollAck: sendScrollAck,
    getPageVersionId: getPageVersionId,
    isHoverableToken: isHoverableToken,
    lookupUvmSymbol: lookupUvmSymbol,
    resolveUvmClassField: resolveUvmClassField,
    showSymbolDisambigPopover: showSymbolDisambigPopover,
    escapeHtml: escapeHtml,
    getUvmSymbols: getUvmSymbols,
    ensureUvmSymbolsLoaded: ensureUvmSymbolsLoaded,
    initTheme: initTheme,
    initTOC: initTOC,
    initHeadingAnchors: initHeadingAnchors,
    initCodeStudio: initCodeStudio,
    getStudioController: function () {
      if (!currentStudioController) {
        currentStudioController = initCodeStudio();
      }
      return currentStudioController;
    },
    initLinks: initLinks,
    initScrollAnchor: initScrollAnchor,
    saveScrollAnchor: saveScrollAnchor,
    restoreScrollAnchor: restoreScrollAnchor,
    expandAllRetractedAncestors: expandAllRetractedAncestors,
    findMatchingInheritedSection: findMatchingInheritedSection,
    retryPendingSectionScroll: retryPendingSectionScroll,
    initAll: initAll
  };
})();

