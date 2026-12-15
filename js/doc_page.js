/**
 * UVM 1.2 Documentation Page Controller
 * Powered by Universal Page Controller (js/page_common.js).
 *
 * Handles documentation-specific capabilities:
 * - Derived Classes & Component Hierarchy Cards (initDerivedClasses)
 * - Inherited Methods & Elements Explorer with file:// JSONP bundles (initInheritedMethodsExplorer)
 */
(function initDocPage(global) {
  'use strict';

  const PC = global.PageCommon;
  if (!PC) {
    console.warn('PageCommon must be loaded before doc_page.js');
    return;
  }

  const escapeHtml = PC.escapeHtml;
  const getUvmSymbols = PC.getUvmSymbols;
  const ensureUvmSymbolsLoaded = PC.ensureUvmSymbolsLoaded;
  const expandAllRetractedAncestors = PC.expandAllRetractedAncestors;
  const findMatchingInheritedSection = PC.findMatchingInheritedSection;

  // =========================================================================
  // Derived Classes & Component Hierarchy Cards
  // =========================================================================

  function initDerivedClasses() {
    document.addEventListener('click', function (e) {
      const header = e.target.closest('.derived-classes-header');
      if (header) {
        const card = header.closest('.derived-classes-card, .hierarchy-subclasses-card');
        if (card) card.classList.toggle('collapsed');
      }
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' || e.key === ' ') {
        const header = e.target.closest('.derived-classes-header');
        if (header) {
          e.preventDefault();
          const card = header.closest('.derived-classes-card, .hierarchy-subclasses-card');
          if (card) card.classList.toggle('collapsed');
        }
      }
    });

    // Handle click on derived-class-pill for exact in-page or cross-page jump
    document.addEventListener('click', function (e) {
      const pill = e.target.closest('.derived-class-pill, .hierarchy-flow-node.parent');
      if (!pill) return;
      const href = pill.getAttribute('href');
      if (!href || pill.classList.contains('src-code-link')) return;

      try {
        const targetUrl = new URL(href, window.location.href);
        const isSamePage = targetUrl.pathname === window.location.pathname;
        const hash = targetUrl.hash;

        if (isSamePage && hash) {
          e.preventDefault();
          const raw = decodeURIComponent(hash.replace(/^#/, ''));
          if (window.parent && window.parent !== window) {
            window.parent.postMessage({ type: 'syncDocAnchor', anchor: raw }, '*');
          } else {
            history.pushState(null, '', hash);
          }
          window.postMessage({ type: 'scrollToSection', anchor: raw, id: raw }, '*');
          return;
        }

        if (window.parent && window.parent !== window) {
          e.preventDefault();
          const match = targetUrl.pathname.match(/(docs_view\/.*)$/);
          if (match) {
            const fullDocRel = match[1] + hash;
            window.parent.postMessage({ type: 'openDocView', url: fullDocRel }, '*');
            return;
          }
        }
      } catch (err) { }
    });

    try {
      const curHash = (window.location.hash || '').replace(/^#/, '');
      if (curHash) {
        const decHash = decodeURIComponent(curHash);
        const directTarget = document.getElementById(decHash) || document.querySelector('[name="' + CSS.escape(decHash) + '"]');
        if (directTarget) {
          expandAllRetractedAncestors(directTarget);
        }
      }
    } catch (e) { }
  }

  // =========================================================================
  // Inherited Methods & Elements Explorer + Dynamic Multi-Version Overlay
  // =========================================================================

  const DOC_TOPIC_CACHE = Object.create(null);
  const DOC_TOPIC_WAITERS = Object.create(null);

  const FALLBACK_VERSION_BITS = {
    'uvm-1.2': 1,
    '2017-0.9': 2,
    '2017-1.0': 4,
    '2017-1.1': 8,
    '2020-1.0': 16,
    '2020-1.1': 32,
    '2020-2.0': 64,
    '2020-3.0': 128,
    '2020-3.1': 256,
    '2020-3.2': 512
  };

  let activeOverlayVer = 'uvm-1.2';
  let activeShowOtherVersions = false;

  function resolveInitialOverlayState() {
    let ver = 'uvm-1.2';
    try {
      if (window.parent && window.parent !== window && window.parent.__UVM_ACTIVE_VERSION__ && window.parent.__UVM_ACTIVE_VERSION__.id) {
        ver = window.parent.__UVM_ACTIVE_VERSION__.id;
      } else {
        const qv = new URLSearchParams(window.location.search || '').get('v');
        ver = qv || localStorage.getItem('uvm_active_version') || 'uvm-1.2';
      }
    } catch (e) {
      try { ver = localStorage.getItem('uvm_active_version') || 'uvm-1.2'; } catch (e2) { }
    }
    let showOther = false;
    try {
      showOther = localStorage.getItem('uvm_show_other_versions') === 'true';
    } catch (e) { }
    activeOverlayVer = ver;
    activeShowOtherVersions = showOther;
  }

  function getVersionBit(verId) {
    const syms = getUvmSymbols();
    if (syms && syms.versionBits && typeof syms.versionBits[verId] === 'number') {
      return syms.versionBits[verId];
    }
    try {
      if (window.parent && window.parent !== window && window.parent.UVM_VERSIONS_MANIFEST) {
        const list = window.parent.UVM_VERSIONS_MANIFEST.versions || [];
        const match = list.find(function (v) { return v.id === verId; });
        if (match && typeof match.bit === 'number') return match.bit;
      }
    } catch (e) { }
    return FALLBACK_VERSION_BITS[verId] || 1;
  }

  function rewriteSrcAnchorForVersion(aEl, verId, rootRel) {
    if (!aEl) return;
    if (typeof aEl._uvmOrigTitle === 'undefined' && aEl.hasAttribute('title')) {
      aEl._uvmOrigTitle = aEl.getAttribute('title');
    }
    const absentHost = aEl.closest('.uvm-ver-absent-ghost, .uvm-ver-hidden');
    if (absentHost) {
      if (typeof aEl._uvmSavedHref === 'undefined') {
        aEl._uvmSavedHref = aEl.getAttribute('href') || '';
        aEl._uvmSavedDataSrcUrl = aEl.getAttribute('data-src-url') || '';
      }
      aEl.removeAttribute('href');
      aEl.removeAttribute('data-src-url');
      aEl.classList.add('uvm-src-link-disabled');
      aEl.setAttribute('aria-disabled', 'true');
      aEl.setAttribute('title', 'Not present in ' + verId);
      return;
    }

    aEl.classList.remove('uvm-src-link-disabled');
    aEl.removeAttribute('aria-disabled');

    let targetRel = null;
    let rawMap = aEl.getAttribute('data-uvm-src-map');
    if (!rawMap && aEl.closest) {
      const host = aEl.closest('[data-uvm-src-map]');
      if (host) rawMap = host.getAttribute('data-uvm-src-map');
    }
    if (rawMap) {
      try {
        const parsed = JSON.parse(rawMap);
        if (parsed && parsed[verId]) {
          targetRel = parsed[verId];
        }
      } catch (e) { }
    }
    if (!targetRel) {
      const f = aEl.getAttribute('data-src-file');
      const l = aEl.getAttribute('data-src-line');
      if (f) {
        targetRel = f + '.html' + (l ? '#L' + l : '');
      } else {
        const cur = aEl.getAttribute('data-src-url') || aEl.getAttribute('href') || aEl._uvmSavedDataSrcUrl || aEl._uvmSavedHref || '';
        const m = cur.match(/src_view\/(.*)$/);
        if (m) targetRel = m[1];
      }
    }
    if (!targetRel) {
      if (aEl._uvmSavedHref) {
        aEl.setAttribute('href', aEl._uvmSavedHref);
      }
      return;
    }
    const verFolder = verId || 'uvm-1.2';
    const prefix = 'versions/' + verFolder + '/src_view/';
    const finalHref = rootRel + prefix + targetRel;
    aEl.setAttribute('href', finalHref);
    if (aEl.hasAttribute('data-src-url') || aEl._uvmSavedDataSrcUrl || aEl.classList.contains('banner-file-link')) {
      aEl.setAttribute('data-src-url', finalHref);
    }
    const lineMatch = targetRel.match(/#L(\d+)$/);
    if (lineMatch) {
      if (aEl.hasAttribute('data-src-line')) {
        aEl.setAttribute('data-src-line', lineMatch[1]);
      }
      if (aEl.classList.contains('banner-file-link') || (aEl._uvmOrigTitle && aEl._uvmOrigTitle.indexOf('Open source code at line') === 0)) {
        aEl.setAttribute('title', 'Open source code at line ' + lineMatch[1]);
      } else if (aEl._uvmOrigTitle) {
        aEl.setAttribute('title', aEl._uvmOrigTitle);
      } else {
        aEl.removeAttribute('title');
      }
    } else if (aEl._uvmOrigTitle) {
      aEl.setAttribute('title', aEl._uvmOrigTitle);
    } else {
      aEl.removeAttribute('title');
    }
  }

  const DEPRECATED_ICON_SVG = '<svg class="uvm-dep-icon" width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>';

  function buildExtensionBadgeHtml(st, cl, customTitle, extraClass) {
    const clsSuffix = extraClass ? (' ' + extraClass) : '';
    if (st === 'ieee' || cl) {
      const ieeeLabel = cl || 'IEEE 1800.2';
      const tip = customTitle || ('Normative API defined in ' + ieeeLabel);
      return '<span class="badge-ieee' + clsSuffix + '" title="' + escapeHtml(tip) + '">' + escapeHtml(ieeeLabel) + '</span>';
    }
    if (st === 'accellera') {
      const tip = customTitle || 'Accellera extension: reference-implementation helper or debug utility (not part of the normative IEEE 1800.2 LRM)';
      return '<span class="badge-accellera' + clsSuffix + '" title="' + escapeHtml(tip) + '">@uvm-accellera</span>';
    }
    if (st === 'contrib') {
      const tip = customTitle || 'Contributed extension proposed for a future IEEE 1800.2 revision (not yet normative)';
      return '<span class="badge-contrib' + clsSuffix + '" title="' + escapeHtml(tip) + '">@uvm-contrib</span>';
    }
    if (st === 'compat') {
      const tip = customTitle || 'Backward-compatibility adapter for migrating from earlier UVM versions';
      return '<span class="badge-compat' + clsSuffix + '" title="' + escapeHtml(tip) + '">@uvm-compat</span>';
    }
    return '';
  }

  function findFallbackExtensionStatus(rawIeee) {
    if (!rawIeee) return null;
    try {
      const ieeeObj = JSON.parse(rawIeee);
      if (!ieeeObj || typeof ieeeObj !== 'object') return null;
      const priority = ['compat', 'accellera', 'contrib'];
      for (let p = 0; p < priority.length; p++) {
        const targetSt = priority[p];
        const vers = Object.keys(ieeeObj);
        for (let i = 0; i < vers.length; i++) {
          const pair = ieeeObj[vers[i]];
          if (Array.isArray(pair) && pair[0] === targetSt) {
            return { st: targetSt, ver: vers[i] };
          }
        }
      }
    } catch (e) { }
    return null;
  }

  function buildDeviationBadgeHtml(devs, verId, extraClass) {
    if (!Array.isArray(devs) || !devs.length) return '';
    const mantisList = devs.map(function (d) { return d.m ? ('Mantis #' + d.m) : ''; }).filter(Boolean);
    const label = mantisList.length === 1 ? ('IEEE Deviation (' + mantisList[0] + ')') : 'IEEE Deviation';
    const tipParts = devs.map(function (d) {
      const head = (d.c ? ('IEEE §' + d.c + ': ') : '') + (d.m ? ('[Mantis #' + d.m + '] ') : '');
      return head + (d.s || '');
    });
    const fullHtmlParts = devs.map(function (d) {
      const meta = [];
      if (d.c) meta.push('<span class="badge-ieee">IEEE §' + escapeHtml(d.c) + '</span>');
      if (d.m && d.u) {
        meta.push('<a class="rn-mantis-link" href="' + escapeHtml(d.u) + '" target="_blank" rel="noopener noreferrer">Mantis #' + escapeHtml(d.m) + '</a>');
      } else if (d.m) {
        meta.push('<span class="rn-mantis-link">Mantis #' + escapeHtml(d.m) + '</span>');
      }
      const metaRow = meta.length ? ('<div class="uvm-badge-popover-meta">' + meta.join(' ') + '</div>') : '';
      return metaRow + (d.h || ('<p>' + escapeHtml(d.s || '') + '</p>'));
    });
    const verSlug = verId.replace(/[^a-zA-Z0-9_-]/g, '-');
    const devNum = devs[0] && devs[0].n ? devs[0].n : 1;
    const rnAnchor = 'ver-' + verSlug + '-dev-' + devNum;
    const clsSuffix = extraClass ? (' ' + extraClass) : '';
    return '<span class="badge-deviation' + clsSuffix + '" data-badge-tip="' + escapeHtml(tipParts.join(' | ')) + '"' +
      ' data-badge-full-html="' + escapeHtml(fullHtmlParts.join('<hr class="uvm-badge-popover-sep">')) + '"' +
      ' data-badge-rn-ver="' + escapeHtml(verId) + '"' +
      ' data-badge-rn-anchor="' + escapeHtml(rnAnchor) + '">' +
      escapeHtml(label) + '</span>';
  }

  function formatInlineBadgesForTopic(topicEl, verId, isPresent, activeBit) {
    const ctopic = topicEl.querySelector(':scope > .CTopic') || topicEl;
    const titleEl = ctopic.querySelector(':scope > .CTitle, :scope > h1.CTitle, :scope > h2.CTitle, :scope > h3.CTitle');
    if (!titleEl) return;

    let metaBar = ctopic.querySelector(':scope > .method-meta-bar');
    let slot = metaBar ? metaBar.querySelector(':scope > .uvm-ver-badges-slot') : null;

    const badges = [];
    if (!isPresent) {
      const rem = topicEl.getAttribute('data-uvm-removed') || (topicEl.getAttribute('data-uvm-cls-removed') || '');
      const since = topicEl.getAttribute('data-uvm-since') || (topicEl.getAttribute('data-uvm-cls-since') || '');
      const rawIeee = topicEl.getAttribute('data-uvm-ieee-map') || '';
      const extFallback = findFallbackExtensionStatus(rawIeee);
      if (since) {
        badges.push('<span class="uvm-ver-ghost-pill is-added" title="Not present in UVM ' + escapeHtml(verId) + ': introduced in UVM ' + escapeHtml(since) + '">Added in ' + escapeHtml(since) + '</span>');
      }
      if (rem && (getVersionBit(rem) <= activeBit || verId !== 'uvm-1.2')) {
        let remTip = 'Not present in UVM ' + verId + ': removed in UVM ' + rem;
        if (extFallback && extFallback.st === 'compat') {
          remTip += ' (reintroduced as @uvm-compat in UVM ' + extFallback.ver + '+)';
        }
        badges.push('<span class="uvm-ver-ghost-pill" title="' + escapeHtml(remTip) + '">' + DEPRECATED_ICON_SVG + 'Removed in ' + escapeHtml(rem) + '</span>');
      }
      if (!badges.length) {
        badges.push('<span class="uvm-ver-ghost-pill" title="Not present in UVM ' + escapeHtml(verId) + '">Not in ' + escapeHtml(verId) + '</span>');
      }
      if (extFallback) {
        const extBadge = buildExtensionBadgeHtml(
          extFallback.st,
          '',
          'Available as @uvm-' + extFallback.st + ' in UVM ' + extFallback.ver + '+',
          ''
        );
        if (extBadge) badges.push(extBadge);
      }
    } else {
      if (verId !== 'uvm-1.2') {
        const since = topicEl.getAttribute('data-uvm-since');
        if (since === verId) {
          badges.push('<span class="uvm-ver-badge-inline is-added" title="Newly introduced in UVM ' + escapeHtml(verId) + '">Added in ' + escapeHtml(verId) + '</span>');
        } else if (since) {
          badges.push('<span class="uvm-ver-badge-inline is-added" title="Available since UVM ' + escapeHtml(since) + '">Since ' + escapeHtml(since) + '</span>');
        }
      }
      const rem = topicEl.getAttribute('data-uvm-removed');
      if (rem && getVersionBit(rem) > activeBit) {
        badges.push('<span class="uvm-ver-badge-inline is-deprecated" title="Deprecated: removed in UVM ' + escapeHtml(rem) + '">' + DEPRECATED_ICON_SVG + 'Removed in ' + escapeHtml(rem) + '</span>');
      }
      if (verId !== 'uvm-1.2') {
        const rawIeee = topicEl.getAttribute('data-uvm-ieee-map');
        if (rawIeee) {
          try {
            const ieeeObj = JSON.parse(rawIeee);
            const pair = ieeeObj && ieeeObj[verId];
            if (Array.isArray(pair)) {
              const extBadge = buildExtensionBadgeHtml(pair[0], pair[1], '', '');
              if (extBadge) badges.push(extBadge);
            }
          } catch (e) { }
        }

        const rawDev = topicEl.getAttribute('data-uvm-dev-map');
        if (rawDev) {
          try {
            const devObj = JSON.parse(rawDev);
            const devHtml = buildDeviationBadgeHtml(devObj && devObj[verId], verId, '');
            if (devHtml) badges.push(devHtml);
          } catch (e) { }
        }

        const bq = ctopic.querySelector(':scope > blockquote[data-uvm-sig-map]');
        if (bq) {
          try {
            const sm = JSON.parse(bq.getAttribute('data-uvm-sig-map'));
            if (sm && sm[verId] && sm[verId] !== '__ORIG__') {
              badges.push('<span class="uvm-ver-badge-inline is-changed" title="Signature or prototype modified in UVM ' + escapeHtml(verId) + '">Changed in ' + escapeHtml(verId) + '</span>');
            }
          } catch (e) { }
        }
      }
    }

    if (!badges.length) {
      if (slot) slot.innerHTML = '';
      if (metaBar && metaBar.getAttribute('data-uvm-synthetic') === '1' && !slot.innerHTML) {
        metaBar.remove();
      }
      return;
    }

    if (!metaBar) {
      metaBar = document.createElement('div');
      metaBar.className = 'method-meta-bar';
      metaBar.setAttribute('data-uvm-synthetic', '1');
      titleEl.parentNode.insertBefore(metaBar, titleEl.nextSibling);
    }
    if (!slot) {
      slot = document.createElement('span');
      slot.className = 'uvm-ver-badges-slot';
      slot.style.display = 'inline-flex';
      slot.style.flexWrap = 'wrap';
      slot.style.gap = '0.35rem';
      metaBar.appendChild(slot);
    }
    slot.innerHTML = badges.join('');
  }

  function applyPrototypeSwap(bqEl, verId) {
    if (!bqEl) return;
    if (typeof bqEl._uvmOrigHtml === 'undefined') {
      bqEl._uvmOrigHtml = bqEl.innerHTML;
    }
    try {
      const sigMap = JSON.parse(bqEl.getAttribute('data-uvm-sig-map') || '{}');
      const nextProto = sigMap[verId];
      if (nextProto && nextProto !== '__ORIG__') {
        bqEl.innerHTML = nextProto;
        bqEl.classList.add('uvm-proto-changed');
        bqEl.title = 'Signature modified in ' + verId;
      } else {
        bqEl.innerHTML = bqEl._uvmOrigHtml;
        bqEl.classList.remove('uvm-proto-changed');
        bqEl.removeAttribute('title');
      }
    } catch (e) { }
  }

  function applyActiveVersion(verId, showOther) {
    if (verId) activeOverlayVer = verId;
    if (typeof showOther === 'boolean') activeShowOtherVersions = showOther;

    const ver = activeOverlayVer || 'uvm-1.2';
    const showAll = !!activeShowOtherVersions;
    const activeBit = getVersionBit(ver);
    const rootRel = getDocRootRel();

    document.documentElement.setAttribute('data-active-version', ver);
    document.documentElement.setAttribute('data-show-other-versions', showAll ? 'true' : 'false');

    const mainTopicEl = document.getElementById('doc-nav-main');
    const rawPageVm = mainTopicEl ? parseInt(mainTopicEl.getAttribute('data-page-vm') || '0', 10) : 0;
    const pageVmMask = (!isNaN(rawPageVm) && rawPageVm > 0) ? rawPageVm : 0;

    // 1. Filter topics, summary rows, and details blocks
    document.querySelectorAll('[data-uvm-vm]').forEach(function (el) {
      if (el.id === 'doc-nav-main' && el.hasAttribute('data-page-vm')) {
        // Never hide the main topic of the currently opened page; show a ghost pill if absent
        const pvm = parseInt(el.getAttribute('data-page-vm'), 10);
        const present = !pvm || ((pvm & activeBit) !== 0);
        el.classList.toggle('uvm-ver-absent-ghost', !present);
        formatInlineBadgesForTopic(el, ver, present, activeBit);
        return;
      }
      let vm = parseInt(el.getAttribute('data-uvm-vm'), 10);
      if (isNaN(vm)) return;
      if (pageVmMask) {
        vm = vm & pageVmMask;
      }
      const present = (vm & activeBit) !== 0;
      if (!present && !showAll) {
        el.classList.add('uvm-ver-hidden');
        el.classList.remove('uvm-ver-absent-ghost');
      } else if (!present && showAll) {
        el.classList.remove('uvm-ver-hidden');
        el.classList.add('uvm-ver-absent-ghost');
      } else {
        el.classList.remove('uvm-ver-hidden');
        el.classList.remove('uvm-ver-absent-ghost');
      }
      if (el.querySelector(':scope > .CTopic') || el.classList.contains('CTopic')) {
        formatInlineBadgesForTopic(el, ver, present, activeBit);
      }
    });

    // 1a-bis. Propagate hidden/ghost state of a .CClass to following siblings without data-uvm-vm
    // (e.g. CVariable/CGroup members of a removed class like uvm_printer_knobs)
    document.querySelectorAll('#Content > .CClass').forEach(function (clsEl) {
      const clsHidden = clsEl.classList.contains('uvm-ver-hidden');
      const clsGhost = clsEl.classList.contains('uvm-ver-absent-ghost');
      let sib = clsEl.nextElementSibling;
      while (sib && !sib.classList.contains('CClass')) {
        if (sib.hasAttribute('data-uvm-vm')) {
          // Stop if we hit a member explicitly belonging to another/active version (e.g. appended 1800.2 group)
          const sibVm = parseInt(sib.getAttribute('data-uvm-vm'), 10);
          if (!isNaN(sibVm) && (sibVm & activeBit) !== 0) break;
        } else {
          if (clsHidden) {
            sib.classList.add('uvm-ver-hidden');
            sib.classList.remove('uvm-ver-absent-ghost');
            sib.setAttribute('data-uvm-cls-inherited-hide', '1');
          } else if (clsGhost) {
            sib.classList.remove('uvm-ver-hidden');
            sib.classList.add('uvm-ver-absent-ghost');
            sib.setAttribute('data-uvm-cls-inherited-hide', '1');
            const cRem = clsEl.getAttribute('data-uvm-removed') || '';
            const cSince = clsEl.getAttribute('data-uvm-since') || '';
            if (cRem) sib.setAttribute('data-uvm-cls-removed', cRem);
            else sib.removeAttribute('data-uvm-cls-removed');
            if (cSince) sib.setAttribute('data-uvm-cls-since', cSince);
            else sib.removeAttribute('data-uvm-cls-since');
            if (sib.querySelector(':scope > .CTopic')) {
              formatInlineBadgesForTopic(sib, ver, false, activeBit);
            }
          } else if (sib.getAttribute('data-uvm-cls-inherited-hide') === '1') {
            sib.classList.remove('uvm-ver-hidden');
            sib.classList.remove('uvm-ver-absent-ghost');
            sib.removeAttribute('data-uvm-cls-inherited-hide');
            sib.removeAttribute('data-uvm-cls-removed');
            sib.removeAttribute('data-uvm-cls-since');
            if (sib.querySelector(':scope > .CTopic')) {
              formatInlineBadgesForTopic(sib, ver, true, activeBit);
            }
          }
        }
        sib = sib.nextElementSibling;
      }
    });

    // 1a. Mark all Summary rows whose element (or target topic) is absent (ghost) or removed in a later version
    const pageAbsent = !!(pageVmMask && ((pageVmMask & activeBit) === 0));
    document.querySelectorAll('.Summary .STable tr').forEach(function (tr) {
      const entryTd = tr.querySelector(':scope > .SEntry');
      if (!entryTd) return;
      entryTd.querySelectorAll('.uvm-summary-deprecated-pill, .uvm-summary-ghost-pill, .uvm-summary-added-pill, .uvm-summary-compat-pill, .uvm-summary-ieee-pill, .uvm-summary-changed-pill, .uvm-summary-dev-pill, .uvm-summary-internal-pill').forEach(function (p) { p.remove(); });

      let targetEl = null;
      const link = entryTd.querySelector('a[data-target-id], a[href^="#"]');
      if (link) {
        const tid = (link.getAttribute('data-target-id') || (link.getAttribute('href') || '').replace(/^#/, '')).trim();
        if (tid) {
          try {
            targetEl = document.getElementById(tid) || document.querySelector('[data-anchor="' + CSS.escape(tid) + '"]');
          } catch (e) { }
        }
      }

      if (!tr.hasAttribute('data-uvm-vm')) {
        const targetHidden = !!(targetEl && (targetEl.classList.contains('uvm-ver-hidden') || targetEl.closest('.uvm-ver-hidden')));
        const targetGhost = !!(targetEl && (targetEl.classList.contains('uvm-ver-absent-ghost') || targetEl.closest('.uvm-ver-absent-ghost')));
        if (targetHidden || (pageAbsent && !showAll)) {
          tr.classList.add('uvm-ver-hidden');
          tr.classList.remove('uvm-ver-absent-ghost');
          tr.setAttribute('data-uvm-tr-inherited-hide', '1');
        } else if (targetGhost || (pageAbsent && showAll)) {
          tr.classList.remove('uvm-ver-hidden');
          tr.classList.add('uvm-ver-absent-ghost');
          tr.setAttribute('data-uvm-tr-inherited-hide', '1');
        } else if (tr.getAttribute('data-uvm-tr-inherited-hide') === '1') {
          tr.classList.remove('uvm-ver-hidden');
          tr.classList.remove('uvm-ver-absent-ghost');
          tr.removeAttribute('data-uvm-tr-inherited-hide');
        }
      }

      if (tr.classList.contains('uvm-ver-hidden')) return;

      let rem = tr.getAttribute('data-uvm-removed') || '';
      let since = tr.getAttribute('data-uvm-since') || '';
      if ((!rem || !since) && targetEl) {
        const hostRem = targetEl.closest('[data-uvm-removed], [data-uvm-cls-removed]');
        if (!rem && hostRem) {
          rem = hostRem.getAttribute('data-uvm-removed') || hostRem.getAttribute('data-uvm-cls-removed') || '';
        }
        const hostSince = targetEl.closest('[data-uvm-since], [data-uvm-cls-since]');
        if (!since && hostSince) {
          since = hostSince.getAttribute('data-uvm-since') || hostSince.getAttribute('data-uvm-cls-since') || '';
        }
      }
      if (!rem && !since && pageAbsent && mainTopicEl) {
        rem = mainTopicEl.getAttribute('data-uvm-removed') || '';
        since = mainTopicEl.getAttribute('data-uvm-since') || '';
      }

      let rawIeee = tr.getAttribute('data-uvm-ieee-map') || '';
      if (!rawIeee && targetEl) {
        const hostIeee = targetEl.closest('[data-uvm-ieee-map]');
        if (hostIeee) rawIeee = hostIeee.getAttribute('data-uvm-ieee-map') || '';
      }

      if (tr.classList.contains('uvm-ver-absent-ghost')) {
        const ghostBadges = [];
        const extFallback = findFallbackExtensionStatus(rawIeee);
        if (since) {
          ghostBadges.push('<span class="uvm-ver-ghost-pill is-added is-summary-pill uvm-summary-ghost-pill" title="Not present in UVM ' + escapeHtml(ver) + ': introduced in UVM ' + escapeHtml(since) + '">Added in ' + escapeHtml(since) + '</span>');
        }
        if (rem && (getVersionBit(rem) <= activeBit || ver !== 'uvm-1.2')) {
          let remTip = 'Not present in UVM ' + ver + ': removed in UVM ' + rem;
          if (extFallback && extFallback.st === 'compat') {
            remTip += ' (reintroduced as @uvm-compat in UVM ' + extFallback.ver + '+)';
          }
          ghostBadges.push('<span class="uvm-ver-ghost-pill is-summary-pill uvm-summary-ghost-pill" title="' + escapeHtml(remTip) + '">' + DEPRECATED_ICON_SVG + 'Removed in ' + escapeHtml(rem) + '</span>');
        }
        if (!ghostBadges.length) {
          ghostBadges.push('<span class="uvm-ver-ghost-pill is-summary-pill uvm-summary-ghost-pill" title="Not present in UVM ' + escapeHtml(ver) + '">Not in ' + escapeHtml(ver) + '</span>');
        }
        if (extFallback) {
          const extHtml = buildExtensionBadgeHtml(
            extFallback.st,
            '',
            'Available as @uvm-' + extFallback.st + ' in UVM ' + extFallback.ver + '+',
            'is-summary-pill uvm-summary-ieee-pill'
          );
          if (extHtml) ghostBadges.push(extHtml);
        }
        ghostBadges.forEach(function (htmlStr) {
          const tmp = document.createElement('span');
          tmp.innerHTML = htmlStr;
          if (tmp.firstChild) {
            entryTd.appendChild(document.createTextNode(' '));
            entryTd.appendChild(tmp.firstChild);
          }
        });
        return;
      }

      if (ver !== 'uvm-1.2' && since) {
        const addedPill = document.createElement('span');
        addedPill.className = 'uvm-ver-badge-inline is-added is-summary-pill uvm-summary-added-pill';
        if (since === ver) {
          addedPill.title = 'Newly introduced in UVM ' + ver;
          addedPill.textContent = 'Added in ' + ver;
        } else {
          addedPill.title = 'Available since UVM ' + since;
          addedPill.textContent = 'Since ' + since;
        }
        entryTd.appendChild(document.createTextNode(' '));
        entryTd.appendChild(addedPill);
      }

      if (rem && getVersionBit(rem) > activeBit) {
        const pill = document.createElement('span');
        pill.className = 'uvm-ver-badge-inline is-deprecated is-summary-pill uvm-summary-deprecated-pill';
        pill.title = 'Deprecated: removed in UVM ' + rem;
        pill.innerHTML = DEPRECATED_ICON_SVG + 'Removed in ' + escapeHtml(rem);
        entryTd.appendChild(document.createTextNode(' '));
        entryTd.appendChild(pill);
      }

      if (ver !== 'uvm-1.2') {
        if (rawIeee) {
          try {
            const ieeeObj = JSON.parse(rawIeee);
            const pair = ieeeObj && ieeeObj[ver];
            if (Array.isArray(pair) && (pair[0] === 'accellera' || pair[0] === 'contrib' || pair[0] === 'compat')) {
              const extHtml = buildExtensionBadgeHtml(pair[0], '', '', 'is-summary-pill uvm-summary-ieee-pill');
              if (extHtml) {
                const tmp = document.createElement('span');
                tmp.innerHTML = extHtml;
                if (tmp.firstChild) {
                  entryTd.appendChild(document.createTextNode(' '));
                  entryTd.appendChild(tmp.firstChild);
                }
              }
            }
          } catch (e) { }
        }

        let rawDev = tr.getAttribute('data-uvm-dev-map') || '';
        if (!rawDev && targetEl) {
          const hostDev = targetEl.closest('[data-uvm-dev-map]');
          if (hostDev) rawDev = hostDev.getAttribute('data-uvm-dev-map') || '';
        }
        if (rawDev) {
          try {
            const devObj = JSON.parse(rawDev);
            const devHtml = buildDeviationBadgeHtml(devObj && devObj[ver], ver, 'is-summary-pill uvm-summary-dev-pill');
            if (devHtml) {
              const tmp = document.createElement('span');
              tmp.innerHTML = devHtml;
              if (tmp.firstChild) {
                entryTd.appendChild(document.createTextNode(' '));
                entryTd.appendChild(tmp.firstChild);
              }
            }
          } catch (e) { }
        }

        if (targetEl) {
          const targetTopic = targetEl.closest('.CTopic') || (targetEl.closest('[data-doc-topic]') ? targetEl.closest('[data-doc-topic]').querySelector(':scope > .CTopic') : null);
          const bq = targetTopic ? targetTopic.querySelector(':scope > blockquote[data-uvm-sig-map]') : null;
          if (bq) {
            try {
              const sm = JSON.parse(bq.getAttribute('data-uvm-sig-map'));
              if (sm && sm[ver] && sm[ver] !== '__ORIG__') {
                const chgPill = document.createElement('span');
                chgPill.className = 'uvm-ver-badge-inline is-changed is-summary-pill uvm-summary-changed-pill';
                chgPill.title = 'Signature or prototype modified in UVM ' + ver;
                chgPill.textContent = 'Changed in ' + ver;
                entryTd.appendChild(document.createTextNode(' '));
                entryTd.appendChild(chgPill);
              }
            } catch (e) { }
          }
        }
      }

      if (targetEl && targetEl.closest('details.internal-details-section')) {
        const intPill = document.createElement('span');
        intPill.className = 'badge-internal is-summary-pill uvm-summary-internal-pill';
        intPill.title = 'Internal UVM implementation symbol (m_* / M_*)';
        intPill.textContent = 'Internal';
        entryTd.appendChild(document.createTextNode(' '));
        entryTd.appendChild(intPill);
      }
    });

    // 1b. Update source banner deprecation indicator for files removed in later versions
    const mainTopicWrap = document.getElementById('doc-nav-main');
    const bannerInfo = document.querySelector('.doc-source-banner .banner-info');
    if (bannerInfo && mainTopicWrap) {
      const oldBannerPill = bannerInfo.querySelector('.uvm-banner-deprecated-pill');
      if (oldBannerPill) oldBannerPill.remove();
      const pageRem = mainTopicWrap.getAttribute('data-uvm-removed');
      const pvm = parseInt(mainTopicWrap.getAttribute('data-page-vm') || '0', 10);
      const pagePresent = !pvm || ((pvm & activeBit) !== 0);
      if (pagePresent && pageRem && getVersionBit(pageRem) > activeBit) {
        const bPill = document.createElement('span');
        bPill.className = 'uvm-ver-badge-inline is-deprecated uvm-banner-deprecated-pill';
        bPill.title = 'Deprecated: file removed in UVM ' + pageRem;
        bPill.innerHTML = DEPRECATED_ICON_SVG + 'Removed in ' + escapeHtml(pageRem);
        bannerInfo.appendChild(bPill);
      }
    }

    // 2. Auto-hide CGroup headers whose following sibling members are all hidden
    document.querySelectorAll('#Content > .CGroup').forEach(function (grp) {
      let hasVisibleChild = false;
      let sib = grp.nextElementSibling;
      while (sib && !sib.classList.contains('CGroup') && !sib.classList.contains('CClass')) {
        if (!sib.classList.contains('uvm-ver-hidden')) {
          hasVisibleChild = true;
          break;
        }
        sib = sib.nextElementSibling;
      }
      if (!hasVisibleChild && !showAll) {
        grp.classList.add('uvm-ver-hidden');
      } else if (hasVisibleChild) {
        grp.classList.remove('uvm-ver-hidden');
      }
    });

    // 2a. Auto-hide <details class="internal-details-section"> without data-uvm-vm if all inner topics are hidden
    document.querySelectorAll('details.internal-details-section:not([data-uvm-vm])').forEach(function (det) {
      const innerTopics = det.querySelectorAll('.internal-section-body > div[id]');
      if (!innerTopics.length) return;
      const anyVisible = Array.from(innerTopics).some(function (t) {
        return !t.classList.contains('uvm-ver-hidden');
      });
      if (!anyVisible && !showAll) {
        det.classList.add('uvm-ver-hidden');
        det.setAttribute('data-uvm-details-hidden', '1');
      } else if (det.getAttribute('data-uvm-details-hidden') === '1') {
        det.classList.remove('uvm-ver-hidden');
        det.removeAttribute('data-uvm-details-hidden');
      }
    });

    // 2b. Sync Summary table rows without data-uvm-vm with their target topic state
    document.querySelectorAll('.Summary .STable tr:not([data-uvm-vm]):not(.SGroup):not(.SClass):not(.SMain)').forEach(function (tr) {
      const link = tr.querySelector(':scope > .SEntry a[data-target-id], :scope > .SEntry a[href^="#"]');
      if (!link) return;
      const tid = (link.getAttribute('data-target-id') || (link.getAttribute('href') || '').replace(/^#/, '')).trim();
      if (!tid) return;
      let targetEl = null;
      try {
        targetEl = document.getElementById(tid) || document.querySelector('[data-anchor="' + CSS.escape(tid) + '"]');
      } catch (e) { }
      if (!targetEl) return;
      const topicEl = targetEl.closest('#Content > div[id], .internal-section-body > div[id]') || targetEl;
      if (topicEl.classList.contains('uvm-ver-hidden')) {
        tr.classList.add('uvm-ver-hidden');
        tr.classList.remove('uvm-ver-absent-ghost');
        tr.setAttribute('data-uvm-row-synced', '1');
      } else if (topicEl.classList.contains('uvm-ver-absent-ghost')) {
        tr.classList.remove('uvm-ver-hidden');
        tr.classList.add('uvm-ver-absent-ghost');
        tr.setAttribute('data-uvm-row-synced', '1');
      } else if (tr.getAttribute('data-uvm-row-synced') === '1') {
        tr.classList.remove('uvm-ver-hidden');
        tr.classList.remove('uvm-ver-absent-ghost');
        tr.removeAttribute('data-uvm-row-synced');
      }
    });

    // 2c. Auto-hide Summary SGroup headers whose following rows (until next SGroup/SClass) are all hidden
    document.querySelectorAll('.Summary .STable tr.SGroup').forEach(function (sgrp) {
      let hasVisibleRow = false;
      let sib = sgrp.nextElementSibling;
      while (sib && !sib.classList.contains('SGroup') && !sib.classList.contains('SClass')) {
        if (!sib.classList.contains('uvm-ver-hidden')) {
          hasVisibleRow = true;
          break;
        }
        sib = sib.nextElementSibling;
      }
      if (!hasVisibleRow && !showAll) {
        sgrp.classList.add('uvm-ver-hidden');
        sgrp.setAttribute('data-uvm-sgroup-hidden', '1');
      } else if (sgrp.getAttribute('data-uvm-sgroup-hidden') === '1' || hasVisibleRow) {
        sgrp.classList.remove('uvm-ver-hidden');
        sgrp.removeAttribute('data-uvm-sgroup-hidden');
      }
    });

    // 3. Swap prototypes for modified signatures/macros
    document.querySelectorAll('blockquote[data-uvm-sig-map]').forEach(function (bq) {
      applyPrototypeSwap(bq, ver);
    });

    // 4. Rewrite source code deep links (top banner + inline method/class titles + disabled ghost unlinking)
    document.querySelectorAll('a.src-code-link, a.uvm-src-link-disabled, a[data-uvm-src-map], a[href*="src_view/"]').forEach(function (aEl) {
      rewriteSrcAnchorForVersion(aEl, ver, rootRel);
    });

    // 5. Update Inherited Methods & Elements Explorer for active version
    document.querySelectorAll('.class-hierarchy-widget[data-cname]').forEach(function (w) {
      if (typeof w._updateInheritedForVersion === 'function') {
        w._updateInheritedForVersion(ver, activeBit, showAll);
      }
    });

    // 6. Rebuild right-hand TOC
    if (typeof PC.initTOC === 'function') {
      PC.initTOC();
    }
  }

  window.__registerUvmDocTopics = function (clsName, items) {
    DOC_TOPIC_CACHE[clsName] = Array.isArray(items) ? items : [];
    const waiters = DOC_TOPIC_WAITERS[clsName];
    if (waiters) {
      delete DOC_TOPIC_WAITERS[clsName];
      waiters.forEach(function (fn) {
        try { fn(DOC_TOPIC_CACHE[clsName]); } catch (e) { }
      });
    }
  };

  function getDocRootRel() {
    const vr = document.documentElement.getAttribute('data-version-root');
    if (vr) return vr;
    const cleanPath = window.location.pathname.replace(/\\/g, '/');
    const m = cleanPath.match(/docs_view\/(.*)$/);
    if (m && m[1]) {
      const parts = m[1].split('/').filter(Boolean);
      return '../'.repeat(parts.length);
    }
    return '../../';
  }

  function loadUvmDocTopics(clsName, rootRel) {
    if (Object.prototype.hasOwnProperty.call(DOC_TOPIC_CACHE, clsName)) {
      return Promise.resolve(DOC_TOPIC_CACHE[clsName]);
    }
    return new Promise(function (resolve) {
      if (!DOC_TOPIC_WAITERS[clsName]) {
        DOC_TOPIC_WAITERS[clsName] = [];
        const safeName = String(clsName).replace(/[^A-Za-z0-9_]/g, '_');
        const script = document.createElement('script');
        script.src = rootRel + 'js/doc_topics/' + safeName + '.js';
        script.async = true;
        script.onerror = function () {
          if (!Object.prototype.hasOwnProperty.call(DOC_TOPIC_CACHE, clsName)) {
            window.__registerUvmDocTopics(clsName, []);
          }
        };
        document.head.appendChild(script);
      }
      DOC_TOPIC_WAITERS[clsName].push(resolve);
    });
  }

  function initInheritedMethodsExplorer() {
    const hierarchyWidgets = document.querySelectorAll('.class-hierarchy-widget[data-cname]');
    if (!hierarchyWidgets.length) return;
    const syms = getUvmSymbols();
    if (!syms) {
      ensureUvmSymbolsLoaded(function (loaded) {
        if (loaded) initInheritedMethodsExplorer();
      });
      return;
    }

    const classParents = syms.classParents || {};
    const classDocMembers = syms.classDocMembers || {};
    const rootRel = getDocRootRel();

    hierarchyWidgets.forEach(function (hierarchyWidget) {
      if (hierarchyWidget.dataset.inheritedBound) return;
      hierarchyWidget.dataset.inheritedBound = '1';

      const cname = hierarchyWidget.getAttribute('data-cname');
      if (!cname) return;

      const cNode = classParents[cname];
      if (!cNode) return;

      const clsOwner = hierarchyWidget.closest('.CClass');
      let summaryEl = hierarchyWidget.closest('.Summary, .ClassSummary');
      if (!summaryEl && clsOwner) {
        summaryEl = clsOwner.querySelector(':scope > .Summary, :scope > .ClassSummary');
      }
      if (!summaryEl) {
        try {
          summaryEl = document.querySelector('[data-anchor="' + CSS.escape(cname + '.Summary') + '"]');
        } catch (e) { }
      }
      if (!summaryEl) {
        summaryEl = document.getElementById('doc-nav-summary-' + cname) || clsOwner;
      }
      if (!summaryEl || !summaryEl.parentNode) return;

      let inheritedSection = null;
      let toggleBtn = null;
      let contentBox = null;
      let chevron = null;
      let hasRendered = false;
      let isLoading = false;
      let curAncestorsOldest = [];
      let curRetainedByAnc = new Map();

      function computeInheritedState(verId, activeBit, showOther) {
        function resolveParentName(clsName) {
          const node = classParents[clsName];
          if (!node) return '';
          let p = (node.parentByVer && Object.prototype.hasOwnProperty.call(node.parentByVer, verId))
            ? node.parentByVer[verId]
            : (node.parent || '');
          if (p === 'BASE' && clsName === 'uvm_reg_sequence') return 'uvm_sequence';
          if (p === 'IF' && clsName === 'uvm_port_base') return 'uvm_void';
          return p;
        }

        const ancestorsNearestFirst = [];
        let curr = resolveParentName(cname);
        const visited = new Set([cname]);
        while (curr && !visited.has(curr)) {
          visited.add(curr);
          ancestorsNearestFirst.push(curr);
          curr = resolveParentName(curr);
        }

        const ownNames = new Set(['new']);
        (classDocMembers[cname] || []).forEach(function (m) {
          if (!m || !m.n) return;
          if (typeof m.vm === 'number' && (m.vm & activeBit) === 0 && !showOther) return;
          ownNames.add(m.n);
        });
        summaryEl.querySelectorAll('.STable tr:not(.SGroup):not(.SClass):not(.SMain):not(.SHierarchy):not(.SPrototype) td.SEntry a').forEach(function (a) {
          const tr = a.closest('tr');
          if (tr && tr.classList.contains('uvm-ver-hidden')) return;
          const txt = (a.textContent || '').trim();
          if (txt) ownNames.add(txt);
        });

        const seenNames = new Set(ownNames);
        const retainedByAncestor = new Map();
        ancestorsNearestFirst.forEach(function (anc) {
          const members = classDocMembers[anc] || [];
          const keep = [];
          const keepSet = new Set();
          const keepGhostSet = new Set();
          members.forEach(function (m) {
            if (!m || !m.n || seenNames.has(m.n)) return;
            const mPresent = (typeof m.vm !== 'number') || ((m.vm & activeBit) !== 0);
            if (!mPresent && !showOther) return;
            seenNames.add(m.n);
            keep.push(m.n);
            keepSet.add(m.n);
            if (!mPresent) keepGhostSet.add(m.n);
          });
          if (keep.length > 0) {
            retainedByAncestor.set(anc, { names: keep, nameSet: keepSet, ghostSet: keepGhostSet });
          }
        });

        const ancestorsOldestFirst = ancestorsNearestFirst
          .slice()
          .reverse()
          .filter(function (anc) { return retainedByAncestor.has(anc); });

        return { ancestorsOldestFirst, retainedByAncestor };
      }

      const initBit = getVersionBit(activeOverlayVer);
      const initState = computeInheritedState(activeOverlayVer, initBit, activeShowOtherVersions);
      if (initState.ancestorsOldestFirst.length === 0) return;

      curAncestorsOldest = initState.ancestorsOldestFirst;
      curRetainedByAnc = initState.retainedByAncestor;

      inheritedSection = document.createElement('div');
      inheritedSection.className = 'inherited-methods-section inherited-doc-category';
      inheritedSection.id = 'doc-nav-inherited-' + cname.replace(/[^A-Za-z0-9_]/g, '_');
      inheritedSection.setAttribute('data-cname', cname);

      const inheritedPrefix = inheritedSection.id + '-';
      function syncInheritedHeaderAndToc() {
        let totalCount = 0;
        const tocItems = [];
        const clsHidden = !!(clsOwner && clsOwner.classList.contains('uvm-ver-hidden'));
        const clsGhost = !!(clsOwner && clsOwner.classList.contains('uvm-ver-absent-ghost'));
        curAncestorsOldest.forEach(function (anc) {
          const retained = curRetainedByAnc.get(anc);
          if (!retained) return;
          totalCount += retained.names.length;
          retained.names.forEach(function (name) {
            const safeName = name.replace(/[^A-Za-z0-9_]/g, '_');
            const isItemGhost = !!(clsGhost || (retained.ghostSet && retained.ghostSet.has(name)));
            tocItems.push({
              id: inheritedPrefix + safeName,
              anchor: cname + '.' + name,
              derivedAnchor: cname + '.' + name,
              originAnchor: anc + '.' + name,
              title: name,
              originClass: anc,
              isGroupHeader: false,
              type: 'subitem',
              isGhost: isItemGhost,
              inheritedSectionId: inheritedSection.id
            });
          });
        });

        inheritedSection._inheritedTocItems = tocItems;
        inheritedSection._inheritedTocTitle = 'Inherited Methods & Elements';
        inheritedSection._ancestorList = curAncestorsOldest;
        inheritedSection.setAttribute('data-ancestors', curAncestorsOldest.join(' '));
        inheritedSection.classList.toggle('uvm-ver-hidden', totalCount === 0 || clsHidden);
        inheritedSection.classList.toggle('uvm-ver-absent-ghost', !clsHidden && clsGhost);

        const ancestorAnchorsHtml = curAncestorsOldest.map(function (anc) {
          return `<a name="${escapeHtml(anc)}" id="${escapeHtml(anc)}" class="inherited-ancestor-anchor" style="display:block;position:relative;top:-24px;visibility:hidden;"></a>`;
        }).join('');

        const summaryBadgesHtml = curAncestorsOldest.map(function (anc) {
          const ancNode = classParents[anc] || {};
          const ancDocRaw = ancNode.doc || '';
          if (ancDocRaw) {
            return `<a class="inherited-origin-badge" href="${escapeHtml(rootRel + ancDocRaw)}" data-doc-href="${escapeHtml(ancDocRaw)}" title="Open ${escapeHtml(anc)} documentation">${escapeHtml(anc)}</a>`;
          }
          return `<span class="inherited-origin-badge">${escapeHtml(anc)}</span>`;
        }).join('<span class="inherited-summary-arrow" aria-hidden="true">&rarr;</span>');

        if (!inheritedSection.querySelector('.inherited-section-content')) {
          inheritedSection.innerHTML = `
            <a name="Inherited_Methods" id="Inherited_Methods" style="display:block;position:relative;top:-24px;visibility:hidden;"></a>
            <a name="inherited-methods" id="inherited-methods" style="display:block;position:relative;top:-24px;visibility:hidden;"></a>
            <a name="doc-nav-inherited" id="doc-nav-inherited" style="display:block;position:relative;top:-24px;visibility:hidden;"></a>
            <span class="inherited-anc-anchors-slot">${ancestorAnchorsHtml}</span>
            <div class="inherited-section-header" role="button" tabindex="0" aria-expanded="false" title="Click to expand inherited methods and elements (not overridden)">
              <div class="inherited-header-title">
                <svg class="inherited-chevron" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="6 9 12 15 18 9"/></svg>
                <span class="inherited-header-count-label">Inherited Methods &amp; Elements (${totalCount})</span>
              </div>
              <span class="inherited-summary-badge">${summaryBadgesHtml}</span>
            </div>
            <div class="inherited-section-content" style="display: none;">
              <div class="inherited-loading-state">Loading inherited documentation...</div>
            </div>`;
        } else {
          const ancSlot = inheritedSection.querySelector('.inherited-anc-anchors-slot');
          if (ancSlot) ancSlot.innerHTML = ancestorAnchorsHtml;
          const cntEl = inheritedSection.querySelector('.inherited-header-count-label');
          if (cntEl) cntEl.textContent = `Inherited Methods & Elements (${totalCount})`;
          const badgeSlot = inheritedSection.querySelector('.inherited-summary-badge');
          if (badgeSlot) badgeSlot.innerHTML = summaryBadgesHtml;
        }
      }

      syncInheritedHeaderAndToc();
      summaryEl.parentNode.insertBefore(inheritedSection, summaryEl.nextSibling);

      toggleBtn = inheritedSection.querySelector('.inherited-section-header');
      contentBox = inheritedSection.querySelector('.inherited-section-content');
      chevron = inheritedSection.querySelector('.inherited-chevron');

      function renderUnifiedInheritedList() {
        const listEl = document.createElement('div');
        listEl.className = 'inherited-unified-list';
        const renderedNames = new Set();
        const curVer = activeOverlayVer || 'uvm-1.2';
        const curBit = getVersionBit(curVer);
        const curPrefix = 'versions/' + curVer + '/src_view/';

        curAncestorsOldest.forEach(function (anc) {
          const retained = curRetainedByAnc.get(anc);
          if (!retained) return;
          const items = DOC_TOPIC_CACHE[anc] || [];
          const ancNode = classParents[anc] || {};
          const ancDocRaw = ancNode.doc || '';

          items.forEach(function (item) {
            if (!item || !retained.nameSet.has(item.n) || renderedNames.has(item.n)) return;
            renderedNames.add(item.n);

            const itemPresent = (typeof item.vm !== 'number') || ((item.vm & curBit) !== 0);
            const entryWrap = document.createElement('div');
            entryWrap.className = 'inherited-topic-entry' + (!itemPresent ? ' uvm-ver-absent-ghost' : '');
            entryWrap.id = inheritedPrefix + item.n.replace(/[^A-Za-z0-9_]/g, '_');
            entryWrap.setAttribute('data-origin-class', anc);
            entryWrap.setAttribute('data-anchor', cname + '.' + item.n);
            entryWrap.setAttribute('data-origin-anchor', anc + '.' + item.n);
            entryWrap.setAttribute('data-member-name', item.n);

            let resolvedSrcRel = itemPresent ? (item.s || '') : '';
            const cleanSrcTail = resolvedSrcRel.replace(/^versions\/[^/]+\//, '').replace(/^src_view\//, '');
            const versionedSrcRel = (itemPresent && cleanSrcTail) ? (curPrefix + cleanSrcTail) : '';
            if (versionedSrcRel) {
              entryWrap.setAttribute('data-src-url', rootRel + versionedSrcRel);
            }

            const renderedHtml = (item.h || '').replace(/__ROOT_REL__/g, rootRel);
            entryWrap.innerHTML = `
              <a name="${escapeHtml(cname + '.' + item.n)}" id="${escapeHtml(cname + '.' + item.n)}" class="inherited-anchor-target" style="display:block;position:relative;top:-24px;visibility:hidden;"></a>
              <a name="${escapeHtml(anc + '.' + item.n)}" id="${escapeHtml(anc + '.' + item.n)}" class="inherited-anchor-target" style="display:block;position:relative;top:-24px;visibility:hidden;"></a>
              <a name="${escapeHtml(item.n)}" id="${escapeHtml(item.n)}" class="inherited-anchor-target" style="display:block;position:relative;top:-24px;visibility:hidden;"></a>
            ` + renderedHtml;

            const titleEl = entryWrap.querySelector('h3.CTitle, .CTitle');
            if (titleEl) {
              const textLabel = titleEl.textContent.trim();
              const srcUrl = versionedSrcRel ? (rootRel + versionedSrcRel) : '';

              const titleMain = document.createElement('span');
              titleMain.className = 'inherited-title-main';
              if (srcUrl && itemPresent) {
                titleMain.innerHTML = `<a name="${escapeHtml(cname + '.' + item.n)}" id="${escapeHtml(cname + '.' + item.n)}" href="${escapeHtml(srcUrl)}" data-src-url="${escapeHtml(srcUrl)}" title="Open source definition" class="src-code-link">${escapeHtml(textLabel)}</a>`;
              } else {
                titleMain.innerHTML = `<a name="${escapeHtml(cname + '.' + item.n)}" id="${escapeHtml(cname + '.' + item.n)}" aria-disabled="true" title="${escapeHtml('Not present in ' + curVer)}" class="src-code-link uvm-src-link-disabled">${escapeHtml(textLabel)}</a>`;
              }

              titleEl.innerHTML = '';
              titleEl.appendChild(titleMain);

              const exactDocRaw = item.d || ancDocRaw;
              if (exactDocRaw) {
                const metaRight = document.createElement('span');
                metaRight.className = 'inherited-title-meta';
                const originBadge = document.createElement('a');
                originBadge.className = 'inherited-origin-badge';
                originBadge.href = rootRel + exactDocRaw;
                originBadge.setAttribute('data-doc-href', exactDocRaw);
                originBadge.textContent = anc + '::' + item.n;
                originBadge.title = 'Open exact definition of ' + anc + '::' + item.n + ' in documentation';
                metaRight.appendChild(originBadge);
                titleEl.appendChild(metaRight);
              }
            }

            entryWrap.querySelectorAll('a.src-code-link, a.uvm-src-link-disabled, a[data-uvm-src-map], a[href*="src_view/"]').forEach(function (aEl) {
              rewriteSrcAnchorForVersion(aEl, curVer, rootRel);
            });
            entryWrap.querySelectorAll('blockquote[data-uvm-sig-map]').forEach(function (bq) {
              applyPrototypeSwap(bq, curVer);
            });

            listEl.appendChild(entryWrap);
          });
        });

        contentBox.innerHTML = '';
        contentBox.appendChild(listEl);

        if (typeof global._scanHeadingAnchors === 'function') {
          global._scanHeadingAnchors(listEl);
        }

        listEl.addEventListener('click', function (ev) {
          if (ev.target.closest('.inherited-origin-badge') || ev.target.closest('.heading-anchor-btn')) return;
          const entry = ev.target.closest('.inherited-topic-entry');
          if (entry && entry.classList.contains('uvm-ver-absent-ghost')) return;
          const headerTitle = ev.target.closest('.inherited-topic-entry .CTitle');
          if (!headerTitle) return;
          if (ev.target.closest('a.src-code-link')) return;
          const srcAnchor = headerTitle.querySelector('a.src-code-link:not(.uvm-src-link-disabled)');
          if (srcAnchor && srcAnchor.hasAttribute('href')) {
            ev.preventDefault();
            srcAnchor.click();
          }
        });
      }

      hierarchyWidget._updateInheritedForVersion = function (verId, activeBit, showOther) {
        const next = computeInheritedState(verId, activeBit, showOther);
        curAncestorsOldest = next.ancestorsOldestFirst;
        curRetainedByAnc = next.retainedByAncestor;
        syncInheritedHeaderAndToc();
        if (hasRendered) {
          Promise.all(curAncestorsOldest.map(function (anc) {
            return loadUvmDocTopics(anc, rootRel);
          })).then(function () {
            renderUnifiedInheritedList();
            if (typeof global._uvmTocUpdateScrollSpy === 'function') {
              global._uvmTocUpdateScrollSpy();
            }
          });
        }
      };

      const pendingReadyCallbacks = [];

      function ensureExpandedAndRendered(onReady) {
        const isHidden = contentBox.style.display === 'none';
        if (isHidden) {
          contentBox.style.display = 'block';
          inheritedSection.classList.add('is-expanded');
          toggleBtn.setAttribute('aria-expanded', 'true');
          if (chevron) {
            chevron.style.transform = 'rotate(0deg)';
          }
        }
        if (hasRendered) {
          if (typeof onReady === 'function') onReady();
          return;
        }
        if (typeof onReady === 'function') {
          pendingReadyCallbacks.push(onReady);
        }
        if (!isLoading) {
          isLoading = true;
          Promise.all(curAncestorsOldest.map(function (anc) {
            return loadUvmDocTopics(anc, rootRel);
          })).then(function () {
            hasRendered = true;
            isLoading = false;
            renderUnifiedInheritedList();
            if (typeof global._uvmTocUpdateScrollSpy === 'function') {
              global._uvmTocUpdateScrollSpy();
            }
            while (pendingReadyCallbacks.length > 0) {
              const cb = pendingReadyCallbacks.shift();
              try { cb(); } catch (err) { }
            }
          });
        }
      }

      inheritedSection._ensureExpandedAndRendered = ensureExpandedAndRendered;

      function toggleSection() {
        const isHidden = contentBox.style.display === 'none';
        if (isHidden) {
          ensureExpandedAndRendered();
        } else {
          contentBox.style.display = 'none';
          inheritedSection.classList.remove('is-expanded');
          toggleBtn.setAttribute('aria-expanded', 'false');
          if (chevron) {
            chevron.style.transform = 'rotate(-90deg)';
          }
        }
      }

      toggleBtn.addEventListener('click', function (e) {
        if (e.target.closest('.inherited-summary-badge .inherited-origin-badge')) return;
        toggleSection();
      });
      toggleBtn.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          toggleSection();
        }
      });
    });

    // Rebuild the right-hand TOC so the newly injected Inherited Methods & Elements section appears
    if (typeof PC.initTOC === 'function') {
      PC.initTOC();
    }

    // Replay any scrollToSection message that arrived before inherited sections existed
    const replayed = typeof PC.retryPendingSectionScroll === 'function' && PC.retryPendingSectionScroll();

    if (!replayed) {
      try {
        const curHash = (window.location.hash || '').replace(/^#/, '');
        if (curHash) {
          const decHash = decodeURIComponent(curHash);
          const inhMatch = findMatchingInheritedSection(decHash);
          if (inhMatch && typeof inhMatch._ensureExpandedAndRendered === 'function') {
            inhMatch._ensureExpandedAndRendered(function () {
              setTimeout(function () {
                window.postMessage({ type: 'scrollToSection', anchor: decHash, id: decHash }, '*');
              }, 60);
            });
          }
        }
      } catch (e) { }
    }
  }

  function initDocFeatures() {
    resolveInitialOverlayState();
    if (document.querySelector('.class-hierarchy-widget[data-cname]')) {
      initDerivedClasses();
      initInheritedMethodsExplorer();
    } else if (document.querySelector('.derived-classes-card, .derived-class-pill, .hierarchy-subclasses-card')) {
      initDerivedClasses();
    }
    if (document.querySelector('[data-uvm-vm], a.src-code-link')) {
      applyActiveVersion(activeOverlayVer, activeShowOtherVersions);
    }
  }

  window.addEventListener('message', function (e) {
    if (e.source !== window && e.source !== window.parent) return;
    if (!e.data || typeof e.data !== 'object') return;
    if (e.data.type === 'versionChanged') {
      const nextVer = e.data.versionId || 'uvm-1.2';
      const nextShow = typeof e.data.showOtherVersions === 'boolean' ? e.data.showOtherVersions : activeShowOtherVersions;
      applyActiveVersion(nextVer, nextShow);
    }
  });

  if (document.readyState === 'loading' || (document.currentScript && document.currentScript.defer)) {
    document.addEventListener('DOMContentLoaded', initDocFeatures);
  } else {
    initDocFeatures();
  }

  global.DocPage = {
    initDerivedClasses: initDerivedClasses,
    initInheritedMethodsExplorer: initInheritedMethodsExplorer,
    applyActiveVersion: applyActiveVersion
  };
})(window);
