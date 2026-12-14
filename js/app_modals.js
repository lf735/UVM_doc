/**
 * UVM 1.2 Interactive Documentation - Image Zoom Lightbox Modal Controller
 * Exposed via window.UvmImageModal (and window.openImageZoomModal / window.closeImageZoomModal).
 * Local file:// compatible (classic IIFE).
 */
(function (global) {
  'use strict';

  function initImageModal() {
    const imageZoomModal = document.getElementById('image-zoom-modal');
    const imageModalTitle = document.getElementById('image-modal-title');
    const imageModalImg = document.getElementById('image-modal-img');
    const imageModalViewport = document.getElementById('image-modal-viewport');
    const imageModalStage = document.getElementById('image-modal-stage');
    const imageZoomLevel = document.getElementById('image-zoom-level');
    const imageZoomInBtn = document.getElementById('image-zoom-in');
    const imageZoomOutBtn = document.getElementById('image-zoom-out');
    const imageZoomFitBtn = document.getElementById('image-zoom-fit');
    const imageZoomActualBtn = document.getElementById('image-zoom-actual');
    const imageModalCloseBtn = document.getElementById('image-modal-close');

    let currentZoom = 1.0;
    let fitZoom = 1.0;
    let panX = 0;
    let panY = 0;
    let isPanning = false;
    let panStartX = 0;
    let panStartY = 0;
    let animTimer = null;
    let isVectorSvg = false;
    let baseNaturalW = 0;
    let baseNaturalH = 0;

    // Multi-touch / Pointer Events state
    const activePointers = new Map();
    let pinchStartDist = 0;
    let pinchStartZoom = 1.0;
    let pinchLastMidX = 0;
    let pinchLastMidY = 0;
    let lastTapTime = 0;
    let lastTapX = 0;
    let lastTapY = 0;
    let pointerMoved = false;
    let downX = 0;
    let downY = 0;

    function setStageAnimated(enabled) {
      if (!imageModalStage) return;
      clearTimeout(animTimer);
      if (enabled) {
        imageModalStage.classList.add('is-animated');
        animTimer = setTimeout(() => {
          if (imageModalStage) imageModalStage.classList.remove('is-animated');
        }, 240);
      } else {
        imageModalStage.classList.remove('is-animated');
      }
    }

    function updateImageTransform() {
      if (!imageModalStage) return;
      if (isVectorSvg && imageModalImg && baseNaturalW > 0 && baseNaturalH > 0) {
        imageModalImg.style.width = `${Math.round(baseNaturalW * currentZoom)}px`;
        imageModalImg.style.height = `${Math.round(baseNaturalH * currentZoom)}px`;
        imageModalStage.style.transform = `translate3d(${panX}px, ${panY}px, 0)`;
      } else {
        if (imageModalImg) {
          imageModalImg.style.width = '';
          imageModalImg.style.height = '';
        }
        imageModalStage.style.transform = `translate3d(${panX}px, ${panY}px, 0) scale(${currentZoom})`;
      }
      if (imageZoomLevel) {
        imageZoomLevel.textContent = `${Math.round(currentZoom * 100)}%`;
      }
    }

    function setZoom(newZoom, centerX = null, centerY = null, animate = false) {
      const clamped = Math.max(0.2, Math.min(5.0, newZoom));
      if (centerX !== null && centerY !== null && imageModalViewport) {
        const rect = imageModalViewport.getBoundingClientRect();
        const vx = centerX - rect.left - rect.width / 2;
        const vy = centerY - rect.top - rect.height / 2;
        const ratio = clamped / currentZoom;
        panX = vx - (vx - panX) * ratio;
        panY = vy - (vy - panY) * ratio;
      }
      currentZoom = clamped;
      setStageAnimated(animate);
      updateImageTransform();
    }

    function fitImageToViewport(animate = false) {
      if (!imageModalImg || !imageModalViewport) return;
      const vpW = imageModalViewport.clientWidth;
      const vpH = imageModalViewport.clientHeight;
      if (!vpW || !vpH) return;

      imageModalImg.style.width = '';
      imageModalImg.style.height = '';
      baseNaturalW = imageModalImg.naturalWidth || 600;
      baseNaturalH = imageModalImg.naturalHeight || 400;

      const cardW = imageModalImg.offsetWidth || (baseNaturalW + 40);
      const cardH = imageModalImg.offsetHeight || (baseNaturalH + 40);

      const isCompact = vpW <= 640;
      const padX = isCompact ? 24 : 64;
      const padY = isCompact ? 88 : 108;
      const availW = Math.max(100, vpW - padX);
      const availH = Math.max(100, vpH - padY);

      const scaleX = availW / cardW;
      const scaleY = availH / cardH;
      let targetScale = Math.min(scaleX, scaleY);
      if (targetScale > 1.5) targetScale = 1.5;
      if (targetScale < 0.2) targetScale = 0.2;

      fitZoom = targetScale;
      currentZoom = targetScale;
      panX = 0;
      panY = 0;
      setStageAnimated(animate);
      updateImageTransform();
    }

    function resetActualZoom(animate = true) {
      currentZoom = 1.0;
      panX = 0;
      panY = 0;
      setStageAnimated(animate);
      updateImageTransform();
    }

    function openImageZoomModal(src, title) {
      if (!imageZoomModal || !imageModalImg) return;
      const diagramTitle = title || 'UVM Diagram';
      if (imageModalTitle) {
        imageModalTitle.textContent = diagramTitle;
      }
      isVectorSvg = /^data:image\/svg\+xml/i.test(src || '') || /\.svg(\?|#|$)/i.test((src || '').split('?')[0]);
      baseNaturalW = 0;
      baseNaturalH = 0;
      imageModalImg.style.width = '';
      imageModalImg.style.height = '';
      activePointers.clear();
      isPanning = false;
      setStageAnimated(false);

      imageZoomModal.style.display = 'flex';
      imageZoomModal.style.pointerEvents = 'auto';
      void imageZoomModal.offsetWidth;
      imageZoomModal.classList.add('open');
      imageZoomModal.setAttribute('aria-hidden', 'false');
      if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
        global.UvmAppUtils.syncModalBackgroundInert();
      }

      imageModalImg.onload = () => {
        fitImageToViewport(false);
      };
      imageModalImg.src = src;
      if (imageModalImg.complete && imageModalImg.naturalWidth > 0) {
        fitImageToViewport(false);
      }
    }

    function closeImageZoomModal() {
      if (!imageZoomModal) return;
      imageZoomModal.classList.remove('open');
      imageZoomModal.setAttribute('aria-hidden', 'true');
      imageZoomModal.style.pointerEvents = 'none';
      imageZoomModal.style.display = 'none';
      if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
        global.UvmAppUtils.syncModalBackgroundInert();
      }
      isPanning = false;
      activePointers.clear();
      setStageAnimated(false);
      if (imageModalViewport) {
        imageModalViewport.classList.remove('is-dragging');
      }
      if (document.activeElement && imageZoomModal.contains(document.activeElement)) {
        document.activeElement.blur();
      }
      isVectorSvg = false;
      baseNaturalW = 0;
      baseNaturalH = 0;
      if (imageModalImg) {
        imageModalImg.style.width = '';
        imageModalImg.style.height = '';
        imageModalImg.src = '';
      }
    }

    function handleKeydown(e) {
      if (!imageZoomModal || !imageZoomModal.classList.contains('open')) return false;
      if (e.key === 'Escape') {
        e.preventDefault();
        closeImageZoomModal();
        return true;
      }
      if (e.key === '+' || e.key === '=') {
        e.preventDefault();
        setZoom(currentZoom * 1.25, null, null, true);
        return true;
      }
      if (e.key === '-' || e.key === '_') {
        e.preventDefault();
        setZoom(currentZoom * 0.8, null, null, true);
        return true;
      }
      if (e.key === '0') {
        e.preventDefault();
        fitImageToViewport(true);
        return true;
      }
      if (e.key === '1') {
        e.preventDefault();
        resetActualZoom(true);
        return true;
      }
      return false;
    }

    if (imageZoomInBtn) {
      imageZoomInBtn.addEventListener('click', () => setZoom(currentZoom * 1.25, null, null, true));
    }
    if (imageZoomOutBtn) {
      imageZoomOutBtn.addEventListener('click', () => setZoom(currentZoom * 0.8, null, null, true));
    }
    if (imageZoomFitBtn) {
      imageZoomFitBtn.addEventListener('click', () => fitImageToViewport(true));
    }
    if (imageZoomLevel) {
      imageZoomLevel.addEventListener('click', () => fitImageToViewport(true));
    }
    if (imageZoomActualBtn) {
      imageZoomActualBtn.addEventListener('click', () => resetActualZoom(true));
    }
    if (imageModalCloseBtn) {
      imageModalCloseBtn.addEventListener('click', closeImageZoomModal);
    }
    if (imageZoomModal) {
      imageZoomModal.addEventListener('click', (e) => {
        if (e.target === imageZoomModal) {
          closeImageZoomModal();
        }
      });
    }

    if (imageModalViewport) {
      imageModalViewport.addEventListener('wheel', (e) => {
        e.preventDefault();
        const factor = e.deltaY < 0 ? 1.15 : 0.87;
        setZoom(currentZoom * factor, e.clientX, e.clientY, false);
      }, { passive: false });

      function getPinchMetrics() {
        const pts = Array.from(activePointers.values());
        const dx = pts[1].x - pts[0].x;
        const dy = pts[1].y - pts[0].y;
        return {
          dist: Math.hypot(dx, dy),
          midX: (pts[0].x + pts[1].x) / 2,
          midY: (pts[0].y + pts[1].y) / 2
        };
      }

      imageModalViewport.addEventListener('pointerdown', (e) => {
        if (e.target.closest('.image-modal-toolbar') || e.target.closest('.image-modal-header')) return;
        if (e.button !== undefined && e.button !== 0 && e.pointerType === 'mouse') return;

        setStageAnimated(false);
        activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
        try {
          imageModalViewport.setPointerCapture(e.pointerId);
        } catch (err) { }

        if (activePointers.size === 1) {
          isPanning = true;
          pointerMoved = false;
          downX = e.clientX;
          downY = e.clientY;
          panStartX = e.clientX - panX;
          panStartY = e.clientY - panY;
          imageModalViewport.classList.add('is-dragging');
        } else if (activePointers.size === 2) {
          isPanning = false;
          pointerMoved = true;
          const m = getPinchMetrics();
          pinchStartDist = Math.max(10, m.dist);
          pinchStartZoom = currentZoom;
          pinchLastMidX = m.midX;
          pinchLastMidY = m.midY;
        }
      });

      imageModalViewport.addEventListener('pointermove', (e) => {
        if (!activePointers.has(e.pointerId)) return;
        activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

        if (activePointers.size === 2) {
          const m = getPinchMetrics();
          const targetZoom = pinchStartZoom * (m.dist / pinchStartDist);
          panX += m.midX - pinchLastMidX;
          panY += m.midY - pinchLastMidY;
          pinchLastMidX = m.midX;
          pinchLastMidY = m.midY;
          setZoom(targetZoom, m.midX, m.midY, false);
          return;
        }

        if (activePointers.size === 1 && isPanning) {
          if (Math.hypot(e.clientX - downX, e.clientY - downY) > 6) {
            pointerMoved = true;
          }
          panX = e.clientX - panStartX;
          panY = e.clientY - panStartY;
          updateImageTransform();
        }
      });

      function handlePointerEnd(e) {
        if (!activePointers.has(e.pointerId)) return;
        activePointers.delete(e.pointerId);
        try {
          if (imageModalViewport.hasPointerCapture(e.pointerId)) {
            imageModalViewport.releasePointerCapture(e.pointerId);
          }
        } catch (err) { }

        if (activePointers.size === 1) {
          const [remaining] = activePointers.values();
          isPanning = true;
          panStartX = remaining.x - panX;
          panStartY = remaining.y - panY;
          return;
        }

        isPanning = false;
        imageModalViewport.classList.remove('is-dragging');

        // Double-tap support for touch / pen (mouse double-click handled by dblclick)
        if (e.pointerType !== 'mouse' && !pointerMoved && activePointers.size === 0) {
          const now = Date.now();
          if (now - lastTapTime < 300 && Math.hypot(e.clientX - lastTapX, e.clientY - lastTapY) < 28) {
            lastTapTime = 0;
            if (Math.abs(currentZoom - fitZoom) < 0.1 || currentZoom <= 1.1) {
              setZoom(Math.max(2.0, fitZoom * 2.0), e.clientX, e.clientY, true);
            } else {
              fitImageToViewport(true);
            }
          } else {
            lastTapTime = now;
            lastTapX = e.clientX;
            lastTapY = e.clientY;
          }
        }
      }

      imageModalViewport.addEventListener('pointerup', handlePointerEnd);
      imageModalViewport.addEventListener('pointercancel', handlePointerEnd);

      imageModalViewport.addEventListener('dblclick', (e) => {
        if (e.target.closest('.image-modal-toolbar') || e.target.closest('.image-modal-header')) return;
        if (Math.abs(currentZoom - fitZoom) < 0.1 || currentZoom <= 1.1) {
          setZoom(Math.max(2.0, fitZoom * 2.0), e.clientX, e.clientY, true);
        } else {
          fitImageToViewport(true);
        }
      });

      window.addEventListener('resize', () => {
        if (imageZoomModal && imageZoomModal.classList.contains('open')) {
          if (Math.abs(currentZoom - fitZoom) < 0.05) {
            fitImageToViewport(false);
          }
        }
      });
    }

    global.openImageZoomModal = openImageZoomModal;
    global.closeImageZoomModal = closeImageZoomModal;

    return {
      open: openImageZoomModal,
      close: closeImageZoomModal,
      handleKeydown: handleKeydown
    };
  }

  global.UvmImageModal = {
    init: initImageModal
  };

  function initSearchModals(options) {
    const opts = options || {};
    const escapeHtml = (global.UvmAppUtils && global.UvmAppUtils.escapeHtml) || (s => String(s || ''));
    const aiConsentModal = document.getElementById('ai-consent-modal');
    const aiConsentModelList = document.getElementById('ai-consent-model-list');
    const aiConsentConfirm = document.getElementById('ai-consent-confirm');
    const searchSettingsModal = document.getElementById('search-settings-modal');
    const settingsModelList = document.getElementById('settings-model-list');
    const settingsCacheStatus = document.getElementById('settings-cache-status');
    const settingsToggleHybrid = document.getElementById('settings-toggle-hybrid');
    const settingsToggleAutoSemantic = document.getElementById('settings-toggle-auto-semantic');
    const settingsModeConsolidated = document.getElementById('settings-mode-consolidated');
    const settingsModeMixed = document.getElementById('settings-mode-mixed');
    const searchSettingsDone = document.getElementById('search-settings-done');
    const searchInput = document.getElementById('modal-search-input');

    function renderStarRating(rating) {
      let stars = '';
      for (let i = 1; i <= 5; i++) {
        stars += i <= rating ? '★' : '☆';
      }
      return stars;
    }

    function renderAiModelList(container, isConsent) {
      if (!container || !global.UVMRagEngine) return;
      const models = global.UVMRagEngine.models || [];
      const currentId = global.UVMRagEngine.currentModelId;
      let html = '';

      models.forEach(m => {
        const isSelected = m.id === currentId;
        const recBadge = m.recommended ? `<span class="ai-badge-rec">Recommended</span>` : '';
        const radioName = isConsent ? 'consent-model-radio' : 'settings-model-radio';
        html += `
            <label class="ai-model-card ${isSelected ? 'selected' : ''}" data-model-id="${m.id}" tabindex="0" role="radio" aria-checked="${isSelected}">
              <input type="radio" name="${radioName}" value="${m.id}" class="ai-model-radio" ${isSelected ? 'checked' : ''}>
              <div class="ai-model-info">
                <div class="ai-model-header">
                  <span class="ai-model-name">${escapeHtml(m.name)}</span>
                  ${recBadge}
                </div>
                <div class="ai-model-desc">${escapeHtml(m.description)}</div>
                <div class="ai-model-metrics">
                  <span class="ai-metric-item"><strong>Speed:</strong> <span class="ai-stars">${renderStarRating(m.speedRating)}</span></span>
                  <span class="ai-metric-item"><strong>Accuracy:</strong> <span class="ai-stars">${renderStarRating(m.accuracyRating)}</span></span>
                  <span class="ai-metric-item"><strong>Size:</strong> ${escapeHtml(m.downloadSize)} (${escapeHtml(m.ramUsage)})</span>
                </div>
              </div>
            </label>
          `;
      });

      container.innerHTML = html;

      container.querySelectorAll('.ai-model-card').forEach(card => {
        const selectCard = () => {
          container.querySelectorAll('.ai-model-card').forEach(c => {
            c.classList.remove('selected');
            c.setAttribute('aria-checked', 'false');
          });
          card.classList.add('selected');
          card.setAttribute('aria-checked', 'true');
          const radio = card.querySelector('input[type="radio"]');
          if (radio) radio.checked = true;
          const modelId = card.getAttribute('data-model-id');
          global.UVMRagEngine.setModel(modelId);
          if (opts.onModelChange) opts.onModelChange(modelId);
        };

        card.addEventListener('click', selectCard);
        card.addEventListener('keydown', (e) => {
          if (e.key === ' ' || e.key === 'Enter') {
            e.preventDefault();
            selectCard();
          }
        });
      });
    }

    function updateCacheStatusUI() {
      if (!settingsCacheStatus || !global.UVMRagEngine) return;
      global.UVMRagEngine.getCacheInfo().then(({ count, sizeMB }) => {
        if (settingsCacheStatus) {
          settingsCacheStatus.textContent = sizeMB > 0
            ? `Cached models storage: ~${sizeMB} MB (${count} files cached)`
            : 'No cached models';
        }
      }).catch(() => {
        if (settingsCacheStatus) settingsCacheStatus.textContent = 'Cache status unavailable';
      });
    }

    function openAiConsentModal() {
      if (!aiConsentModal) return;
      renderAiModelList(aiConsentModelList, true);
      aiConsentModal.style.display = 'flex';
      if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
        global.UvmAppUtils.syncModalBackgroundInert();
      }
      if (aiConsentConfirm) aiConsentConfirm.focus();
    }

    function closeAiConsentModal() {
      if (!aiConsentModal) return;
      aiConsentModal.style.display = 'none';
      if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
        global.UvmAppUtils.syncModalBackgroundInert();
      }
      if (searchInput) searchInput.focus();
    }

    function openSearchSettingsModal() {
      if (!searchSettingsModal) return;
      renderAiModelList(settingsModelList, false);
      if (settingsToggleHybrid && global.UVMRagEngine) {
        settingsToggleHybrid.checked = global.UVMRagEngine.isHybrid;
      }
      if (settingsToggleAutoSemantic && global.UVMRagEngine) {
        settingsToggleAutoSemantic.checked = global.UVMRagEngine.isAutoSemantic;
      }
      if (global.UVMRagEngine) {
        const mode = global.UVMRagEngine.displayMode;
        if (settingsModeConsolidated) settingsModeConsolidated.checked = (mode !== 'mixed');
        if (settingsModeMixed) settingsModeMixed.checked = (mode === 'mixed');
      }
      updateCacheStatusUI();
      searchSettingsModal.style.display = 'flex';
      if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
        global.UvmAppUtils.syncModalBackgroundInert();
      }
      if (searchSettingsDone) searchSettingsDone.focus();
    }

    function closeSearchSettingsModal() {
      if (!searchSettingsModal) return;
      searchSettingsModal.style.display = 'none';
      if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
        global.UvmAppUtils.syncModalBackgroundInert();
      }
      if (searchInput) searchInput.focus();
    }

    return {
      updateCacheStatusUI: updateCacheStatusUI,
      openAiConsentModal: openAiConsentModal,
      closeAiConsentModal: closeAiConsentModal,
      openSearchSettingsModal: openSearchSettingsModal,
      closeSearchSettingsModal: closeSearchSettingsModal
    };
  }

  global.UvmSearchModals = {
    init: initSearchModals
  };

  function initBugReportModal(options) {
    const opts = options || {};
    const modal = document.getElementById('bug-report-modal');
    const closeBtn = document.getElementById('bug-report-close');
    const categoryEl = document.getElementById('bug-category');
    const categoryBtn = document.getElementById('bug-category-btn');
    const categoryBtnContent = document.getElementById('bug-category-btn-content');
    const categoryMenu = document.getElementById('bug-category-menu');
    const summaryEl = document.getElementById('bug-summary');
    const descEl = document.getElementById('bug-description');
    const infoBtn = document.getElementById('bug-info-btn');
    const includeCtxEl = document.getElementById('bug-include-context');
    const statusEl = document.getElementById('bug-report-status');
    let infoPopoverEl = null;
    let infoHideTimer = null;
    const copyBtn = document.getElementById('bug-copy-btn');
    const submitBtn = document.getElementById('bug-submit-btn');
    const dropzoneEl = document.getElementById('bug-screenshot-dropzone');
    const fileInputEl = document.getElementById('bug-screenshot-input');
    const browseBtn = document.getElementById('bug-screenshot-browse');
    const screenshotListEl = document.getElementById('bug-screenshot-list');
    const captureBtn = document.getElementById('bug-screenshot-capture');
    const captureBar = document.getElementById('bug-capture-bar');
    const captureNowBtn = document.getElementById('bug-capture-now-btn');
    const captureCancelBtn = document.getElementById('bug-capture-cancel-btn');
    const annotatorWrap = document.getElementById('bug-annotator-wrap');
    const annCanvas = document.getElementById('bug-ann-canvas');
    const annTextInput = document.getElementById('bug-ann-text-input');
    const annUndoBtn = document.getElementById('bug-ann-undo');
    const annDeleteBtn = document.getElementById('bug-ann-delete');
    const annClearBtn = document.getElementById('bug-ann-clear');
    const annFillBtn = document.getElementById('bug-ann-fill-toggle');
    const annFillColorEl = document.getElementById('bug-ann-fill-color');
    const annCancelBtn = document.getElementById('bug-ann-cancel');
    const annApplyBtn = document.getElementById('bug-ann-apply');
    const REPO_ISSUES_URL = 'https://github.com/lf735/UVM_doc/issues/new';
    let lastTriggerEl = null;
    let attachedItems = [];
    let annotatingIndex = -1;
    let annBaseImage = null;
    let annStrokes = [];
    let annTool = 'arrow';
    let annColor = '#ea4335';
    let annFilled = false;
    let annFillColor = '#202124';
    let annDraft = null;
    let annPendingTextPos = null;
    let annSelectedIndex = -1;
    let annEditIndex = -1;
    let annDragState = null;
    let annHistory = [];

    function pushAnnHistory() {
      annHistory.push(JSON.stringify(annStrokes));
      if (annHistory.length > 50) annHistory.shift();
    }

    function undoAnnotator() {
      if (annHistory.length === 0) return;
      try {
        annStrokes = JSON.parse(annHistory.pop());
      } catch (e) {
        annStrokes = [];
      }
      annSelectedIndex = -1;
      redrawAnnotator(null);
    }

    function getCategoryMeta(val) {
      switch (val) {
        case 'bug:docs':
          return { label: 'bug', tag: '[Docs]', prefix: 'Bug' };
        case 'bug:link':
          return { label: 'bug', tag: '[Broken Link]', prefix: 'Bug' };
        case 'bug:source':
          return { label: 'bug', tag: '[Source Viewer]', prefix: 'Bug' };
        case 'bug:search':
          return { label: 'bug', tag: '[Search / RAG]', prefix: 'Bug' };
        case 'bug:ui':
          return { label: 'bug', tag: '[UI / Theme]', prefix: 'Bug' };
        case 'enhancement':
          return { label: 'enhancement', tag: '[Feature]', prefix: 'Enhancement' };
        default:
          return { label: 'bug', tag: '[Bug]', prefix: 'Bug' };
      }
    }

    function formatContextText() {
      const ctx = typeof opts.getContext === 'function' ? opts.getContext() : {};
      const lines = [
        '- UVM Version: ' + (ctx.versionId || 'uvm-1.2'),
        '- Route: ' + (ctx.hash || '#/home'),
        '- View Mode: ' + (ctx.mode || 'docs'),
        '- Doc Page: ' + (ctx.docUrl || 'home.html')
      ];
      if (ctx.mode === 'split' || ctx.mode === 'source') {
        lines.push('- Source Page: ' + (ctx.srcUrl || 'none'));
      }
      lines.push('- Theme: ' + (ctx.theme || 'light'));
      lines.push('- Viewport: ' + (ctx.viewport || (window.innerWidth + 'x' + window.innerHeight)));
      lines.push('- User-Agent: ' + (navigator.userAgent || 'unknown'));
      return lines.join('\n');
    }

    function hideInfoPopover() {
      if (infoHideTimer) {
        clearTimeout(infoHideTimer);
        infoHideTimer = null;
      }
      if (infoPopoverEl) {
        infoPopoverEl.classList.remove('is-visible');
      }
    }

    function showInfoPopover() {
      if (!infoBtn) return;
      if (infoHideTimer) {
        clearTimeout(infoHideTimer);
        infoHideTimer = null;
      }
      if (!infoPopoverEl) {
        infoPopoverEl = document.createElement('div');
        infoPopoverEl.className = 'uvm-badge-popover';
        infoPopoverEl.setAttribute('role', 'tooltip');
        infoPopoverEl.addEventListener('mouseenter', () => {
          if (infoHideTimer) {
            clearTimeout(infoHideTimer);
            infoHideTimer = null;
          }
        });
        infoPopoverEl.addEventListener('mouseleave', () => {
          infoHideTimer = setTimeout(hideInfoPopover, 160);
        });
        document.body.appendChild(infoPopoverEl);
      }
      infoPopoverEl.innerHTML =
        '<div class="uvm-badge-popover-title">How it works</div>' +
        '<div class="uvm-badge-popover-body">Fill in the details below to open a pre-filled issue on ' +
        '<a href="https://github.com/lf735/UVM_doc/issues" target="_blank" rel="noopener noreferrer">GitHub</a>.</div>';

      infoPopoverEl.classList.remove('is-visible', 'is-below');
      infoPopoverEl.style.left = '-9999px';
      infoPopoverEl.style.top = '-9999px';

      const rect = infoBtn.getBoundingClientRect();
      const popRect = infoPopoverEl.getBoundingClientRect();
      let left = rect.right - popRect.width;
      left = Math.max(8, Math.min(left, window.innerWidth - popRect.width - 8));
      let top = rect.bottom + 8;
      infoPopoverEl.classList.add('is-below');
      if (top + popRect.height > window.innerHeight - 8 && rect.top - popRect.height - 8 >= 8) {
        top = rect.top - popRect.height - 8;
        infoPopoverEl.classList.remove('is-below');
      }
      infoPopoverEl.style.left = Math.round(left) + 'px';
      infoPopoverEl.style.top = Math.round(top) + 'px';
      requestAnimationFrame(() => {
        if (infoPopoverEl) infoPopoverEl.classList.add('is-visible');
      });
    }

    function refreshContextPreview() {
      // Context is captured dynamically when building the GitHub issue payload.
    }

    function buildIssuePayload() {
      const catVal = categoryEl ? categoryEl.value : 'bug:docs';
      const meta = getCategoryMeta(catVal);
      const rawTitle = summaryEl ? summaryEl.value.trim() : '';
      const rawDesc = descEl ? descEl.value.trim() : '';
      const title = rawTitle ? (meta.tag + ' ' + rawTitle) : (meta.tag + ' Issue report');

      const sections = [
        '### Description',
        rawDesc || '_No additional details provided._'
      ];
      if (attachedItems.length > 0) {
        sections.push(
          '',
          attachedItems.length > 1 ? '### Screenshots' : '### Screenshot',
          attachedItems.length > 1
            ? '<!-- Paste the combined screenshots image here (Ctrl+V) -->'
            : '<!-- Paste your screenshot here (Ctrl+V) -->'
        );
      }
      if (!includeCtxEl || includeCtxEl.checked) {
        sections.push('', '### Environment Context', formatContextText());
      }
      const body = sections.join('\n');
      return { title: title, label: meta.label, body: body };
    }

    function setStatus(msg, isError) {
      if (!statusEl) return;
      statusEl.textContent = msg || '';
      statusEl.classList.toggle('is-error', Boolean(isError));
    }

    function renderScreenshotList() {
      if (!screenshotListEl) return;
      if (attachedItems.length === 0) {
        screenshotListEl.style.display = 'none';
        screenshotListEl.innerHTML = '';
        return;
      }
      const esc = (global.UvmAppUtils && global.UvmAppUtils.escapeHtml) || (s => String(s || ''));
      screenshotListEl.style.display = 'grid';
      screenshotListEl.innerHTML = attachedItems.map((item, idx) => {
        const kb = Math.max(1, Math.round(item.file.size / 1024));
        return (
          '<div class="bug-screenshot-item" data-shot-idx="' + idx + '">' +
            '<img class="bug-screenshot-preview-img" src="' + esc(item.objectUrl) + '" alt="' + esc(item.name) + '">' +
            '<div class="bug-screenshot-preview-meta">' +
              '<span class="bug-screenshot-name" title="' + esc(item.name) + '">' + esc(item.name) + ' (' + kb + ' KB)</span>' +
              '<div class="bug-screenshot-actions">' +
                '<button type="button" class="bug-shot-icon-btn is-primary" data-shot-action="annotate" data-shot-idx="' + idx + '" title="Annotate" aria-label="Annotate screenshot">' +
                  '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
                    '<path d="M12 20h9" />' +
                    '<path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />' +
                  '</svg>' +
                '</button>' +
                '<button type="button" class="bug-shot-icon-btn" data-shot-action="copy" data-shot-idx="' + idx + '" title="Copy image" aria-label="Copy screenshot">' +
                  '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
                    '<rect x="9" y="9" width="13" height="13" rx="2" ry="2" />' +
                    '<path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />' +
                  '</svg>' +
                '</button>' +
                '<button type="button" class="bug-shot-icon-btn is-danger" data-shot-action="remove" data-shot-idx="' + idx + '" title="Remove" aria-label="Remove screenshot">' +
                  '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
                    '<polyline points="3 6 5 6 21 6" />' +
                    '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />' +
                    '<path d="M10 11v6" />' +
                    '<path d="M14 11v6" />' +
                  '</svg>' +
                '</button>' +
              '</div>' +
            '</div>' +
          '</div>'
        );
      }).join('');
    }

    function addScreenshot(file) {
      if (!file || !file.type || !file.type.startsWith('image/')) {
        setStatus('Please select valid image files (PNG, JPG, GIF, WebP).', true);
        return -1;
      }
      const objectUrl = URL.createObjectURL(file);
      const name = file.name || ('screenshot-' + (attachedItems.length + 1) + '.png');
      attachedItems.push({ file: file, objectUrl: objectUrl, name: name });
      renderScreenshotList();
      setStatus(attachedItems.length + ' screenshot(s) attached.', false);
      return attachedItems.length - 1;
    }

    function updateScreenshot(idx, file) {
      if (idx < 0 || idx >= attachedItems.length || !file) return;
      try { URL.revokeObjectURL(attachedItems[idx].objectUrl); } catch (e) { }
      attachedItems[idx] = {
        file: file,
        objectUrl: URL.createObjectURL(file),
        name: file.name || attachedItems[idx].name
      };
      renderScreenshotList();
    }

    function removeScreenshot(idx) {
      if (idx < 0 || idx >= attachedItems.length) return;
      try { URL.revokeObjectURL(attachedItems[idx].objectUrl); } catch (e) { }
      attachedItems.splice(idx, 1);
      renderScreenshotList();
      setStatus(attachedItems.length ? (attachedItems.length + ' screenshot(s) remaining.') : '', false);
    }

    function clearScreenshots() {
      attachedItems.forEach((item) => {
        try { URL.revokeObjectURL(item.objectUrl); } catch (e) { }
      });
      attachedItems = [];
      if (fileInputEl) fileInputEl.value = '';
      renderScreenshotList();
      setStatus('', false);
    }

    function toPngBlob(file) {
      if (file.type === 'image/png') return Promise.resolve(file);
      return new Promise((resolve, reject) => {
        const img = new Image();
        const url = URL.createObjectURL(file);
        img.onload = () => {
          try {
            const canvas = document.createElement('canvas');
            canvas.width = img.naturalWidth || img.width;
            canvas.height = img.naturalHeight || img.height;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(img, 0, 0);
            canvas.toBlob((blob) => {
              URL.revokeObjectURL(url);
              if (blob) resolve(blob);
              else reject(new Error('PNG conversion failed'));
            }, 'image/png');
          } catch (err) {
            URL.revokeObjectURL(url);
            reject(err);
          }
        };
        img.onerror = () => {
          URL.revokeObjectURL(url);
          reject(new Error('Image load failed'));
        };
        img.src = url;
      });
    }

    async function mergeScreenshotsToPngBlob(items) {
      if (!items || items.length === 0) return null;
      if (items.length === 1) return toPngBlob(items[0].file);
      const loaded = await Promise.all(items.map((item) => new Promise((resolve, reject) => {
        const img = new Image();
        const url = URL.createObjectURL(item.file);
        img.onload = () => {
          URL.revokeObjectURL(url);
          resolve(img);
        };
        img.onerror = () => {
          URL.revokeObjectURL(url);
          reject(new Error('Failed to load image'));
        };
        img.src = url;
      })));

      const gap = 24;
      const labelH = 26;
      const maxW = Math.min(1600, Math.max.apply(null, loaded.map((im) => im.naturalWidth || im.width || 800)));
      const scaled = loaded.map((im) => {
        const w = im.naturalWidth || im.width || 800;
        const h = im.naturalHeight || im.height || 450;
        const ratio = w > maxW ? (maxW / w) : 1;
        return { img: im, w: Math.round(w * ratio), h: Math.round(h * ratio) };
      });
      const totalH = scaled.reduce((acc, s, idx) => acc + labelH + s.h + (idx < scaled.length - 1 ? gap : 0), 0);

      const canvas = document.createElement('canvas');
      canvas.width = maxW;
      canvas.height = totalH;
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#18191b';
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      let y = 0;
      scaled.forEach((s, idx) => {
        ctx.fillStyle = '#242629';
        ctx.fillRect(0, y, maxW, labelH);
        ctx.fillStyle = '#e8eaed';
        ctx.font = 'bold 13px sans-serif';
        ctx.fillText('#' + (idx + 1) + ' — ' + (items[idx].name || 'Screenshot'), 10, y + 17);
        y += labelH;
        const x = Math.round((maxW - s.w) / 2);
        ctx.drawImage(s.img, x, y, s.w, s.h);
        y += s.h + gap;
      });

      return new Promise((resolve, reject) => {
        canvas.toBlob((blob) => {
          if (blob) resolve(blob);
          else reject(new Error('Failed to export merged PNG'));
        }, 'image/png');
      });
    }

    async function copyScreenshotToClipboard(file) {
      const target = file || (attachedItems[0] && attachedItems[0].file);
      if (!target) return false;
      if (!navigator.clipboard || !navigator.clipboard.write || typeof global.ClipboardItem === 'undefined') {
        return false;
      }
      try {
        const pngBlob = await toPngBlob(target);
        await navigator.clipboard.write([new global.ClipboardItem({ 'image/png': pngBlob })]);
        return true;
      } catch (e) {
        return false;
      }
    }

    async function copyAllScreenshotsToClipboard() {
      if (attachedItems.length === 0) return false;
      if (!navigator.clipboard || !navigator.clipboard.write || typeof global.ClipboardItem === 'undefined') {
        return false;
      }
      try {
        const pngBlob = await mergeScreenshotsToPngBlob(attachedItems);
        if (!pngBlob) return false;
        await navigator.clipboard.write([new global.ClipboardItem({ 'image/png': pngBlob })]);
        return true;
      } catch (e) {
        return false;
      }
    }

    function openBugReportModal(triggerEl) {
      if (!modal) return;
      lastTriggerEl = triggerEl || document.activeElement || document.getElementById('bug-report-btn');
      setStatus('', false);
      refreshContextPreview();
      modal.style.display = 'flex';
      if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
        global.UvmAppUtils.syncModalBackgroundInert();
      }
      if (summaryEl) {
        summaryEl.focus();
      } else if (closeBtn) {
        closeBtn.focus();
      }
    }

    function closeCategoryMenu() {
      if (categoryMenu) categoryMenu.style.display = 'none';
      if (categoryBtn) categoryBtn.setAttribute('aria-expanded', 'false');
    }

    function closeBugReportModal() {
      if (!modal || modal.style.display === 'none') return;
      hideInfoPopover();
      closeCategoryMenu();
      modal.style.display = 'none';
      if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
        global.UvmAppUtils.syncModalBackgroundInert();
      }
      if (lastTriggerEl && typeof lastTriggerEl.focus === 'function') {
        lastTriggerEl.focus();
      }
      lastTriggerEl = null;
    }

    if (categoryBtn && categoryMenu && categoryEl) {
      categoryBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        const isOpen = categoryMenu.style.display === 'flex';
        categoryMenu.style.display = isOpen ? 'none' : 'flex';
        categoryBtn.setAttribute('aria-expanded', isOpen ? 'false' : 'true');
      });
      categoryMenu.querySelectorAll('[data-cat-value]').forEach((opt) => {
        opt.addEventListener('click', () => {
          const val = opt.getAttribute('data-cat-value') || 'bug:docs';
          categoryEl.value = val;
          categoryBtn.setAttribute('data-cat-value', val);
          if (categoryBtnContent) categoryBtnContent.innerHTML = opt.innerHTML;
          categoryMenu.querySelectorAll('[data-cat-value]').forEach((o) => {
            const isSel = o === opt;
            o.classList.toggle('active', isSel);
            o.setAttribute('aria-selected', isSel ? 'true' : 'false');
          });
          closeCategoryMenu();
        });
      });
      document.addEventListener('click', (e) => {
        if (categoryMenu.style.display === 'flex' && !categoryBtn.contains(e.target) && !categoryMenu.contains(e.target)) {
          closeCategoryMenu();
        }
      });
    }

    if (infoBtn) {
      infoBtn.addEventListener('mouseenter', showInfoPopover);
      infoBtn.addEventListener('focus', showInfoPopover);
      infoBtn.addEventListener('mouseleave', () => {
        infoHideTimer = setTimeout(hideInfoPopover, 160);
      });
      infoBtn.addEventListener('blur', () => {
        infoHideTimer = setTimeout(hideInfoPopover, 160);
      });
      infoBtn.addEventListener('click', () => {
        if (infoPopoverEl && infoPopoverEl.classList.contains('is-visible')) {
          hideInfoPopover();
        } else {
          showInfoPopover();
        }
      });
    }
    if (closeBtn) {
      closeBtn.addEventListener('click', closeBugReportModal);
    }
    if (modal) {
      modal.addEventListener('click', (e) => {
        if (e.target === modal) closeBugReportModal();
      });
      modal.addEventListener('paste', (e) => {
        const items = e.clipboardData && e.clipboardData.items;
        if (!items) return;
        for (let i = 0; i < items.length; i++) {
          if (items[i].type && items[i].type.startsWith('image/')) {
            const file = items[i].getAsFile();
            if (file) {
              e.preventDefault();
              addScreenshot(file);
              break;
            }
          }
        }
      });
    }

    if (browseBtn && fileInputEl) {
      browseBtn.addEventListener('click', () => fileInputEl.click());
    }
    if (fileInputEl) {
      fileInputEl.addEventListener('change', () => {
        if (fileInputEl.files && fileInputEl.files.length) {
          Array.from(fileInputEl.files).forEach((f) => addScreenshot(f));
          fileInputEl.value = '';
        }
      });
    }
    if (dropzoneEl) {
      dropzoneEl.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropzoneEl.classList.add('is-dragover');
      });
      dropzoneEl.addEventListener('dragleave', () => {
        dropzoneEl.classList.remove('is-dragover');
      });
      dropzoneEl.addEventListener('drop', (e) => {
        e.preventDefault();
        dropzoneEl.classList.remove('is-dragover');
        const files = e.dataTransfer && e.dataTransfer.files;
        if (files && files.length) {
          Array.from(files).forEach((f) => addScreenshot(f));
        }
      });
    }
    if (screenshotListEl) {
      screenshotListEl.addEventListener('click', async (e) => {
        const btn = e.target.closest('[data-shot-action]');
        if (!btn) return;
        const action = btn.getAttribute('data-shot-action');
        const idx = parseInt(btn.getAttribute('data-shot-idx'), 10);
        if (isNaN(idx) || idx < 0 || idx >= attachedItems.length) return;
        if (action === 'annotate') {
          openAnnotator(idx);
        } else if (action === 'copy') {
          const ok = await copyScreenshotToClipboard(attachedItems[idx].file);
          setStatus(
            ok
              ? 'Screenshot copied! Press Ctrl+V inside the GitHub issue description.'
              : 'Direct image copy is unavailable in this browser — drag & drop the image file directly onto GitHub.',
            !ok
          );
        } else if (action === 'remove') {
          removeScreenshot(idx);
        }
      });
    }

    function syncFillButton() {
      const hasSel = annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length;
      const active = hasSel ? Boolean(annStrokes[annSelectedIndex].filled) : annFilled;
      const bgCol = hasSel ? (annStrokes[annSelectedIndex].fillColor || annFillColor) : annFillColor;
      if (annFillBtn) {
        annFillBtn.classList.toggle('active', active);
        annFillBtn.setAttribute('aria-pressed', active ? 'true' : 'false');
      }
      if (annFillColorEl) {
        annFillColorEl.value = bgCol;
      }
      if (annotatorWrap) {
        annotatorWrap.querySelectorAll('[data-ann-fill-color]').forEach((b) => {
          b.classList.toggle('active', b.getAttribute('data-ann-fill-color') === bgCol);
        });
      }
    }

    function syncDeleteButton() {
      if (annDeleteBtn) {
        annDeleteBtn.disabled = !(annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length);
      }
      if (annUndoBtn) {
        annUndoBtn.disabled = annHistory.length === 0;
      }
      syncFillButton();
    }

    function getStrokeBounds(s, ctx, scale) {
      if (s.type === 'rect' || s.type === 'ellipse' || s.type === 'arrow') {
        return {
          minX: Math.min(s.x1, s.x2),
          minY: Math.min(s.y1, s.y2),
          maxX: Math.max(s.x1, s.x2),
          maxY: Math.max(s.y1, s.y2)
        };
      }
      if (s.type === 'pen' && s.points && s.points.length) {
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
        s.points.forEach((p) => {
          if (p.x < minX) minX = p.x;
          if (p.y < minY) minY = p.y;
          if (p.x > maxX) maxX = p.x;
          if (p.y > maxY) maxY = p.y;
        });
        return { minX, minY, maxX, maxY };
      }
      if (s.type === 'text' && s.text) {
        const fontSize = Math.round((s.fontSize || 18) * scale);
        ctx.save();
        ctx.font = 'bold ' + fontSize + 'px sans-serif';
        const w = Math.max(20 * scale, ctx.measureText(s.text).width);
        ctx.restore();
        return { minX: s.x, minY: s.y - fontSize, maxX: s.x + w, maxY: s.y + 4 * scale };
      }
      return { minX: 0, minY: 0, maxX: 0, maxY: 0 };
    }

    function getStrokeHandles(s, ctx, scale) {
      if (s.type === 'arrow') {
        return [
          { key: 'p1', x: s.x1, y: s.y1 },
          { key: 'p2', x: s.x2, y: s.y2 }
        ];
      }
      if (s.type === 'rect' || s.type === 'ellipse') {
        return [
          { key: 'nw', x: Math.min(s.x1, s.x2), y: Math.min(s.y1, s.y2) },
          { key: 'ne', x: Math.max(s.x1, s.x2), y: Math.min(s.y1, s.y2) },
          { key: 'sw', x: Math.min(s.x1, s.x2), y: Math.max(s.y1, s.y2) },
          { key: 'se', x: Math.max(s.x1, s.x2), y: Math.max(s.y1, s.y2) }
        ];
      }
      if (s.type === 'pen' && ctx) {
        const b = getStrokeBounds(s, ctx, scale);
        return [
          { key: 'nw', x: b.minX, y: b.minY },
          { key: 'ne', x: b.maxX, y: b.minY },
          { key: 'sw', x: b.minX, y: b.maxY },
          { key: 'se', x: b.maxX, y: b.maxY }
        ];
      }
      if (s.type === 'text' && ctx) {
        const b = getStrokeBounds(s, ctx, scale);
        return [{ key: 'se', x: b.maxX, y: b.maxY }];
      }
      return [];
    }

    function distToSegment(px, py, x1, y1, x2, y2) {
      const dx = x2 - x1;
      const dy = y2 - y1;
      const lenSq = dx * dx + dy * dy;
      if (lenSq === 0) return Math.hypot(px - x1, py - y1);
      const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / lenSq));
      return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
    }

    function findStrokeAt(pt) {
      if (!annCanvas) return -1;
      const ctx = annCanvas.getContext('2d');
      const scale = Math.max(1, annCanvas.width / 800);
      const tol = 10 * scale;
      for (let i = annStrokes.length - 1; i >= 0; i--) {
        const s = annStrokes[i];
        if (s.type === 'arrow') {
          if (distToSegment(pt.x, pt.y, s.x1, s.y1, s.x2, s.y2) <= tol) return i;
        } else if (s.type === 'pen' && s.points && s.points.length) {
          for (let j = 1; j < s.points.length; j++) {
            if (distToSegment(pt.x, pt.y, s.points[j - 1].x, s.points[j - 1].y, s.points[j].x, s.points[j].y) <= tol) {
              return i;
            }
          }
          if (Math.hypot(pt.x - s.points[0].x, pt.y - s.points[0].y) <= tol) return i;
        } else {
          const b = getStrokeBounds(s, ctx, scale);
          if (pt.x >= b.minX - tol && pt.x <= b.maxX + tol && pt.y >= b.minY - tol && pt.y <= b.maxY + tol) {
            return i;
          }
        }
      }
      return -1;
    }

    function redrawAnnotator(previewStroke, hideSelection) {
      if (!annCanvas || !annBaseImage) return;
      const ctx = annCanvas.getContext('2d');
      ctx.clearRect(0, 0, annCanvas.width, annCanvas.height);
      ctx.drawImage(annBaseImage, 0, 0, annCanvas.width, annCanvas.height);
      const scale = Math.max(1, annCanvas.width / 800);
      const list = previewStroke ? annStrokes.concat([previewStroke]) : annStrokes;
      list.forEach((s) => {
        ctx.save();
        ctx.strokeStyle = s.color;
        ctx.fillStyle = s.color;
        ctx.lineWidth = 3 * scale;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        if (s.type === 'rect') {
          if (s.filled) {
            ctx.fillStyle = s.fillColor || annFillColor;
            ctx.fillRect(s.x1, s.y1, s.x2 - s.x1, s.y2 - s.y1);
          }
          ctx.strokeRect(s.x1, s.y1, s.x2 - s.x1, s.y2 - s.y1);
        } else if (s.type === 'ellipse') {
          const cx = (s.x1 + s.x2) / 2;
          const cy = (s.y1 + s.y2) / 2;
          const rx = Math.abs(s.x2 - s.x1) / 2;
          const ry = Math.abs(s.y2 - s.y1) / 2;
          ctx.beginPath();
          ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
          if (s.filled) {
            ctx.fillStyle = s.fillColor || annFillColor;
            ctx.fill();
          }
          ctx.stroke();
        } else if (s.type === 'arrow') {
          const dx = s.x2 - s.x1;
          const dy = s.y2 - s.y1;
          const len = Math.hypot(dx, dy);
          ctx.beginPath();
          ctx.moveTo(s.x1, s.y1);
          ctx.lineTo(s.x2, s.y2);
          ctx.stroke();
          if (len > 4) {
            const angle = Math.atan2(dy, dx);
            const headLen = Math.min(18 * scale, Math.max(10 * scale, len * 0.25));
            ctx.beginPath();
            ctx.moveTo(s.x2, s.y2);
            ctx.lineTo(s.x2 - headLen * Math.cos(angle - Math.PI / 6), s.y2 - headLen * Math.sin(angle - Math.PI / 6));
            ctx.lineTo(s.x2 - headLen * Math.cos(angle + Math.PI / 6), s.y2 - headLen * Math.sin(angle + Math.PI / 6));
            ctx.closePath();
            ctx.fill();
          }
        } else if (s.type === 'pen' && s.points && s.points.length > 0) {
          ctx.beginPath();
          ctx.moveTo(s.points[0].x, s.points[0].y);
          for (let i = 1; i < s.points.length; i++) {
            ctx.lineTo(s.points[i].x, s.points[i].y);
          }
          ctx.stroke();
        } else if (s.type === 'text' && s.text) {
          const fontSize = Math.round((s.fontSize || 18) * scale);
          ctx.font = 'bold ' + fontSize + 'px sans-serif';
          if (s.filled) {
            const padX = Math.round(6 * scale);
            const padY = Math.round(4 * scale);
            const tw = ctx.measureText(s.text).width;
            ctx.fillStyle = s.fillColor || annFillColor;
            ctx.fillRect(s.x - padX, s.y - fontSize - padY / 2, tw + padX * 2, fontSize + padY * 2);
          }
          ctx.fillStyle = s.color;
          ctx.fillText(s.text, s.x, s.y);
        }
        ctx.restore();
      });

      if (!hideSelection && annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
        const sel = annStrokes[annSelectedIndex];
        const b = getStrokeBounds(sel, ctx, scale);
        const pad = 6 * scale;
        ctx.save();
        ctx.strokeStyle = '#1a73e8';
        ctx.lineWidth = 1.5 * scale;
        ctx.setLineDash([5 * scale, 4 * scale]);
        ctx.strokeRect(b.minX - pad, b.minY - pad, (b.maxX - b.minX) + pad * 2, (b.maxY - b.minY) + pad * 2);
        ctx.setLineDash([]);
        const handles = getStrokeHandles(sel, ctx, scale);
        const hr = 5 * scale;
        handles.forEach((h) => {
          ctx.fillStyle = '#ffffff';
          ctx.strokeStyle = '#1a73e8';
          ctx.lineWidth = 2 * scale;
          ctx.beginPath();
          ctx.rect(h.x - hr, h.y - hr, hr * 2, hr * 2);
          ctx.fill();
          ctx.stroke();
        });
        ctx.restore();
      }
      syncDeleteButton();
    }

    function openTextEditorAt(canvasX, canvasY, initialText, editIdx) {
      if (!annTextInput || !annCanvas) return;
      const rect = annCanvas.getBoundingClientRect();
      const cssX = canvasX * ((rect.width || 1) / (annCanvas.width || 1));
      const cssY = canvasY * ((rect.height || 1) / (annCanvas.height || 1));
      annPendingTextPos = { x: canvasX, y: canvasY };
      annEditIndex = typeof editIdx === 'number' ? editIdx : -1;
      const stageW = annTextInput.parentElement ? annTextInput.parentElement.clientWidth : annCanvas.clientWidth;
      const stageH = annTextInput.parentElement ? annTextInput.parentElement.clientHeight : annCanvas.clientHeight;
      const leftPx = (annCanvas.offsetLeft || 0) + cssX;
      const topPx = (annCanvas.offsetTop || 0) + cssY - 14;
      annTextInput.value = initialText || '';
      annTextInput.style.left = Math.max(8, Math.min(leftPx, stageW - 180)) + 'px';
      annTextInput.style.top = Math.max(8, Math.min(topPx, stageH - 34)) + 'px';
      annTextInput.style.display = 'block';
      requestAnimationFrame(() => {
        annTextInput.focus();
        annTextInput.select();
      });
    }

    function openAnnotator(idx) {
      const targetIdx = typeof idx === 'number' ? idx : 0;
      const item = attachedItems[targetIdx];
      if (!item || !item.file || !annotatorWrap || !annCanvas) return;
      annotatingIndex = targetIdx;
      const img = new Image();
      const objUrl = URL.createObjectURL(item.file);
      img.onload = () => {
        URL.revokeObjectURL(objUrl);
        annBaseImage = img;
        annStrokes = [];
        annHistory = [];
        annDraft = null;
        annSelectedIndex = -1;
        annEditIndex = -1;
        annDragState = null;
        annCanvas.width = img.naturalWidth || img.width || 800;
        annCanvas.height = img.naturalHeight || img.height || 450;
        if (dropzoneEl) dropzoneEl.style.display = 'none';
        annotatorWrap.style.display = 'flex';
        if (annTextInput) annTextInput.style.display = 'none';
        redrawAnnotator(null);
      };
      img.onerror = () => {
        URL.revokeObjectURL(objUrl);
        setStatus('Unable to load image for annotation.', true);
      };
      img.src = objUrl;
    }

    function closeAnnotator() {
      if (annotatorWrap) annotatorWrap.style.display = 'none';
      if (dropzoneEl) dropzoneEl.style.display = 'block';
      if (annTextInput) annTextInput.style.display = 'none';
      annDraft = null;
      annPendingTextPos = null;
      annSelectedIndex = -1;
      annEditIndex = -1;
      annDragState = null;
      annHistory = [];
      annotatingIndex = -1;
    }

    function getCanvasPoint(evt) {
      const rect = annCanvas.getBoundingClientRect();
      const sx = annCanvas.width / (rect.width || 1);
      const sy = annCanvas.height / (rect.height || 1);
      return {
        x: (evt.clientX - rect.left) * sx,
        y: (evt.clientY - rect.top) * sy,
        cssX: evt.clientX - rect.left,
        cssY: evt.clientY - rect.top
      };
    }

    function setActiveAnnTool(tool) {
      annTool = tool || 'arrow';
      if (annotatorWrap) {
        annotatorWrap.querySelectorAll('[data-ann-tool]').forEach((b) => {
          b.classList.toggle('active', b.getAttribute('data-ann-tool') === annTool);
        });
      }
      if (annCanvas) {
        annCanvas.classList.toggle('is-select-mode', annTool === 'select');
        annCanvas.style.cursor = annTool === 'select' ? 'default' : (annTool === 'text' ? 'text' : 'crosshair');
      }
    }

    if (annotatorWrap) {
      annotatorWrap.querySelectorAll('[data-ann-tool]').forEach((btn) => {
        btn.addEventListener('click', () => {
          setActiveAnnTool(btn.getAttribute('data-ann-tool') || 'arrow');
          if (annTool !== 'select' && annSelectedIndex !== -1) {
            annSelectedIndex = -1;
            redrawAnnotator(null);
          }
        });
      });
      const colorPicker = document.getElementById('bug-ann-color-picker');
      annotatorWrap.querySelectorAll('[data-ann-color]').forEach((btn) => {
        btn.addEventListener('click', () => {
          annColor = btn.getAttribute('data-ann-color') || '#ea4335';
          annotatorWrap.querySelectorAll('[data-ann-color]').forEach((b) => b.classList.toggle('active', b === btn));
          if (colorPicker) colorPicker.value = annColor;
          if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
            pushAnnHistory();
            annStrokes[annSelectedIndex].color = annColor;
            redrawAnnotator(null);
          }
        });
      });
      if (colorPicker) {
        colorPicker.addEventListener('input', () => {
          annColor = colorPicker.value || '#ea4335';
          annotatorWrap.querySelectorAll('[data-ann-color]').forEach((b) => b.classList.remove('active'));
          if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
            pushAnnHistory();
            annStrokes[annSelectedIndex].color = annColor;
            redrawAnnotator(null);
          }
        });
      }
    }

    if (annCanvas) {
      annCanvas.addEventListener('pointerdown', (e) => {
        const pt = getCanvasPoint(e);
        if (annTool === 'select') {
          const scale = Math.max(1, annCanvas.width / 800);
          const ctx = annCanvas.getContext('2d');
          if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
            const handles = getStrokeHandles(annStrokes[annSelectedIndex], ctx, scale);
            const hitHandle = handles.find((h) => Math.hypot(pt.x - h.x, pt.y - h.y) <= 10 * scale);
            if (hitHandle) {
              annCanvas.setPointerCapture(e.pointerId);
              const sel = annStrokes[annSelectedIndex];
              annDragState = {
                mode: 'handle',
                handleKey: hitHandle.key,
                startPt: pt,
                orig: JSON.parse(JSON.stringify(sel)),
                origBounds: getStrokeBounds(sel, ctx, scale),
                preDragSnapshot: JSON.stringify(annStrokes),
                moved: false
              };
              return;
            }
          }
          const hitIdx = findStrokeAt(pt);
          annSelectedIndex = hitIdx;
          if (hitIdx >= 0) {
            annCanvas.setPointerCapture(e.pointerId);
            const sel = annStrokes[hitIdx];
            annDragState = {
              mode: 'move',
              startPt: pt,
              orig: JSON.parse(JSON.stringify(sel)),
              preDragSnapshot: JSON.stringify(annStrokes),
              moved: false
            };
          } else {
            annDragState = null;
          }
          redrawAnnotator(null);
          return;
        }
        if (annTool === 'text') {
          e.preventDefault();
          openTextEditorAt(pt.x, pt.y, '', -1);
          return;
        }
        annCanvas.setPointerCapture(e.pointerId);
        if (annTool === 'pen') {
          annDraft = { type: 'pen', color: annColor, filled: annFilled, fillColor: annFillColor, points: [{ x: pt.x, y: pt.y }] };
        } else {
          annDraft = { type: annTool, color: annColor, filled: annFilled, fillColor: annFillColor, x1: pt.x, y1: pt.y, x2: pt.x, y2: pt.y };
        }
        redrawAnnotator(annDraft);
      });

      annCanvas.addEventListener('dblclick', (e) => {
        const pt = getCanvasPoint(e);
        const hitIdx = findStrokeAt(pt);
        if (hitIdx >= 0 && annStrokes[hitIdx].type === 'text') {
          e.preventDefault();
          annSelectedIndex = hitIdx;
          const s = annStrokes[hitIdx];
          openTextEditorAt(s.x, s.y, s.text, hitIdx);
        }
      });

      annCanvas.addEventListener('pointermove', (e) => {
        if (annDragState && annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
          const pt = getCanvasPoint(e);
          const sel = annStrokes[annSelectedIndex];
          const dx = pt.x - annDragState.startPt.x;
          const dy = pt.y - annDragState.startPt.y;
          if (Math.hypot(dx, dy) > 1) annDragState.moved = true;
          if (annDragState.mode === 'move') {
            const orig = annDragState.orig;
            if (sel.type === 'pen' && orig.points) {
              sel.points = orig.points.map((p) => ({ x: p.x + dx, y: p.y + dy }));
            } else if (sel.type === 'text') {
              sel.x = orig.x + dx;
              sel.y = orig.y + dy;
            } else {
              sel.x1 = orig.x1 + dx;
              sel.y1 = orig.y1 + dy;
              sel.x2 = orig.x2 + dx;
              sel.y2 = orig.y2 + dy;
            }
          } else if (annDragState.mode === 'handle') {
            const o = annDragState.orig;
            if (sel.type === 'arrow') {
              if (annDragState.handleKey === 'p1') { sel.x1 = pt.x; sel.y1 = pt.y; }
              else { sel.x2 = pt.x; sel.y2 = pt.y; }
            } else if (sel.type === 'rect' || sel.type === 'ellipse') {
              const minX = Math.min(o.x1, o.x2), maxX = Math.max(o.x1, o.x2);
              const minY = Math.min(o.y1, o.y2), maxY = Math.max(o.y1, o.y2);
              if (annDragState.handleKey === 'nw') { sel.x1 = pt.x; sel.y1 = pt.y; sel.x2 = maxX; sel.y2 = maxY; }
              else if (annDragState.handleKey === 'ne') { sel.x1 = minX; sel.y1 = pt.y; sel.x2 = pt.x; sel.y2 = maxY; }
              else if (annDragState.handleKey === 'sw') { sel.x1 = pt.x; sel.y1 = minY; sel.x2 = maxX; sel.y2 = pt.y; }
              else if (annDragState.handleKey === 'se') { sel.x1 = minX; sel.y1 = minY; sel.x2 = pt.x; sel.y2 = pt.y; }
            } else if (sel.type === 'pen' && o.points && annDragState.origBounds) {
              const ob = annDragState.origBounds;
              const ow = Math.max(1, ob.maxX - ob.minX);
              const oh = Math.max(1, ob.maxY - ob.minY);
              const ax = (annDragState.handleKey === 'nw' || annDragState.handleKey === 'sw') ? ob.maxX : ob.minX;
              const ay = (annDragState.handleKey === 'nw' || annDragState.handleKey === 'ne') ? ob.maxY : ob.minY;
              const sx = (annDragState.handleKey === 'nw' || annDragState.handleKey === 'sw')
                ? (ax - pt.x) / ow
                : (pt.x - ax) / ow;
              const sy = (annDragState.handleKey === 'nw' || annDragState.handleKey === 'ne')
                ? (ay - pt.y) / oh
                : (pt.y - ay) / oh;
              sel.points = o.points.map((p) => ({
                x: ax + (p.x - ax) * sx,
                y: ay + (p.y - ay) * sy
              }));
            } else if (sel.type === 'text' && annDragState.origBounds) {
              const scale = Math.max(1, annCanvas.width / 800);
              const ob = annDragState.origBounds;
              const ow = Math.max(10, ob.maxX - ob.minX);
              const oh = Math.max(10, ob.maxY - ob.minY);
              const rx = (pt.x - ob.minX) / ow;
              const ry = (pt.y - ob.minY) / oh;
              const factor = Math.max(0.35, Math.max(rx, ry));
              const nextSize = Math.max(10, Math.min(96, Math.round((o.fontSize || 18) * factor)));
              sel.fontSize = nextSize;
              sel.y = ob.minY + Math.round(nextSize * scale);
            }
          }
          redrawAnnotator(null);
          return;
        }
        if (!annDraft) {
          if (annTool === 'select') {
            const pt = getCanvasPoint(e);
            const scale = Math.max(1, annCanvas.width / 800);
            const ctx = annCanvas.getContext('2d');
            let nextCursor = 'default';
            if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
              const handles = getStrokeHandles(annStrokes[annSelectedIndex], ctx, scale);
              const hitHandle = handles.find((h) => Math.hypot(pt.x - h.x, pt.y - h.y) <= 10 * scale);
              if (hitHandle) {
                if (hitHandle.key === 'nw' || hitHandle.key === 'se') nextCursor = 'nwse-resize';
                else if (hitHandle.key === 'ne' || hitHandle.key === 'sw') nextCursor = 'nesw-resize';
                else nextCursor = 'grab';
              }
            }
            if (nextCursor === 'default' && findStrokeAt(pt) >= 0) {
              nextCursor = 'move';
            }
            annCanvas.style.cursor = nextCursor;
          }
          return;
        }
        const pt = getCanvasPoint(e);
        if (annDraft.type === 'pen') {
          annDraft.points.push({ x: pt.x, y: pt.y });
        } else {
          annDraft.x2 = pt.x;
          annDraft.y2 = pt.y;
        }
        redrawAnnotator(annDraft);
      });

      const finishStroke = () => {
        if (annDragState) {
          if (annDragState.moved && annDragState.preDragSnapshot) {
            annHistory.push(annDragState.preDragSnapshot);
            if (annHistory.length > 50) annHistory.shift();
            syncDeleteButton();
          }
          annDragState = null;
          return;
        }
        if (!annDraft) return;
        pushAnnHistory();
        annStrokes.push(annDraft);
        annDraft = null;
        annSelectedIndex = annStrokes.length - 1;
        setActiveAnnTool('select');
        redrawAnnotator(null);
      };
      annCanvas.addEventListener('pointerup', finishStroke);
      annCanvas.addEventListener('pointercancel', finishStroke);
    }

    if (annTextInput) {
      const commitText = () => {
        if (!annPendingTextPos) {
          annTextInput.style.display = 'none';
          return;
        }
        const txt = annTextInput.value.trim();
        const pos = annPendingTextPos;
        const editIdx = annEditIndex;
        annPendingTextPos = null;
        annEditIndex = -1;
        annTextInput.value = '';
        annTextInput.style.display = 'none';
        if (editIdx >= 0 && editIdx < annStrokes.length) {
          pushAnnHistory();
          if (txt) {
            annStrokes[editIdx].text = txt;
          } else {
            annStrokes.splice(editIdx, 1);
            annSelectedIndex = -1;
          }
          redrawAnnotator(null);
        } else if (txt) {
          pushAnnHistory();
          annStrokes.push({ type: 'text', color: annColor, filled: annFilled, fillColor: annFillColor, x: pos.x, y: pos.y, fontSize: 18, text: txt });
          annSelectedIndex = annStrokes.length - 1;
          setActiveAnnTool('select');
          redrawAnnotator(null);
        }
      };
      annTextInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          e.preventDefault();
          commitText();
        } else if (e.key === 'Escape') {
          e.stopPropagation();
          annPendingTextPos = null;
          annEditIndex = -1;
          annTextInput.value = '';
          annTextInput.style.display = 'none';
        }
      });
      annTextInput.addEventListener('blur', commitText);
    }

    if (annFillBtn) {
      annFillBtn.addEventListener('click', () => {
        if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
          pushAnnHistory();
          annStrokes[annSelectedIndex].filled = !annStrokes[annSelectedIndex].filled;
          if (!annStrokes[annSelectedIndex].fillColor) {
            annStrokes[annSelectedIndex].fillColor = annFillColor;
          }
          annFilled = annStrokes[annSelectedIndex].filled;
        } else {
          annFilled = !annFilled;
        }
        redrawAnnotator(null);
      });
    }
    if (annotatorWrap) {
      annotatorWrap.querySelectorAll('[data-ann-fill-color]').forEach((btn) => {
        btn.addEventListener('click', () => {
          annFillColor = btn.getAttribute('data-ann-fill-color') || '#18191b';
          annFilled = true;
          if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
            pushAnnHistory();
            annStrokes[annSelectedIndex].fillColor = annFillColor;
            annStrokes[annSelectedIndex].filled = true;
          }
          redrawAnnotator(null);
        });
      });
    }
    if (annFillColorEl) {
      annFillColorEl.addEventListener('input', () => {
        annFillColor = annFillColorEl.value || '#18191b';
        annFilled = true;
        if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
          pushAnnHistory();
          annStrokes[annSelectedIndex].fillColor = annFillColor;
          annStrokes[annSelectedIndex].filled = true;
        }
        redrawAnnotator(null);
      });
    }
    if (annDeleteBtn) {
      annDeleteBtn.addEventListener('click', () => {
        if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
          pushAnnHistory();
          annStrokes.splice(annSelectedIndex, 1);
          annSelectedIndex = -1;
          redrawAnnotator(null);
        }
      });
    }
    if (annUndoBtn) {
      annUndoBtn.addEventListener('click', undoAnnotator);
    }
    if (annClearBtn) {
      annClearBtn.addEventListener('click', () => {
        if (annStrokes.length > 0) {
          pushAnnHistory();
          annStrokes = [];
          annSelectedIndex = -1;
          redrawAnnotator(null);
        }
      });
    }
    if (annCancelBtn) {
      annCancelBtn.addEventListener('click', closeAnnotator);
    }
    if (annApplyBtn) {
      annApplyBtn.addEventListener('click', () => {
        if (!annCanvas) return;
        annSelectedIndex = -1;
        redrawAnnotator(null, true);
        annCanvas.toBlob((blob) => {
          if (!blob) {
            setStatus('Failed to export annotated screenshot.', true);
            return;
          }
          const annotatedFile = new File([blob], 'uvm-annotated-screenshot.png', { type: 'image/png' });
          if (annotatingIndex >= 0 && annotatingIndex < attachedItems.length) {
            updateScreenshot(annotatingIndex, annotatedFile);
          } else {
            addScreenshot(annotatedFile);
          }
          closeAnnotator();
          setStatus('Annotations applied! Ready to copy or open on GitHub.', false);
        }, 'image/png');
      });
    }

    document.addEventListener('keydown', (e) => {
      if (!annotatorWrap || annotatorWrap.style.display !== 'flex') return;
      const tag = (e.target && e.target.tagName) ? e.target.tagName.toUpperCase() : '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') {
        e.preventDefault();
        if (annUndoBtn) annUndoBtn.click();
        return;
      }
      if (e.key === 'Delete' || e.key === 'Backspace') {
        if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length) {
          e.preventDefault();
          pushAnnHistory();
          annStrokes.splice(annSelectedIndex, 1);
          annSelectedIndex = -1;
          redrawAnnotator(null);
        }
        return;
      }
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        if (annSelectedIndex !== -1) {
          annSelectedIndex = -1;
          redrawAnnotator(null);
        } else {
          closeAnnotator();
        }
        return;
      }
      if (annSelectedIndex >= 0 && annSelectedIndex < annStrokes.length &&
        (e.key === 'ArrowUp' || e.key === 'ArrowDown' || e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
        e.preventDefault();
        pushAnnHistory();
        const step = e.shiftKey ? 10 : 2;
        const dx = e.key === 'ArrowLeft' ? -step : (e.key === 'ArrowRight' ? step : 0);
        const dy = e.key === 'ArrowUp' ? -step : (e.key === 'ArrowDown' ? step : 0);
        const sel = annStrokes[annSelectedIndex];
        if (sel.type === 'pen' && sel.points) {
          sel.points.forEach((p) => { p.x += dx; p.y += dy; });
        } else if (sel.type === 'text') {
          sel.x += dx;
          sel.y += dy;
        } else {
          sel.x1 += dx; sel.y1 += dy; sel.x2 += dx; sel.y2 += dy;
        }
        redrawAnnotator(null);
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const k = e.key.toLowerCase();
      const toolMap = {
        v: 'select', '1': 'select',
        a: 'arrow', '2': 'arrow',
        r: 'rect', '3': 'rect',
        e: 'ellipse', '4': 'ellipse',
        p: 'pen', '5': 'pen',
        t: 'text', '6': 'text'
      };
      if (toolMap[k]) {
        e.preventDefault();
        setActiveAnnTool(toolMap[k]);
        if (annTool !== 'select' && annSelectedIndex !== -1) {
          annSelectedIndex = -1;
          redrawAnnotator(null);
        }
      } else if (k === 'f') {
        e.preventDefault();
        if (annFillBtn) annFillBtn.click();
      }
    });

    function enterCaptureMode() {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia) {
        setStatus('Screen capture is unavailable in this browser — paste (Ctrl+V) or drop an image instead.', true);
        return;
      }
      if (modal) modal.style.display = 'none';
      if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
        global.UvmAppUtils.syncModalBackgroundInert();
      }
      if (captureBar) {
        captureBar.style.display = 'flex';
        if (captureNowBtn) captureNowBtn.focus();
      }
    }

    function exitCaptureMode(reopenModal) {
      if (captureBar) captureBar.style.display = 'none';
      if (reopenModal && modal) {
        refreshContextPreview();
        modal.style.display = 'flex';
        if (global.UvmAppUtils && global.UvmAppUtils.syncModalBackgroundInert) {
          global.UvmAppUtils.syncModalBackgroundInert();
        }
      }
    }

    if (captureBtn) {
      captureBtn.addEventListener('click', enterCaptureMode);
    }

    if (captureCancelBtn) {
      captureCancelBtn.addEventListener('click', () => {
        exitCaptureMode(true);
        setStatus('Capture cancelled.', false);
      });
    }

    if (captureNowBtn) {
      captureNowBtn.addEventListener('click', async () => {
        let stream = null;
        try {
          if (captureBar) captureBar.style.display = 'none';
          stream = await navigator.mediaDevices.getDisplayMedia({
            video: { displaySurface: 'browser' },
            audio: false,
            preferCurrentTab: true
          });
          const video = document.createElement('video');
          video.srcObject = stream;
          video.muted = true;
          await video.play();
          await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
          const canvas = document.createElement('canvas');
          canvas.width = video.videoWidth || window.innerWidth;
          canvas.height = video.videoHeight || window.innerHeight;
          const ctx = canvas.getContext('2d');
          ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
          stream.getTracks().forEach((t) => t.stop());
          stream = null;
          exitCaptureMode(true);
          canvas.toBlob((blob) => {
            if (!blob) {
              setStatus('Could not capture screenshot frame.', true);
              return;
            }
            const file = new File([blob], 'uvm-page-capture-' + (attachedItems.length + 1) + '.png', { type: 'image/png' });
            const newIdx = addScreenshot(file);
            openAnnotator(newIdx);
          }, 'image/png');
        } catch (err) {
          if (stream) stream.getTracks().forEach((t) => t.stop());
          exitCaptureMode(true);
          setStatus('Screen capture cancelled — you can still paste (Ctrl+V) or drop an image.', true);
        }
      });
    }

    if (copyBtn) {
      copyBtn.addEventListener('click', async () => {
        const payload = buildIssuePayload();
        const markdown = '# ' + payload.title + '\n\n' + payload.body;
        try {
          if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(markdown);
            setStatus('Copied Markdown report to clipboard.', false);
            return;
          }
        } catch (e) { }
        setStatus('Clipboard unavailable here — please copy manually from the GitHub issue page.', true);
      });
    }

    if (submitBtn) {
      submitBtn.addEventListener('click', async () => {
        const rawTitle = summaryEl ? summaryEl.value.trim() : '';
        if (!rawTitle) {
          setStatus('Please enter a short title before opening GitHub.', true);
          if (summaryEl) summaryEl.focus();
          return;
        }
        let imgCopied = false;
        if (attachedItems.length > 0) {
          imgCopied = await copyAllScreenshotsToClipboard();
        }
        const payload = buildIssuePayload();
        const params = new URLSearchParams();
        params.set('title', payload.title);
        params.set('labels', payload.label);
        params.set('body', payload.body);
        let url = REPO_ISSUES_URL + '?' + params.toString();
        if (url.length > 7500) {
          const shortParams = new URLSearchParams();
          shortParams.set('title', payload.title);
          shortParams.set('labels', payload.label);
          shortParams.set('body', payload.body.slice(0, 4000) + '\n\n_(Truncated — full report can be copied from the modal)_');
          url = REPO_ISSUES_URL + '?' + shortParams.toString();
        }
        window.open(url, '_blank', 'noopener,noreferrer');
        const toastMsg = attachedItems.length > 0
          ? (imgCopied
            ? (attachedItems.length > 1
              ? 'Opened GitHub — all ' + attachedItems.length + ' screenshots merged & copied (press Ctrl+V)!'
              : 'Opened GitHub issue — press Ctrl+V to attach your copied screenshot.')
            : 'Opened GitHub issue — drag & drop your screenshot(s) into the issue box.')
          : 'Opened pre-filled issue form on GitHub.';

        if (summaryEl) summaryEl.value = '';
        if (descEl) descEl.value = '';
        closeAnnotator();
        clearScreenshots();
        if (categoryEl) categoryEl.value = 'bug:docs';
        if (categoryBtn) categoryBtn.setAttribute('data-cat-value', 'bug:docs');
        if (categoryMenu) {
          const firstOpt = categoryMenu.querySelector('[data-cat-value="bug:docs"]');
          if (firstOpt && categoryBtnContent) categoryBtnContent.innerHTML = firstOpt.innerHTML;
          categoryMenu.querySelectorAll('[data-cat-value]').forEach((o) => {
            const isFirst = o === firstOpt;
            o.classList.toggle('active', isFirst);
            o.setAttribute('aria-selected', isFirst ? 'true' : 'false');
          });
        }
        if (includeCtxEl) includeCtxEl.checked = true;
        setStatus('', false);
        closeBugReportModal();
        if (typeof opts.onSubmitted === 'function') {
          opts.onSubmitted(toastMsg);
        }
      });
    }

    return {
      open: openBugReportModal,
      close: closeBugReportModal,
      isOpen: () => Boolean(modal && modal.style.display === 'flex'),
      isCaptureMode: () => Boolean(captureBar && captureBar.style.display === 'flex'),
      cancelCaptureMode: () => exitCaptureMode(true)
    };
  }

  global.UvmBugReportModal = {
    init: initBugReportModal
  };
})(window);

