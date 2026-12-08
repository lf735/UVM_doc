/**
 * Compare UVM Versions (API Diff Explorer)
 * Reads precomputed snapshots from window.UVM_VERSION_DIFFS (file://-safe).
 */

(function () {
  const INITIAL_ROW_LIMIT = 250;

  let activeEntity = 'classes';
  let regexEnabled = false;
  let showAllRows = false;
  let cachedDiff = null;
  let cachedPairKey = '';

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function applyTheme(theme) {
    if (theme !== 'light' && theme !== 'dark') return;
    document.documentElement.setAttribute('data-theme', theme);
    document.documentElement.style.colorScheme = theme;
  }

  function postToParent(payload) {
    if (window.parent && window.parent !== window) {
      window.parent.postMessage(payload, '*');
      return true;
    }
    return false;
  }

  function getManifestVersions() {
    const m = window.UVM_VERSIONS_MANIFEST;
    if (m && Array.isArray(m.versions) && m.versions.length > 0) {
      return m.versions;
    }
    const diffs = window.UVM_VERSION_DIFFS;
    if (diffs && Array.isArray(diffs.versions)) {
      return diffs.versions.map((id) => ({ id, shortLabel: id, label: `UVM ${id}` }));
    }
    return [];
  }

  function getQueryParams() {
    try {
      const p = new URLSearchParams(window.location.search || '');
      return {
        from: p.get('from') || '',
        to: p.get('to') || '',
        q: p.get('q') || '',
        entity: p.get('entity') || ''
      };
    } catch (e) {
      return { from: '', to: '', q: '', entity: '' };
    }
  }

  function buildSourceUrl(filePath, lineNum) {
    if (!filePath) return '';
    const clean = String(filePath).replace(/^\/+/, '');
    const anchor = lineNum ? `#L${lineNum}` : '';
    return `src_view/${clean}.html${anchor}`;
  }

  function openInVersion(verId, srcUrl) {
    if (!srcUrl) return;
    if (postToParent({ type: 'switchVersion', versionId: verId, targetUrl: srcUrl })) {
      return;
    }
    const clean = srcUrl.replace(/^\/+/, '');
    const [pathOnly, frag] = clean.split('#');
    const verFolder = verId || 'uvm-1.2';
    const prefix = `versions/${verFolder}/`;
    window.open(`${prefix}${pathOnly}${frag ? '#' + frag : ''}`, '_blank');
  }

  function formatStandardBadge(st, cl, dep) {
    const parts = [];
    if (st === 'ieee') {
      parts.push(`<span class="badge-ieee">${cl ? escapeHtml('IEEE ' + cl) : 'IEEE 1800.2'}</span>`);
    } else if (st === 'accellera') {
      parts.push(`<span class="badge-accellera">@uvm-accellera</span>`);
    } else if (st === 'contrib') {
      parts.push(`<span class="badge-contrib">@uvm-contrib</span>`);
    } else if (st === 'compat') {
      parts.push(`<span class="badge-compat">@uvm-compat</span>`);
    } else if (cl) {
      parts.push(`<span class="badge-ieee">${escapeHtml('IEEE ' + cl)}</span>`);
    }
    if (dep) {
      parts.push(`<span class="badge-deprecated">Deprecated</span>`);
    }
    return parts.join(' ') || '<span style="color:var(--text-muted); font-size:0.75rem;">Standard</span>';
  }

  function computeDiff(fromVer, toVer) {
    const key = `${fromVer}->${toVer}`;
    if (cachedDiff && cachedPairKey === key) return cachedDiff;

    const diffs = window.UVM_VERSION_DIFFS;
    if (!diffs || !diffs.snapshots) return null;
    const snapA = diffs.snapshots[fromVer];
    const snapB = diffs.snapshots[toVer];
    if (!snapA || !snapB) return null;

    const result = {
      classes: [],
      methods: [],
      macros: [],
      subsystems: new Set(),
      counts: {
        classes: { added: 0, removed: 0, modified: 0, deprecated: 0 },
        methods: { added: 0, removed: 0, modified: 0, deprecated: 0 },
        macros: { added: 0, removed: 0, modified: 0, deprecated: 0 }
      }
    };

    // 1. Classes
    const clsA = snapA.classes || {};
    const clsB = snapB.classes || {};
    const allCls = Array.from(new Set([...Object.keys(clsA), ...Object.keys(clsB)])).sort();
    allCls.forEach((name) => {
      const a = clsA[name];
      const b = clsB[name];
      if (!a && b) {
        result.counts.classes.added++;
        if (b.sub) result.subsystems.add(b.sub);
        result.classes.push({
          symbol: name,
          sub: b.sub || 'root',
          change: 'added',
          st: b.st || '',
          cl: b.cl || '',
          dep: !!b.dep,
          detailOld: '',
          detailNew: b.p ? `extends ${b.p}` : 'root class',
          fromLoc: null,
          toLoc: { file: b.f, line: b.l }
        });
      } else if (a && !b) {
        result.counts.classes.removed++;
        if (a.sub) result.subsystems.add(a.sub);
        result.classes.push({
          symbol: name,
          sub: a.sub || 'root',
          change: 'removed',
          st: a.st || '',
          cl: a.cl || '',
          dep: !!a.dep,
          detailOld: a.p ? `extends ${a.p}` : 'root class',
          detailNew: '',
          fromLoc: { file: a.f, line: a.l },
          toLoc: null
        });
      } else if (a && b) {
        const parentChanged = (a.p || '') !== (b.p || '');
        const newlyDep = !a.dep && (!!b.dep || b.st === 'compat');
        if (parentChanged || newlyDep) {
          if (parentChanged) result.counts.classes.modified++;
          if (newlyDep) result.counts.classes.deprecated++;
          const sub = b.sub || a.sub || 'root';
          if (sub) result.subsystems.add(sub);
          result.classes.push({
            symbol: name,
            sub,
            change: parentChanged ? 'modified' : 'deprecated',
            st: b.st || a.st || '',
            cl: b.cl || a.cl || '',
            dep: !!b.dep,
            detailOld: a.p ? `extends ${a.p}` : (newlyDep ? 'Active' : ''),
            detailNew: b.p ? `extends ${b.p}` : (newlyDep ? 'Deprecated / Compat' : ''),
            fromLoc: { file: a.f, line: a.l },
            toLoc: { file: b.f, line: b.l }
          });
        }
      }
    });

    // 2. Methods
    const mthA = snapA.methods || {};
    const mthB = snapB.methods || {};
    const allMth = Array.from(new Set([...Object.keys(mthA), ...Object.keys(mthB)])).sort();
    allMth.forEach((name) => {
      const a = mthA[name];
      const b = mthB[name];
      if (!a && b) {
        result.counts.methods.added++;
        if (b.sub) result.subsystems.add(b.sub);
        result.methods.push({
          symbol: name,
          sub: b.sub || 'root',
          change: 'added',
          st: b.st || '',
          cl: b.cl || '',
          dep: false,
          detailOld: '',
          detailNew: b.sig || b.k || '',
          fromLoc: null,
          toLoc: { file: b.f, line: b.l }
        });
      } else if (a && !b) {
        result.counts.methods.removed++;
        if (a.sub) result.subsystems.add(a.sub);
        result.methods.push({
          symbol: name,
          sub: a.sub || 'root',
          change: 'removed',
          st: a.st || '',
          cl: a.cl || '',
          dep: false,
          detailOld: a.sig || a.k || '',
          detailNew: '',
          fromLoc: { file: a.f, line: a.l },
          toLoc: null
        });
      } else if (a && b && (a.sig || '') !== (b.sig || '')) {
        result.counts.methods.modified++;
        const sub = b.sub || a.sub || 'root';
        if (sub) result.subsystems.add(sub);
        result.methods.push({
          symbol: name,
          sub,
          change: 'modified',
          st: b.st || a.st || '',
          cl: b.cl || a.cl || '',
          dep: b.st === 'compat',
          detailOld: a.sig || '',
          detailNew: b.sig || '',
          fromLoc: { file: a.f, line: a.l },
          toLoc: { file: b.f, line: b.l }
        });
      }
    });

    // 3. Macros
    const macA = snapA.macros || {};
    const macB = snapB.macros || {};
    const allMac = Array.from(new Set([...Object.keys(macA), ...Object.keys(macB)])).sort();
    allMac.forEach((name) => {
      const a = macA[name];
      const b = macB[name];
      if (!a && b) {
        result.counts.macros.added++;
        const sub = b.cat || 'macros';
        result.subsystems.add(sub);
        result.macros.push({
          symbol: name,
          sub,
          change: 'added',
          st: b.st || '',
          cl: b.cl || '',
          dep: !!b.dep,
          detailOld: '',
          detailNew: `${name}${b.pr || ''}`,
          fromLoc: null,
          toLoc: { file: b.f, line: b.l }
        });
      } else if (a && !b) {
        result.counts.macros.removed++;
        const sub = a.cat || 'macros';
        result.subsystems.add(sub);
        result.macros.push({
          symbol: name,
          sub,
          change: 'removed',
          st: a.st || '',
          cl: a.cl || '',
          dep: !!a.dep,
          detailOld: `${name}${a.pr || ''}`,
          detailNew: '',
          fromLoc: { file: a.f, line: a.l },
          toLoc: null
        });
      } else if (a && b) {
        const paramChanged = (a.pr || '') !== (b.pr || '');
        const newlyDep = !a.dep && (!!b.dep || b.st === 'compat');
        if (paramChanged || newlyDep) {
          if (paramChanged) result.counts.macros.modified++;
          if (newlyDep) result.counts.macros.deprecated++;
          const sub = b.cat || a.cat || 'macros';
          result.subsystems.add(sub);
          result.macros.push({
            symbol: name,
            sub,
            change: paramChanged ? 'modified' : 'deprecated',
            st: b.st || a.st || '',
            cl: b.cl || a.cl || '',
            dep: !!b.dep,
            detailOld: `${name}${a.pr || ''}`,
            detailNew: `${name}${b.pr || ''}`,
            fromLoc: { file: a.f, line: a.l },
            toLoc: { file: b.f, line: b.l }
          });
        }
      }
    });

    cachedDiff = result;
    cachedPairKey = key;
    return result;
  }

  function updateSubsystemOptions(subsystems) {
    const sel = document.getElementById('cmp-subsystem');
    if (!sel) return;
    const prev = sel.value || 'all';
    const sorted = Array.from(subsystems).sort();
    sel.innerHTML = '<option value="all">All Subsystems</option>' +
      sorted.map((s) => `<option value="${escapeHtml(s)}">${escapeHtml(s)}</option>`).join('');
    if (sorted.includes(prev)) sel.value = prev;
    else sel.value = 'all';
  }

  function updateKpiCards(diff) {
    const c = diff.counts;
    const clsEl = document.getElementById('cmp-kpi-classes-nums');
    const mthEl = document.getElementById('cmp-kpi-methods-nums');
    const macEl = document.getElementById('cmp-kpi-macros-nums');

    if (clsEl) {
      clsEl.innerHTML = `<span class="mig-plus">+${c.classes.added}</span><span class="mig-minus">-${c.classes.removed}</span><span class="mig-mod">~${c.classes.modified + c.classes.deprecated}</span>`;
    }
    if (mthEl) {
      mthEl.innerHTML = `<span class="mig-plus">+${c.methods.added}</span><span class="mig-minus">-${c.methods.removed}</span><span class="mig-mod">~${c.methods.modified}</span>`;
    }
    if (macEl) {
      macEl.innerHTML = `<span class="mig-plus">+${c.macros.added}</span><span class="mig-minus">-${c.macros.removed}</span><span class="mig-mod">~${c.macros.modified + c.macros.deprecated}</span>`;
    }

    document.querySelectorAll('.cmp-kpi-card').forEach((card) => {
      card.classList.toggle('active', card.getAttribute('data-entity') === activeEntity);
    });
  }

  function renderChangeBadge(change) {
    if (change === 'added') return '<span class="badge-added">Added</span>';
    if (change === 'removed') return '<span class="cmp-removed-pill">Removed</span>';
    if (change === 'deprecated') return '<span class="badge-deprecated">Deprecated</span>';
    return '<span class="badge-changed">Modified</span>';
  }

  function renderTable() {
    const fromSel = document.getElementById('cmp-from');
    const toSel = document.getElementById('cmp-to');
    const searchInput = document.getElementById('cmp-search');
    const regexBtn = document.getElementById('cmp-regex');
    const subSel = document.getElementById('cmp-subsystem');
    const changeSel = document.getElementById('cmp-change');
    const stdSel = document.getElementById('cmp-standard');
    const tbody = document.getElementById('cmp-tbody');
    const countEl = document.getElementById('cmp-results-count');
    const pairLabelEl = document.getElementById('cmp-active-pair-label');
    const showAllWrap = document.getElementById('cmp-show-all-wrap');
    const showAllBtn = document.getElementById('cmp-show-all-btn');

    if (!fromSel || !toSel || !tbody) return;
    const fromVer = fromSel.value;
    const toVer = toSel.value;
    const diff = computeDiff(fromVer, toVer);

    if (!diff) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:1.5rem; color:var(--text-muted);">Diff snapshots not loaded. Run <code>python scripts/build_version_diffs.py</code>.</td></tr>';
      return;
    }

    if (pairLabelEl) pairLabelEl.textContent = `Comparing ${fromVer} -> ${toVer}`;
    document.querySelectorAll('.cmp-preset-btn[data-preset-from]').forEach((btn) => {
      const match = btn.getAttribute('data-preset-from') === fromVer && btn.getAttribute('data-preset-to') === toVer;
      btn.classList.toggle('active', match);
    });

    updateKpiCards(diff);

    const rows = diff[activeEntity] || [];
    const subFilter = subSel ? subSel.value : 'all';
    const changeFilter = changeSel ? changeSel.value : 'all';
    const stdFilter = stdSel ? stdSel.value : 'all';
    const qRaw = (searchInput ? searchInput.value : '').trim();

    let re = null;
    if (regexBtn) regexBtn.classList.remove('regex-error');
    if (regexEnabled && qRaw) {
      try {
        re = new RegExp(qRaw, 'i');
      } catch (e) {
        if (regexBtn) regexBtn.classList.add('regex-error');
        if (countEl) countEl.textContent = `Invalid regular expression: ${e.message}`;
        tbody.innerHTML = '';
        if (showAllWrap) showAllWrap.style.display = 'none';
        return;
      }
    }

    const qWords = (!regexEnabled && qRaw) ? qRaw.toLowerCase().split(/\s+/).filter(Boolean) : [];

    const filtered = rows.filter((r) => {
      if (subFilter !== 'all' && r.sub !== subFilter) return false;
      if (changeFilter !== 'all') {
        if (changeFilter === 'deprecated') {
          if (!r.dep && r.change !== 'deprecated' && r.st !== 'compat') return false;
        } else if (r.change !== changeFilter) {
          return false;
        }
      }
      if (stdFilter !== 'all' && r.st !== stdFilter) return false;

      if (qRaw) {
        const hay = `${r.symbol} ${r.sub} ${r.cl} ${r.detailOld} ${r.detailNew} ${r.fromLoc ? r.fromLoc.file : ''} ${r.toLoc ? r.toLoc.file : ''}`;
        if (re) {
          if (!re.test(hay)) return false;
        } else {
          const hayLower = hay.toLowerCase();
          if (!qWords.every((w) => hayLower.includes(w))) return false;
        }
      }
      return true;
    });

    const visible = showAllRows ? filtered : filtered.slice(0, INITIAL_ROW_LIMIT);
    if (countEl) {
      countEl.textContent = `Showing ${visible.length} of ${filtered.length} ${activeEntity} changes (${rows.length} total in ${fromVer} -> ${toVer})`;
    }

    if (showAllWrap && showAllBtn) {
      if (!showAllRows && filtered.length > INITIAL_ROW_LIMIT) {
        showAllWrap.style.display = 'block';
        showAllBtn.textContent = `Show all ${filtered.length} matching rows`;
      } else {
        showAllWrap.style.display = 'none';
      }
    }

    if (visible.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:1.5rem; color:var(--text-muted);">No differences match the current filters.</td></tr>';
      return;
    }

    tbody.innerHTML = visible.map((r) => {
      let detailHtml = '';
      if (r.change === 'modified' || (r.detailOld && r.detailNew)) {
        detailHtml = `<div class="mig-sig-old">- ${escapeHtml(r.detailOld)}</div><div class="mig-sig-new">+ ${escapeHtml(r.detailNew)}</div>`;
      } else if (r.detailNew) {
        detailHtml = `<div class="mig-sig-new">${escapeHtml(r.detailNew)}</div>`;
      } else if (r.detailOld) {
        detailHtml = `<div class="mig-sig-old">${escapeHtml(r.detailOld)}</div>`;
      }

      const links = [];
      if (r.fromLoc && r.fromLoc.file) {
        const url = buildSourceUrl(r.fromLoc.file, r.fromLoc.line);
        links.push(`<button type="button" class="cmp-link-btn" data-open-ver="${escapeHtml(fromVer)}" data-open-url="${escapeHtml(url)}">${escapeHtml(fromVer)}</button>`);
      }
      if (r.toLoc && r.toLoc.file) {
        const url = buildSourceUrl(r.toLoc.file, r.toLoc.line);
        links.push(`<button type="button" class="cmp-link-btn" data-open-ver="${escapeHtml(toVer)}" data-open-url="${escapeHtml(url)}">${escapeHtml(toVer)}</button>`);
      }

      return `
        <tr>
          <td><code>${escapeHtml(r.symbol)}</code></td>
          <td><span class="mig-sub-pill">${escapeHtml(r.sub)}</span></td>
          <td>${renderChangeBadge(r.change)}</td>
          <td>${formatStandardBadge(r.st, r.cl, r.dep)}</td>
          <td style="font-family:var(--font-mono); font-size:0.76rem;">${detailHtml}</td>
          <td><div class="cmp-actions-cell">${links.join('')}</div></td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('[data-open-ver]').forEach((btn) => {
      btn.addEventListener('click', () => {
        openInVersion(btn.getAttribute('data-open-ver'), btn.getAttribute('data-open-url'));
      });
    });
  }

  document.addEventListener('DOMContentLoaded', () => {
    const versions = getManifestVersions();
    const fromSel = document.getElementById('cmp-from');
    const toSel = document.getElementById('cmp-to');
    const searchInput = document.getElementById('cmp-search');
    const params = getQueryParams();

    if (fromSel && toSel && versions.length > 0) {
      const optionsHtml = versions.map((v) =>
        `<option value="${escapeHtml(v.id)}">${escapeHtml(v.label || v.shortLabel || v.id)}</option>`
      ).join('');
      fromSel.innerHTML = optionsHtml;
      toSel.innerHTML = optionsHtml;

      const validIds = new Set(versions.map((v) => v.id));
      fromSel.value = validIds.has(params.from) ? params.from : (validIds.has('uvm-1.2') ? 'uvm-1.2' : versions[0].id);
      toSel.value = validIds.has(params.to) ? params.to : (validIds.has('2020-3.2') ? '2020-3.2' : versions[versions.length - 1].id);
    }

    if (params.entity && ['classes', 'methods', 'macros'].includes(params.entity)) {
      activeEntity = params.entity;
    }
    if (searchInput && params.q) {
      searchInput.value = params.q;
    }

    function onPairChanged() {
      showAllRows = false;
      const diff = computeDiff(fromSel.value, toSel.value);
      if (diff) updateSubsystemOptions(diff.subsystems);
      renderTable();
    }

    if (fromSel) fromSel.addEventListener('change', onPairChanged);
    if (toSel) toSel.addEventListener('change', onPairChanged);

    const swapBtn = document.getElementById('cmp-swap');
    if (swapBtn && fromSel && toSel) {
      swapBtn.addEventListener('click', () => {
        const tmp = fromSel.value;
        fromSel.value = toSel.value;
        toSel.value = tmp;
        onPairChanged();
      });
    }

    document.querySelectorAll('.cmp-preset-btn[data-preset-from]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const f = btn.getAttribute('data-preset-from');
        const t = btn.getAttribute('data-preset-to');
        if (fromSel && toSel && f && t) {
          fromSel.value = f;
          toSel.value = t;
          onPairChanged();
        }
      });
    });

    document.querySelectorAll('.cmp-kpi-card[data-entity]').forEach((card) => {
      card.addEventListener('click', () => {
        activeEntity = card.getAttribute('data-entity') || 'classes';
        showAllRows = false;
        renderTable();
      });
    });

    if (searchInput) {
      searchInput.addEventListener('input', () => {
        showAllRows = false;
        renderTable();
      });
    }

    const regexBtn = document.getElementById('cmp-regex');
    if (regexBtn) {
      regexBtn.addEventListener('click', () => {
        regexEnabled = !regexEnabled;
        regexBtn.classList.toggle('active', regexEnabled);
        showAllRows = false;
        renderTable();
      });
    }

    ['cmp-subsystem', 'cmp-change', 'cmp-standard'].forEach((id) => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener('change', () => {
          showAllRows = false;
          renderTable();
        });
      }
    });

    const showAllBtn = document.getElementById('cmp-show-all-btn');
    if (showAllBtn) {
      showAllBtn.addEventListener('click', () => {
        showAllRows = true;
        renderTable();
      });
    }

    const migBtn = document.getElementById('cmp-open-migration');
    if (migBtn) {
      migBtn.addEventListener('click', () => {
        if (!postToParent({ type: 'openMigrationGuide' })) {
          window.location.href = 'migration_guide.html';
        }
      });
    }

    onPairChanged();
  });

  window.addEventListener('message', (e) => {
    if (e.source !== window && e.source !== window.parent) return;
    if (e.data && typeof e.data === 'object' && e.data.theme) {
      applyTheme(e.data.theme);
    }
  });

  window.addEventListener('storage', (e) => {
    if (e.key === 'theme' && e.newValue) {
      applyTheme(e.newValue);
    }
  });
})();
