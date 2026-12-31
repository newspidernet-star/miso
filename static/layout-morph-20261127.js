/* Minimal buttonless inline title rename: Enter / blur saves (instant cancel if unchanged), Esc cancels */
(() => {
  const list = document.getElementById('itemList');
  if (!list) return;

  let closing = false;

  const cancelForm = (form) => {
    closing = true;
    const cancelBtn = form && form.querySelector('[data-cancel-list-title]');
    if (cancelBtn) cancelBtn.click();
    setTimeout(() => { closing = false; }, 0);
  };

  const commitOrCancel = (input) => {
    if (!input || closing) return;
    const form = input.closest('form');
    if (!form || !form.isConnected) return;
    const next = input.value.trim();
    const initial = (input.defaultValue || '').trim();
    if (!next || next === initial) {
      cancelForm(form);
      return;
    }
    closing = true;
    if (typeof form.requestSubmit === 'function') {
      form.requestSubmit();
    } else {
      const submitBtn = form.querySelector('button[type="submit"]');
      if (submitBtn) submitBtn.click();
    }
    setTimeout(() => { closing = false; }, 0);
  };

  list.addEventListener('keydown', (event) => {
    const input = event.target.closest('.item-title-inline-form input');
    if (!input) return;
    if (event.key === 'Escape') {
      event.preventDefault();
      cancelForm(input.closest('form'));
    }
  }, true);

  list.addEventListener('focusout', (event) => {
    const input = event.target.closest('.item-title-inline-form input');
    if (!input) return;
    commitOrCancel(input);
  });

  document.addEventListener('pointerdown', (event) => {
    const activeInput = list.querySelector('.item-title-inline-form input');
    if (!activeInput) return;
    if (!event.target.closest('.item-title-inline-form')) {
      activeInput.blur();
    }
  }, true);
})();

/* Detail heading: same minimal buttonless inline rename (Enter / blur saves, instant cancel if unchanged, Esc cancels) */
(() => {
  const form = document.getElementById('inlineTitleEditor');
  const input = document.getElementById('inlineTitleInput');
  const cancelBtn = document.getElementById('cancelInlineTitle');
  if (!form || !input) return;

  let initialValue = '';
  let closing = false;

  const cancelEdit = () => {
    closing = true;
    if (cancelBtn) cancelBtn.click();
    else form.classList.add('hidden');
    setTimeout(() => { closing = false; }, 0);
  };

  const commitOrCancel = () => {
    if (closing || form.classList.contains('hidden')) return;
    const next = input.value.trim();
    if (!next || next === initialValue) {
      cancelEdit();
      return;
    }
    closing = true;
    if (typeof form.requestSubmit === 'function') {
      form.requestSubmit();
    } else {
      const submitBtn = document.getElementById('saveInlineTitle');
      if (submitBtn) submitBtn.click();
    }
    setTimeout(() => { closing = false; }, 0);
  };

  input.addEventListener('focus', () => {
    const cleaned = input.value.split(/\s*#\s*/u)[0].replace(/^[\s:：;；/|·._-]+|[\s:：;；/|·._-]+$/g, '').trim();
    if (cleaned) input.value = cleaned;
    initialValue = input.value.trim();
    requestAnimationFrame(() => input.select());
  });

  input.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      cancelEdit();
    } else if (event.key === 'Enter') {
      const next = input.value.trim();
      if (!next || next === initialValue) {
        event.preventDefault();
        cancelEdit();
      }
    }
  });

  input.addEventListener('blur', () => {
    commitOrCancel();
  });

  document.addEventListener('pointerdown', (event) => {
    if (form.classList.contains('hidden')) return;
    if (!event.target.closest('#inlineTitleEditor')) {
      input.blur();
    }
  }, true);
})();

/* Floating micro date pill that appears only while scrolling #itemList and fades out after idle */
(() => {
  const list = document.getElementById('itemList');
  const sidebar = list && list.closest('.sidebar');
  if (!list || !sidebar) return;

  const pill = document.createElement('div');
  pill.id = 'crScrollDatePill';
  pill.className = 'cr-scroll-date-pill';
  sidebar.appendChild(pill);

  let hideTimer = null;

  const hidePill = () => {
    clearTimeout(hideTimer);
    pill.classList.remove('visible');
  };

  list.addEventListener('scroll', () => {
    const scrollTop = list.scrollTop;
    if (scrollTop < 16) {
      hidePill();
      return;
    }
    const groups = list.querySelectorAll('.date-group');
    if (!groups.length) {
      hidePill();
      return;
    }
    let current = groups[0];
    for (const g of groups) {
      if (g.offsetTop <= scrollTop + 14) current = g;
      else break;
    }
    const label = current.querySelector('.date-group-head strong')?.textContent?.trim() || '';
    if (!label) {
      hidePill();
      return;
    }
    pill.style.top = `${list.offsetTop + 8}px`;
    if (pill.textContent !== label) pill.textContent = label;
    pill.classList.add('visible');
    clearTimeout(hideTimer);
    hideTimer = setTimeout(() => pill.classList.remove('visible'), 900);
  }, { passive: true });

  new MutationObserver(hidePill).observe(list, { childList: true });
})();

/* Spotlight centered search overlay (works whether sidebar is expanded or collapsed) */
(() => {
  const searchLabel = document.querySelector('.topbar .search');
  const legacyInput = document.getElementById('search');
  if (!searchLabel || !legacyInput) return;

  let cachedItems = [];
  let matches = [];
  let activeIndex = 0;

  const escHtml = (s) => String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  const cleanTitle = (value) => {
    const original = String(value || '').replace(/[ \t]+/g, ' ').replace(/\n[ \t]*/g, '\n').replace(/[ \t]*\n/g, '\n').trim();
    if (!original) return '未命名记录';
    let title = original
      .replace(/https?:\/\/\S+/gi, ' ')
      .replace(/(?:复制打开抖音|打开抖音|复制此链接|打开Dou音搜索|直接观看视频)[，,：: \t]*/gi, ' ')
      .replace(/[ \t]+/g, ' ')
      .replace(/\n{2,}/g, '\n')
      .trim();
    const bracket = title.match(/^【[^】]{1,36}】[ \t]*(.+)$/s);
    if (bracket && bracket[1] && bracket[1].trim()) title = bracket[1].trim();
    title = title
      .replace(/#[^\s#]+/gu, '')
      .replace(/[ \t]{2,}/g, ' ')
      .replace(/[ \t]*\n[ \t]*/g, '\n')
      .replace(/\n{2,}/g, '\n')
      .replace(/^[\s:：;；/|·._-]+|[\s:：;；/|·._-]+$/g, '')
      .trim();
    return title || original;
  };

  const formatDate = (iso) => {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    const now = new Date();
    const sameDay = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
    if (sameDay(d, now)) return '今天';
    const yest = new Date(now);
    yest.setDate(now.getDate() - 1);
    if (sameDay(d, yest)) return '昨天';
    return `${d.getMonth() + 1}月${d.getDate()}日`;
  };

  const highlightText = (text, tokens) => {
    const safe = escHtml(text);
    if (!tokens.length) return safe;
    const pattern = tokens
      .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
      .filter(Boolean)
      .join('|');
    if (!pattern) return safe;
    return safe.replace(new RegExp(`(${pattern})`, 'gi'), '<mark>$1</mark>');
  };

  const backdrop = document.createElement('div');
  backdrop.id = 'crSpotlight';
  backdrop.className = 'cr-spotlight-backdrop';
  backdrop.innerHTML = `
    <div class="cr-spotlight-card" role="dialog" aria-modal="true" aria-label="搜索收藏">
      <div class="cr-spotlight-head">
        <svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"></circle><path d="m16 16 4 4"></path></svg>
        <input id="crSpotlightInput" class="cr-spotlight-input" placeholder="在 Miso 中搜索标题、作者、备注、转写、文件，或输入 #…" autocomplete="off" />
        <span id="crSpotlightCount" class="cr-spotlight-count"></span>
        <button id="crSpotlightClear" class="cr-spotlight-clear hidden" type="button" aria-label="清空">×</button>
      </div>
      <div id="crSpotlightTags" class="cr-spotlight-tags hidden"></div>
      <div class="cr-spotlight-body">
        <div id="crSpotlightList" class="cr-spotlight-list"></div>
        <div id="crSpotlightPreview" class="cr-spotlight-preview"></div>
      </div>
      <div class="cr-spotlight-footer">
        <span class="cr-spotlight-brand">
          <svg width="22" height="13" viewBox="0 0 56 34" fill="none" aria-hidden="true">
            <defs>
              <linearGradient id="misoFootGrad" x1="2" y1="2" x2="54" y2="32" gradientUnits="userSpaceOnUse">
                <stop stop-color="#152256"/><stop offset="1" stop-color="#0880F7"/>
              </linearGradient>
              <mask id="misoFootMask">
                <rect width="56" height="34" fill="white"/>
                <rect x="20.4" y="6.8" width="5.4" height="20.4" rx="2.7" fill="black"/>
              </mask>
            </defs>
            <g mask="url(#misoFootMask)">
              <path d="M 2 14 C 2 7.4 7.4 2 14 2 C 20.6 2 26 7.4 26 14 V 31 H 2 Z" fill="url(#misoFootGrad)"/>
              <path d="M 20.5 10 C 20.5 5 24.8 2 30.8 2 C 36.5 2 40 5.4 40 9.6 C 40 13.5 37 15.6 32.8 17 C 37.5 18.4 40.5 21 40.5 25.2 C 40.5 29.5 36.5 32 30.5 32 C 24.5 32 20.5 29 20.5 24 Z" fill="url(#misoFootGrad)"/>
            </g>
            <circle cx="48.5" cy="24.5" r="5.5" fill="#0880F7"/>
          </svg>
          <span>Miso</span>
        </span>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);

  const input = backdrop.querySelector('#crSpotlightInput');
  const countEl = backdrop.querySelector('#crSpotlightCount');
  const clearBtn = backdrop.querySelector('#crSpotlightClear');
  const tagsStripEl = backdrop.querySelector('#crSpotlightTags');
  const listEl = backdrop.querySelector('#crSpotlightList');
  const previewEl = backdrop.querySelector('#crSpotlightPreview');

  /* Tag collection filter state (shared by detail #tag click & Spotlight blue tag strip) */
  let activeTagFilter = '';
  const ensureTagFilterBar = () => {
    let bar = document.getElementById('crTagFilterBar');
    if (bar) return bar;
    const anchor = document.getElementById('sidebarDateFilter') || document.getElementById('sidebarCalendar');
    if (!anchor) return null;
    bar = document.createElement('div');
    bar.id = 'crTagFilterBar';
    bar.className = 'cr-tag-filter-bar hidden';
    anchor.insertAdjacentElement('afterend', bar);
    return bar;
  };

  const applySidebarTagVisibility = (autoSelectFirst = false) => {
    const itemList = document.getElementById('itemList');
    if (!itemList) return;
    const rows = Array.from(itemList.querySelectorAll('.item[data-id]'));
    if (!activeTagFilter) {
      rows.forEach((r) => { r.style.removeProperty('display'); });
      itemList.querySelectorAll('.date-group').forEach((g) => { g.style.removeProperty('display'); });
      const bar = ensureTagFilterBar();
      if (bar) bar.classList.add('hidden');
      window.__crSyncNavGroup?.();
      return;
    }
    const allowed = new Set(
      cachedItems
        .filter((it) => Array.isArray(it.tags) && it.tags.includes(activeTagFilter))
        .map((it) => it.id)
    );
    let shown = 0;
    let firstVisible = null;
    let activeVisible = false;
    rows.forEach((r) => {
      const ok = allowed.has(r.dataset.id);
      if (ok) {
        r.style.removeProperty('display');
        shown += 1;
        if (!firstVisible) firstVisible = r;
        if (r.classList.contains('active')) activeVisible = true;
      } else {
        r.style.setProperty('display', 'none', 'important');
      }
    });
    /* Hide date groups that have no visible items beneath them (Plan C) */
    itemList.querySelectorAll('.date-group').forEach((g) => {
      const hasVis = Array.from(g.querySelectorAll('.item[data-id]')).some((r) => r.style.display !== 'none');
      if (hasVis) g.style.removeProperty('display');
      else g.style.setProperty('display', 'none', 'important');
    });
    const bar = ensureTagFilterBar();
    if (bar) {
      bar.innerHTML = `<span class="cr-tag-filter-pill"><span>#${escHtml(activeTagFilter)} · ${shown} 条</span><button type="button" class="cr-tag-filter-clear" aria-label="清除标签筛选">×</button></span>`;
      bar.classList.remove('hidden');
      bar.querySelector('.cr-tag-filter-clear')?.addEventListener('click', () => {
        activeTagFilter = '';
        applySidebarTagVisibility(false);
      });
    }
    window.__crSyncNavGroup?.();
    if (autoSelectFirst && !activeVisible && firstVisible) {
      firstVisible.click();
    }
  };

  /* Plan A + B: Visible-list navigation (Keyboard ↑/↓/J/K + Space play/pause + Right-card ‹ 2/7 › switcher) */
  const getVisibleSidebarRows = () => {
    const itemList = document.getElementById('itemList');
    if (!itemList) return [];
    return Array.from(itemList.querySelectorAll('.item[data-id]')).filter((r) => {
      if (r.style.display === 'none') return false;
      const g = r.closest('.date-group');
      if (g && g.style.display === 'none') return false;
      return true;
    });
  };

  const navigateRelative = (delta) => {
    const rows = getVisibleSidebarRows();
    if (!rows.length) return;
    const curIdx = rows.findIndex((r) => r.classList.contains('active'));
    const nextIdx = curIdx < 0 ? 0 : curIdx + delta;
    if (nextIdx < 0 || nextIdx >= rows.length) return;
    const target = rows[nextIdx];
    target.click();
    target.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  };

  window.__crSyncNavGroup = () => {
    const bar = document.getElementById('crTagFilterBar');
    let nav = document.getElementById('crNavGroup');
    if (!activeTagFilter || !bar || bar.classList.contains('hidden')) {
      if (nav) nav.remove();
      return;
    }
    if (!nav) {
      nav = document.createElement('div');
      nav.id = 'crNavGroup';
      nav.className = 'cr-nav-group';
      nav.innerHTML = `<button type="button" class="cr-nav-btn" data-nav="-1" aria-label="上一条">‹</button><span class="cr-nav-pos"></span><button type="button" class="cr-nav-btn" data-nav="1" aria-label="下一条">›</button>`;
      nav.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-nav]');
        if (!btn || btn.disabled) return;
        navigateRelative(Number(btn.dataset.nav));
      });
    }
    if (nav.parentElement !== bar) {
      bar.appendChild(nav);
    }
    const rows = getVisibleSidebarRows();
    const curIdx = rows.findIndex((r) => r.classList.contains('active'));
    const prevBtn = nav.querySelector('[data-nav="-1"]');
    const nextBtn = nav.querySelector('[data-nav="1"]');
    const posEl = nav.querySelector('.cr-nav-pos');
    if (rows.length <= 1 || curIdx < 0) {
      nav.style.display = 'none';
      return;
    }
    nav.style.display = '';
    prevBtn.disabled = curIdx <= 0;
    nextBtn.disabled = curIdx >= rows.length - 1;
    prevBtn.title = curIdx > 0 ? `上一条：${rows[curIdx - 1].textContent.trim().slice(0, 40)}` : '已是第一条';
    nextBtn.title = curIdx < rows.length - 1 ? `下一条：${rows[curIdx + 1].textContent.trim().slice(0, 40)}` : '已是最后一条';
    posEl.textContent = `${curIdx + 1}/${rows.length}`;
  };

  document.addEventListener('keydown', (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (backdrop.classList.contains('open')) return;
    const tag = (e.target?.tagName || '').toLowerCase();
    if (tag === 'input' || tag === 'textarea' || e.target?.isContentEditable) return;
    if (e.key === 'ArrowDown' || e.key === 'j' || e.key === 'J') {
      e.preventDefault();
      navigateRelative(1);
    } else if (e.key === 'ArrowUp' || e.key === 'k' || e.key === 'K') {
      e.preventDefault();
      navigateRelative(-1);
    } else if (e.key === ' ') {
      const media = document.querySelector('#documentStream video, #documentStream audio');
      if (media) {
        e.preventDefault();
        if (media.paused) media.play().catch(() => {});
        else media.pause();
      }
    }
  });

  /* Keep tag filter applied whenever app.js re-renders #itemList */
  const _itemListEl = document.getElementById('itemList');
  if (_itemListEl) {
    new MutationObserver(() => {
      if (activeTagFilter) applySidebarTagVisibility(false);
    }).observe(_itemListEl, { childList: true });
  }

  window.__crApplyTagFilter = async (tag) => {
    const clean = String(tag || '').trim().replace(/^#+/, '');
    if (!clean) return;
    if (!cachedItems.length) await fetchLocalCache();
    const dateFilter = document.getElementById('sidebarDateFilter');
    const clearDateBtn = document.getElementById('clearSidebarDate');
    if (dateFilter && !dateFilter.classList.contains('hidden') && clearDateBtn) {
      clearDateBtn.click();
    }
    activeTagFilter = clean;
    setTimeout(() => applySidebarTagVisibility(true), 60);
  };

  /* Clear tag filter automatically if user clicks a calendar date */
  document.getElementById('sidebarCalendar')?.addEventListener('click', () => {
    if (activeTagFilter) {
      activeTagFilter = '';
      applySidebarTagVisibility();
    }
  });

  const renderSpotlightTags = (raw) => {
    if (!tagsStripEl) return;
    const q = String(raw || '').trim();
    if (!q) {
      tagsStripEl.classList.add('hidden');
      tagsStripEl.innerHTML = '';
      return;
    }
    if (!cachedItems.length) {
      fetchLocalCache().then(() => {
        if (backdrop.classList.contains('open')) renderSpotlightTags(input.value.trim());
      });
      return;
    }
    const counts = new Map();
    cachedItems.forEach((it) => {
      (Array.isArray(it.tags) ? it.tags : []).forEach((t) => {
        if (t) counts.set(t, (counts.get(t) || 0) + 1);
      });
    });
    const isHashOnly = q === '#';
    const needle = q.replace(/^#+/, '').toLowerCase();
    const matched = Array.from(counts.entries())
      .filter(([t]) => isHashOnly || (needle && t.toLowerCase().includes(needle)))
      .sort((a, b) => b[1] - a[1])
      .slice(0, isHashOnly ? 18 : 8);

    if (!matched.length) {
      tagsStripEl.classList.add('hidden');
      tagsStripEl.innerHTML = '';
      return;
    }
    tagsStripEl.innerHTML = `<span class="cr-spotlight-tags-label">标签合集</span>` + matched.map(([t, c]) => (
      `<button type="button" class="cr-spotlight-tag-btn" data-cr-tag="${escHtml(t)}">#${escHtml(t)} <small>${c}</small></button>`
    )).join('');
    tagsStripEl.classList.remove('hidden');
  };

  tagsStripEl?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-cr-tag]');
    if (!btn) return;
    const tag = btn.dataset.crTag;
    closeSpotlight();
    window.__crApplyTagFilter?.(tag);
  });

  let abortCtrl = null;
  let searchTimer = null;

  const renderPreview = (tokens) => {
    const item = matches[activeIndex];
    if (!item) {
      previewEl.innerHTML = '';
      return;
    }
    let host = '';
    try {
      if (item.source_url) host = new URL(item.source_url).hostname.replace(/^www\./, '');
    } catch {}
    const renderFieldBadge = (field) => {
      if (!field) return '';
      return `<span class="cr-spotlight-badge" data-field="${escHtml(field)}">${escHtml(field)}</span>`;
    };
    const renderPreviewBlocks = (rawText, toks) => {
      if (!rawText) return '';
      return String(rawText).split(/\n\n+/).map((seg) => {
        const m = seg.match(/^【(AI 理解|框选|转写|OCR|备注|正文|标签|作者|附件|标题)】\s*([\s\S]*)$/);
        if (m) {
          return `<div class="cr-spotlight-preview-block">${renderFieldBadge(m[1])}<span class="cr-spotlight-preview-body">${highlightText(m[2], toks)}</span></div>`;
        }
        return `<p class="cr-spotlight-preview-text">${highlightText(seg, toks)}</p>`;
      }).join('');
    };
    previewEl.innerHTML = `
      <h3 class="cr-spotlight-preview-title">${highlightText(cleanTitle(item.title), tokens)}</h3>
      <div class="cr-spotlight-preview-meta">
        <span>${escHtml(formatDate(item.created_at))}</span>
        ${host ? `<span>· ${escHtml(host)}</span>` : ''}
        ${item.has_asr ? '<span>· 含转写</span>' : ''}
        ${item.has_ocr ? '<span>· 含 OCR</span>' : ''}
        ${item.has_ai ? '<span>· 含 AI 理解</span>' : ''}
      </div>
      ${item.cover_url
        ? `<img class="cr-spotlight-preview-cover" src="${escHtml(item.cover_url)}" alt="" loading="lazy" />`
        : (item.video_url ? `<video class="cr-spotlight-preview-cover" src="${escHtml(item.video_url)}#t=0.1" preload="metadata" muted playsinline></video>` : '')}
      ${renderPreviewBlocks(item.preview_text, tokens)}
    `;
  };

  const renderResults = () => {
    const raw = input.value.trim();
    clearBtn.classList.toggle('hidden', !raw);
    renderSpotlightTags(raw);
    const tokens = raw ? raw.toLowerCase().split(/\s+/).filter(Boolean) : [];
    countEl.textContent = tokens.length ? `${matches.length}` : '';
    activeIndex = Math.min(activeIndex, Math.max(0, matches.length - 1));

    if (!matches.length) {
      listEl.innerHTML = raw ? '<div class="cr-spotlight-empty">无匹配结果</div>' : '';
      previewEl.innerHTML = '';
      return;
    }

    listEl.innerHTML = matches.slice(0, 50).map((item, idx) => `
      <button type="button" class="cr-spotlight-item ${idx === activeIndex ? 'active' : ''}" data-spotlight-id="${escHtml(item.id)}" data-idx="${idx}">
        <div class="cr-spotlight-row-top">
          <span class="cr-spotlight-title">${highlightText(cleanTitle(item.title), tokens)}</span>
          <span class="cr-spotlight-date">${escHtml(formatDate(item.created_at))}</span>
        </div>
        ${item.snippet ? `<div class="cr-spotlight-snippet">${item.match_field ? `<span class="cr-spotlight-badge" data-field="${escHtml(item.match_field)}">${escHtml(item.match_field)}</span>` : ''}<span class="cr-spotlight-snippet-text">${highlightText(item.snippet, tokens)}</span></div>` : ''}
      </button>
    `).join('');
    renderPreview(tokens);
  };

  const fetchLocalCache = async () => {
    try {
      const res = await fetch('/api/items');
      if (!res.ok) return;
      const data = await res.json();
      cachedItems = (data.items || []).slice().sort((a, b) => (Date.parse(b.created_at) || 0) - (Date.parse(a.created_at) || 0));
    } catch {}
  };

  const instantLocalFilter = (q) => {
    const tokens = q ? q.toLowerCase().split(/\s+/).filter(Boolean) : [];
    const localHits = tokens.length
      ? cachedItems.filter((item) => {
          const hay = `${item.title || ''} ${item.id || ''} ${item.source_url || ''} ${item.user_note_preview || ''}`.toLowerCase();
          return tokens.every((t) => hay.includes(t));
        })
      : cachedItems.slice(0, 20);
    if (!localHits.length && matches.length && tokens.length) return;
    matches = localHits.slice(0, 40).map((item) => ({
      id: item.id,
      title: item.title || '',
      created_at: item.created_at || '',
      source_url: item.source_url || '',
      match_field: tokens.length ? '标题' : '',
      snippet: item.user_note_preview || '',
      preview_text: item.user_note_preview || '',
      cover_url: '',
      video_url: '',
      has_asr: false,
      has_ocr: false,
    }));
    activeIndex = 0;
    renderResults();
  };

  const searchCache = new Map();
  const runSearch = async (q) => {
    const apiQ = q === '#' ? '' : q.replace(/^#+/, '').trim();
    if (searchCache.has(apiQ)) {
      matches = searchCache.get(apiQ);
      activeIndex = 0;
      renderResults();
      return;
    }
    if (abortCtrl) abortCtrl.abort();
    abortCtrl = new AbortController();
    try {
      const res = await fetch(`/api/search?q=${encodeURIComponent(apiQ)}&limit=40`, { signal: abortCtrl.signal });
      if (!res.ok) return;
      const data = await res.json();
      const items = data.items || [];
      if (searchCache.size >= 30) searchCache.delete(searchCache.keys().next().value);
      searchCache.set(apiQ, items);
      if (input.value.trim() !== q) return;
      matches = items;
      activeIndex = 0;
      renderResults();
    } catch (err) {
      if (err && err.name === 'AbortError') return;
    }
  };

  const closeSpotlight = () => {
    backdrop.classList.remove('open');
  };

  const openSpotlight = () => {
    backdrop.classList.add('open');
    activeIndex = 0;
    input.focus();
    input.select();
    const q = input.value.trim();
    if (cachedItems.length) instantLocalFilter(q);
    else fetchLocalCache().then(() => { if (backdrop.classList.contains('open') && !matches.length) instantLocalFilter(input.value.trim()); });
    runSearch(q);
  };

  const selectItem = (id) => {
    const queryForFind = input.value.trim();
    closeSpotlight();
    if (!id) return;
    if (queryForFind) window.__crScheduleInPageFind?.(id, queryForFind);
    const clearDateBtn = document.getElementById('clearSidebarDate');
    const row = document.querySelector(`#itemList .item[data-id="${CSS.escape(id)}"]`);
    if (row) {
      row.click();
      row.scrollIntoView({ block: 'nearest' });
      return;
    }
    if (clearDateBtn && !document.getElementById('sidebarDateFilter')?.classList.contains('hidden')) {
      clearDateBtn.click();
      setTimeout(() => {
        const nextRow = document.querySelector(`#itemList .item[data-id="${CSS.escape(id)}"]`);
        if (nextRow) {
          nextRow.click();
          nextRow.scrollIntoView({ block: 'nearest' });
        } else {
          location.href = `/?item=${encodeURIComponent(id)}`;
        }
      }, 80);
      return;
    }
    location.href = `/?item=${encodeURIComponent(id)}`;
  };

  searchLabel.addEventListener('click', (event) => {
    event.preventDefault();
    event.stopPropagation();
    legacyInput.blur();
    openSpotlight();
  }, true);

  backdrop.addEventListener('click', (event) => {
    if (event.target === backdrop) closeSpotlight();
  });

  clearBtn.title = '关闭搜索';
  clearBtn.setAttribute('aria-label', '关闭搜索');
  clearBtn.addEventListener('click', () => {
    closeSpotlight();
  });

  let isComposing = false;
  const triggerSearchInput = () => {
    const q = input.value.trim();
    instantLocalFilter(q);
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => runSearch(q), 150);
  };
  input.addEventListener('compositionstart', () => { isComposing = true; clearTimeout(searchTimer); });
  input.addEventListener('compositionend', () => { isComposing = false; triggerSearchInput(); });
  input.addEventListener('input', (e) => {
    if (isComposing || e.isComposing) return;
    triggerSearchInput();
  });

  let previewRaf = 0;
  listEl.addEventListener('pointerover', (event) => {
    const btn = event.target.closest('[data-idx]');
    if (!btn) return;
    const idx = Number(btn.dataset.idx);
    if (!Number.isNaN(idx) && idx !== activeIndex) {
      activeIndex = idx;
      listEl.querySelectorAll('.cr-spotlight-item.active').forEach((el) => el.classList.remove('active'));
      btn.classList.add('active');
      if (previewRaf) cancelAnimationFrame(previewRaf);
      previewRaf = requestAnimationFrame(() => {
        previewRaf = 0;
        const raw = input.value.trim();
        const tokens = raw ? raw.toLowerCase().split(/\s+/).filter(Boolean) : [];
        renderPreview(tokens);
      });
    }
  });

  input.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      event.preventDefault();
      closeSpotlight();
    } else if (event.key === 'ArrowDown') {
      event.preventDefault();
      if (matches.length) {
        activeIndex = (activeIndex + 1) % Math.min(matches.length, 50);
        renderResults();
        listEl.querySelector('.cr-spotlight-item.active')?.scrollIntoView({ block: 'nearest' });
      }
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      if (matches.length) {
        const cap = Math.min(matches.length, 50);
        activeIndex = (activeIndex - 1 + cap) % cap;
        renderResults();
        listEl.querySelector('.cr-spotlight-item.active')?.scrollIntoView({ block: 'nearest' });
      }
    } else if (event.key === 'Enter') {
      event.preventDefault();
      const target = matches[activeIndex];
      if (target) selectItem(target.id);
    }
  });

  listEl.addEventListener('click', (event) => {
    const btn = event.target.closest('[data-spotlight-id]');
    if (btn) selectItem(btn.dataset.spotlightId);
  });

  document.addEventListener('keydown', (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      if (backdrop.classList.contains('open')) closeSpotlight();
      else openSpotlight();
    }
  });
})();

/* ==========================================================================
   Zero-Dock, Zero-Modal Right Canvas & Sidebar Hover-Archive (2026-11-28)
   ========================================================================== */
(() => {
  const ARCHIVE_SVG = '<svg aria-hidden="true" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="4" rx="1"></rect><path d="M5 8v10a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8"></path><path d="M10 12h4"></path></svg>';
  const COPY_SVG = '<svg aria-hidden="true" viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>';
  const CHECK_SVG = '<svg aria-hidden="true" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 4.5 4.5L19 7"></path></svg>';

  const getActiveItemId = () => {
    const taskId = document.getElementById('taskId')?.textContent?.trim();
    if (taskId) return taskId;
    if (document.body.classList.contains('cr-archive-mode')) {
      const archActive = document.querySelector('#crArchivedList .item.active');
      if (archActive?.dataset?.id) return archActive.dataset.id;
    }
    const active = document.querySelector('#itemList .item.active');
    if (active?.dataset?.id) return active.dataset.id;
    return new URLSearchParams(location.search).get('item') || '';
  };

  const reloadCurrentItem = () => {
    const id = getActiveItemId();
    if (id && typeof window.openItem === 'function') {
      window.openItem(id, !document.body.classList.contains('cr-archive-mode'));
      return;
    }
    const row = id && document.querySelector(`#itemList .item[data-id="${CSS.escape(id)}"]`);
    if (row) row.click();
    else document.getElementById('refresh')?.click();
  };

  /* 1. Sidebar hover button: replace Edit with Archive */
  const list = document.getElementById('itemList');
  if (list) {
    const patchArchiveButtons = () => {
      list.querySelectorAll('.item-title-edit').forEach((btn) => {
        if (btn.dataset.crArchivePatched) return;
        btn.dataset.crArchivePatched = '1';
        btn.title = '归档';
        btn.setAttribute('aria-label', '归档这条记录');
        btn.innerHTML = ARCHIVE_SVG;
      });
    };

    list.addEventListener('click', async (event) => {
      const btn = event.target.closest('.item-title-edit');
      if (!btn) return;
      event.preventDefault();
      event.stopPropagation();
      const itemId = btn.dataset.editListTitle || btn.closest('.item')?.dataset?.id;
      if (!itemId) return;
      btn.disabled = true;
      try {
        const res = await fetch(`/api/items/${encodeURIComponent(itemId)}/outcome`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ outcome: 'completed_vault', destination: '' }),
        });
        if (!res.ok) throw new Error('归档失败');
        document.getElementById('refresh')?.click();
      } catch (err) {
        btn.disabled = false;
        alert(err?.message || '归档失败');
      }
    }, true);

    new MutationObserver(patchArchiveButtons).observe(list, { childList: true, subtree: true });
    patchArchiveButtons();
  }

  /* 2. Pinned pill row directly under detail title: [source link ↗] [copy] */
  const titleWrap = document.querySelector('#detail .title-wrap');
  const headPills = document.createElement('div');
  headPills.id = 'crHeadPills';
  headPills.className = 'cr-head-pills';
  if (titleWrap) titleWrap.appendChild(headPills);

  const createCopyBtn = () => {
    const copyBtn = document.createElement('button');
    copyBtn.id = 'crTopCopyBtn';
    copyBtn.type = 'button';
    copyBtn.className = 'cr-head-pill';
    copyBtn.innerHTML = `${COPY_SVG}<span>复制</span>`;
    copyBtn.addEventListener('click', async () => {
      const itemId = getActiveItemId();
      try {
        const res = itemId ? await fetch(`/api/items/${encodeURIComponent(itemId)}`) : null;
        const item = res && res.ok ? (await res.json()).item : null;
        if (item) {
          const rawTitle = String(item.title || item.custom_title || '未命名记录').trim();
          const preferredTitle = String(item.custom_title || item.title || '未命名记录').trim();
          const titleFirstLine = (typeof window.displayTitle === 'function' ? window.displayTitle(preferredTitle) : preferredTitle).split(/\r?\n/)[0].trim() || '未命名记录';
          const lines = [`# ${titleFirstLine}`];
          const meta = [];
          if (item.source_url) meta.push(`- 来源：${item.source_url}`);
          const author = item.author || item.media?.author || item.media?.video?.author || '';
          if (author) meta.push(`- 作者：${author}`);
          if (item.created_at) meta.push(`- 时间：${String(item.created_at).replace('T', ' ').slice(0, 16)}`);
          const tags = Array.isArray(item.tags) ? item.tags.filter(Boolean) : [];
          if (tags.length) meta.push(`- 标签：${tags.map((t) => (String(t).startsWith('#') ? t : `#${t}`)).join(' ')}`);
          if (meta.length) lines.push('', ...meta);

          if (rawTitle.includes('\n')) {
            const restDesc = rawTitle.split(/\r?\n/).slice(1).join('\n').trim();
            if (restDesc) lines.push('', '## 原文文案', restDesc);
          }

          const notes = (item.sources || [])
            .filter((s) => s.text && (s.role === 'user_note' || !item.source_url))
            .map((s) => s.text.trim())
            .filter(Boolean);
          if (notes.length) {
            lines.push('', '## 我的备注', notes.join('\n\n'));
          }

          const rawTimeline = (item.timeline || []).filter((b) => b.text && String(b.text).trim());
          const timeline = rawTimeline
            .map((b, i) => ({ b, i }))
            .sort((x, y) => {
              const sa = x.b.start != null ? Number(x.b.start) : 1e9;
              const sb = y.b.start != null ? Number(y.b.start) : 1e9;
              return sa !== sb ? sa - sb : x.i - y.i;
            })
            .map((x) => x.b);

          if (timeline.length) {
            lines.push('', '## 转写与画面文字');
            for (const b of timeline) {
              const txt = String(b.text)
                .replace(/^画面\s*OCR[：:]\s*/i, '')
                .replace(/\s*当时语境[：:]\s*尚未生成[。.]?\s*$/g, '')
                .trim();
              if (!txt) continue;
              const isCrop = b.source === 'crop_ocr';
              const isOcr = b.type && b.type !== 'speech';
              const ts = b.start != null
                ? `[${String(Math.floor(Number(b.start) / 60)).padStart(2, '0')}:${String(Math.floor(Number(b.start) % 60)).padStart(2, '0')}] `
                : '';
              const prefix = isCrop ? '[框选] ' : (isOcr ? '[画面 OCR] ' : '');
              lines.push(`- ${ts}${prefix}${txt}`);
            }
          }
          await navigator.clipboard.writeText(lines.join('\n'));
        } else {
          document.getElementById('copyOnly')?.click();
        }
      } catch {
        document.getElementById('copyOnly')?.click();
      }
      copyBtn.classList.add('copied');
      const span = copyBtn.querySelector('span');
      if (span) span.textContent = '已复制';
      setTimeout(() => {
        copyBtn.classList.remove('copied');
        if (span) span.textContent = '复制';
      }, 1300);
    });
    return copyBtn;
  };

  /* 3. Inline collapsible caption bar beneath each video & image + Long-press multi-select */
  const stream = document.getElementById('documentStream');
  if (!stream) return;

  const selectedAssets = new Set();
  const autoExpandAssets = new Set();
  window.__crAutoExpandAssets = autoExpandAssets;
  let selectMode = false;

  const selectBar = document.createElement('div');
  selectBar.id = 'crSelectBar';
  selectBar.className = 'cr-select-bar';
  selectBar.innerHTML = `
    <span id="crSelectCount" class="cr-select-count">已选 0 项</span>
    <button id="crSelectDownload" type="button" class="cr-select-btn primary">下载所选</button>
    <button id="crSelectAll" type="button" class="cr-select-btn">全选</button>
    <button id="crSelectCancel" type="button" class="cr-select-btn">取消</button>
  `;
  document.body.appendChild(selectBar);

  const syncSelectUI = () => {
    document.body.classList.toggle('cr-select-mode', selectMode);
    selectBar.classList.toggle('open', selectMode);
    const countEl = document.getElementById('crSelectCount');
    if (countEl) countEl.textContent = `已选 ${selectedAssets.size} 项`;
    stream.querySelectorAll('.document-asset[data-asset-id]').forEach((el) => {
      el.classList.toggle('cr-selected', selectedAssets.has(el.dataset.assetId));
    });
  };

  const exitSelectMode = () => {
    selectMode = false;
    selectedAssets.clear();
    syncSelectUI();
  };

  document.getElementById('crSelectCancel')?.addEventListener('click', exitSelectMode);

  document.getElementById('crSelectAll')?.addEventListener('click', () => {
    const all = [...stream.querySelectorAll('.document-asset[data-asset-id]')].map((el) => el.dataset.assetId);
    if (selectedAssets.size === all.length) selectedAssets.clear();
    else all.forEach((id) => selectedAssets.add(id));
    syncSelectUI();
  });

  document.getElementById('crSelectDownload')?.addEventListener('click', () => {
    const ids = [...selectedAssets];
    if (!ids.length) return;
    if (ids.length === 1) {
      const el = stream.querySelector(`.document-asset[data-asset-id="${CSS.escape(ids[0])}"]`);
      const href = el?.querySelector('a[download]')?.getAttribute('href');
      if (href && href !== '#') {
        const a = document.createElement('a');
        a.href = href;
        a.download = '';
        document.body.appendChild(a);
        a.click();
        a.remove();
        exitSelectMode();
        return;
      }
    }
    const itemId = getActiveItemId();
    if (!itemId) return;
    const params = new URLSearchParams({ assets: ids.join(',') });
    const a = document.createElement('a');
    a.href = `/api/items/${encodeURIComponent(itemId)}/export.zip?${params}`;
    a.download = `${itemId}-原件.zip`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    exitSelectMode();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && selectMode) {
      event.preventDefault();
      exitSelectMode();
    }
  });

  const detailCache = new Map();
  window.__crDetailCache = detailCache;
  if (typeof window.fetch === 'function' && !window.fetch._crDetailTapWrapped) {
    const origFetch = window.fetch.bind(window);
    const tappedFetch = async function (input, init) {
      const res = await origFetch(input, init);
      try {
        const urlStr = typeof input === 'string' ? input : (input?.url || '');
        const method = String(init?.method || 'GET').toUpperCase();
        const m = method === 'GET' && urlStr.match(/\/api\/items\/([^/?#]+)$/);
        if (m && res.ok) {
          const itemId = decodeURIComponent(m[1]);
          res.clone().json().then((data) => {
            if (data && data.item) detailCache.set(itemId, data.item);
          }).catch(() => {});
        }
      } catch {}
      return res;
    };
    tappedFetch._crDetailTapWrapped = true;
    window.fetch = tappedFetch;
  }
  const fetchDetail = async (itemId) => {
    if (!itemId) return null;
    if (detailCache.has(itemId)) return detailCache.get(itemId);
    try {
      const res = await fetch(`/api/items/${encodeURIComponent(itemId)}`);
      if (!res.ok) return null;
      const data = await res.json();
      if (data && data.item) {
        detailCache.set(itemId, data.item);
        return data.item;
      }
    } catch {}
    return null;
  };

  const fmtSec = (s) => {
    const n = Math.max(0, Math.floor(Number(s) || 0));
    const m = Math.floor(n / 60);
    const r = n % 60;
    return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
  };

  const NOTE_SVG = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M5 4h14a1 1 0 0 1 1 1v10l-5 5H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1Z"></path><path d="M14 20v-5h5"></path></svg>';

  let activePopoverClose = null;
  document.addEventListener('pointerdown', (e) => {
    if (activePopoverClose && !e.target.closest('.cr-note-wrap')) {
      activePopoverClose();
    }
  });

  const syncHeadPills = (detail) => {
    if (!headPills) return;
    headPills.innerHTML = '';
    activePopoverClose = null;
    const url = detail?.source_url;
    if (url) {
      let host = url;
      try { host = new URL(url).hostname; } catch {}
      const a = document.createElement('a');
      a.className = 'cr-head-pill';
      a.href = url;
      a.target = '_blank';
      a.rel = 'noreferrer';
      a.innerHTML = `<span>${host.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</span><span>↗</span>`;
      headPills.appendChild(a);
    }
    headPills.appendChild(createCopyBtn());

    const seenNotes = new Set();
    const noteLines = [];
    for (const n of (detail?.user_notes || [])) {
      const t = String((typeof n === 'object' ? n?.text : n) || '').trim();
      if (t && !seenNotes.has(t)) { seenNotes.add(t); noteLines.push(t); }
    }
    for (const s of (detail?.sources || [])) {
      if (s.role === 'user_note' && s.text) {
        const t = String(s.text).trim();
        if (t && !seenNotes.has(t)) { seenNotes.add(t); noteLines.push(t); }
      }
    }
    const currentText = noteLines.join('\n');

    const wrap = document.createElement('div');
    wrap.className = 'cr-note-wrap';

    const aiList = Array.isArray(detail?.ai_analyses) ? detail.ai_analyses : [];
    if (aiList.length) {
      const aiJump = document.createElement('button');
      aiJump.type = 'button';
      aiJump.className = 'cr-head-pill cr-ai-pill-jump';
      aiJump.innerHTML = `<span class="cr-ai-spark">✦</span><span>AI 理解 · ${aiList.length}</span>`;
      aiJump.addEventListener('click', () => {
        const host = document.getElementById('crAiAnalysisHost');
        if (host) {
          host.querySelector('.cr-ai-list')?.classList.remove('hidden');
          host.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      });
      headPills.appendChild(aiJump);
    }
    window.__crRenderAiAnalyses?.(detail);

    const noteBtn = document.createElement('button');
    noteBtn.type = 'button';
    noteBtn.className = `cr-head-pill${currentText ? ' has-note' : ''}`;
    noteBtn.innerHTML = `${NOTE_SVG}<span>备注</span>${currentText ? '<i class="cr-note-dot"></i>' : ''}`;

    const pop = document.createElement('div');
    pop.className = 'cr-sticky-popover';
    pop.innerHTML = `<div class="cr-sticky-head"><span>便签备注</span><span style="display:inline-flex;align-items:center;gap:6px"><button type="button" class="cr-sticky-ts-insert hidden" id="crStickyInsertTs" title="插入当前播放时间戳"></button><span id="crStickyStatus"></span></span></div>`;
    const viewEl = document.createElement('div');
    viewEl.className = 'cr-sticky-view hidden';
    const ta = document.createElement('textarea');
    ta.className = 'cr-sticky-body';
    ta.spellcheck = false;
    ta.value = currentText;
    ta.placeholder = '随手记一句想法…（清空即删除）';
    pop.appendChild(viewEl);
    pop.appendChild(ta);

    const insertTsBtn = pop.querySelector('#crStickyInsertTs');
    const getActiveMedia = () => document.querySelector('#documentStream video, #documentStream audio');

    const syncInsertTsLabel = () => {
      const m = getActiveMedia();
      if (!m || !insertTsBtn) {
        insertTsBtn?.classList.add('hidden');
        return;
      }
      insertTsBtn.classList.remove('hidden');
      insertTsBtn.textContent = `+ ${fmtSec(m.currentTime || 0)}`;
    };

    const hasRichNoteSyntax = (raw) => {
      if (!raw || !raw.trim()) return false;
      if (getActiveMedia() && /\[(?:\d{1,2}:)?\d{1,2}:\d{2}\]/.test(raw)) return true;
      return /\[\[[^\]\n]+\]\]|\*\*[^*\n]+\*\*|`[^`\n]+`|(?:^|\n)\s*(?:#{1,4}\s+|>\s?|[-*•]\s+)/.test(raw);
    };

    const renderRichNoteView = () => {
      const raw = ta.value;
      const escHtml = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
      const renderInline = (line) => {
        const tokens = [];
        const stash = (html) => {
          const idx = tokens.length;
          tokens.push(html);
          return `\u0000T${idx}\u0000`;
        };
        let out = escHtml(line);
        // 1. Inline code
        out = out.replace(/`([^`\n]+)`/g, (_, code) => stash(`<code class="cr-sticky-code">${code}</code>`));
        // 2. Obsidian [[path|alias]] or [[path]] -> clickable obsidian://open link
        out = out.replace(/\[\[([^\]\n]+)\]\]/g, (_, inner) => {
          const parts = inner.split('|');
          const rawTarget = (parts[0] || '').trim().replace(/\.md$/i, '');
          const alias = (parts[1] || '').trim();
          const baseName = rawTarget.split('/').pop() || rawTarget;
          const label = alias || baseName;
          const href = `obsidian://open?file=${encodeURIComponent(rawTarget)}`;
          return stash(`<a class="cr-sticky-wikilink" href="${href}" title="在 Obsidian 中打开：${rawTarget}"><span class="cr-sticky-wikilink-icon">↗</span><span>${label}</span></a>`);
        });
        // 3. Playback timestamp chips [MM:SS]
        if (getActiveMedia()) {
          out = out.replace(/\[(?:(\d{1,2}):)?(\d{1,2}):(\d{2})\]/g, (full, h, m, s) => {
            const total = (h ? Number(h) : 0) * 3600 + Number(m) * 60 + Number(s);
            const label = full.slice(1, -1);
            return stash(`<button type="button" class="cr-sticky-ts-chip" data-note-seek="${total}">▸ ${label}</button>`);
          });
        }
        // 4. Bold **text** and italic *text*
        out = out.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
        out = out.replace(/(^|[^\w*])\*([^*\s][^*\n]*?)\*(?!\*)/g, '$1<em>$2</em>');
        return out.replace(/\u0000T(\d+)\u0000/g, (_, idx) => tokens[Number(idx)] || '');
      };

      const lines = raw.split(/\r?\n/);
      const htmlParts = [];
      for (const line of lines) {
        if (!line.trim()) {
          htmlParts.push('<div class="cr-sticky-gap"></div>');
          continue;
        }
        const hMatch = line.match(/^\s*(#{1,4})\s+(.+)$/);
        if (hMatch) {
          const lvl = hMatch[1].length;
          htmlParts.push(`<div class="cr-sticky-h cr-sticky-h${lvl}">${renderInline(hMatch[2])}</div>`);
          continue;
        }
        const qMatch = line.match(/^\s*>\s?(.*)$/);
        if (qMatch) {
          htmlParts.push(`<div class="cr-sticky-quote">${renderInline(qMatch[1])}</div>`);
          continue;
        }
        const liMatch = line.match(/^\s*[-*•]\s+(.+)$/);
        if (liMatch) {
          htmlParts.push(`<div class="cr-sticky-li"><span class="cr-sticky-bullet">•</span><span>${renderInline(liMatch[1])}</span></div>`);
          continue;
        }
        htmlParts.push(`<div class="cr-sticky-p">${renderInline(line)}</div>`);
      }
      viewEl.innerHTML = htmlParts.join('');
    };

    const enterEditMode = (focusEnd = true) => {
      viewEl.classList.add('hidden');
      ta.classList.remove('hidden');
      if (focusEnd) {
        requestAnimationFrame(() => {
          ta.focus();
          ta.setSelectionRange(ta.value.length, ta.value.length);
        });
      }
    };

    const enterViewMode = () => {
      if (hasRichNoteSyntax(ta.value)) {
        renderRichNoteView();
        ta.classList.add('hidden');
        viewEl.classList.remove('hidden');
      } else {
        enterEditMode(true);
      }
    };

    viewEl.addEventListener('click', (e) => {
      const link = e.target.closest('a.cr-sticky-wikilink');
      if (link) {
        e.stopPropagation();
        return;
      }
      const btn = e.target.closest('[data-note-seek]');
      if (btn) {
        e.stopPropagation();
        const m = getActiveMedia();
        if (m) {
          m.currentTime = Number(btn.dataset.noteSeek) || 0;
          m.play().catch(() => {});
        }
        return;
      }
      enterEditMode(true);
    });

    insertTsBtn?.addEventListener('click', (e) => {
      e.preventDefault();
      const m = getActiveMedia();
      if (!m) return;
      if (ta.classList.contains('hidden')) enterEditMode(false);
      const stamp = `[${fmtSec(m.currentTime || 0)}] `;
      const start = ta.selectionStart ?? ta.value.length;
      const end = ta.selectionEnd ?? ta.value.length;
      const prefix = start > 0 && ta.value[start - 1] !== '\n' ? '\n' : '';
      ta.value = ta.value.slice(0, start) + prefix + stamp + ta.value.slice(end);
      const nextPos = start + prefix.length + stamp.length;
      ta.focus();
      ta.setSelectionRange(nextPos, nextPos);
    });

    let tsTimer = null;

    let savedText = currentText;
    let saving = false;

    const saveIfChanged = async () => {
      if (saving) return;
      const nextVal = ta.value.trim();
      if (nextVal === savedText) return;
      saving = true;
      const statusEl = pop.querySelector('#crStickyStatus');
      if (statusEl) statusEl.textContent = '保存中…';
      const curId = getActiveItemId();
      try {
        const res = await fetch(`/api/items/${encodeURIComponent(curId)}/note`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ note: nextVal, replace: true }),
        });
        if (!res.ok) throw new Error('保存失败');
        savedText = nextVal;
        detailCache.delete(curId);
        noteBtn.classList.toggle('has-note', Boolean(nextVal));
        noteBtn.innerHTML = `${NOTE_SVG}<span>备注</span>${nextVal ? '<i class="cr-note-dot"></i>' : ''}`;
        if (statusEl) statusEl.textContent = '已保存';
      } catch {
        if (statusEl) statusEl.textContent = '保存失败';
      } finally {
        saving = false;
      }
    };

    const closePop = () => {
      if (!pop.classList.contains('open')) return;
      pop.classList.remove('open');
      if (tsTimer) { clearInterval(tsTimer); tsTimer = null; }
      activePopoverClose = null;
      saveIfChanged();
    };

    noteBtn.addEventListener('click', () => {
      if (pop.classList.contains('open')) {
        closePop();
      } else {
        pop.classList.add('open');
        activePopoverClose = closePop;
        const statusEl = pop.querySelector('#crStickyStatus');
        if (statusEl) statusEl.textContent = '';
        syncInsertTsLabel();
        enterViewMode();
        if (tsTimer) clearInterval(tsTimer);
        tsTimer = setInterval(syncInsertTsLabel, 500);
      }
    });

    ta.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        ta.value = savedText;
        pop.classList.remove('open');
        activePopoverClose = null;
      }
    });

    wrap.appendChild(noteBtn);
    wrap.appendChild(pop);
    headPills.appendChild(wrap);

    /* #tag pills + inline "+ #" add button */
    let currentTags = Array.isArray(detail?.tags) ? [...detail.tags] : [];
    const tagGroup = document.createElement('span');
    tagGroup.style.display = 'contents';

    const saveTags = async (nextTags) => {
      const curId = getActiveItemId();
      if (!curId) return;
      try {
        const res = await fetch(`/api/items/${encodeURIComponent(curId)}/tags`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ tags: nextTags }),
        });
        if (!res.ok) return;
        const data = await res.json();
        currentTags = data.tags || nextTags;
        detailCache.delete(curId);
        renderTags();
      } catch {}
    };

    const renderTags = () => {
      tagGroup.innerHTML = '';
      currentTags.forEach((t) => {
        const pill = document.createElement('span');
        pill.className = 'cr-tag-pill';
        const txt = document.createElement('span');
        txt.className = 'cr-tag-pill-text';
        txt.title = `查看 #${t} 合集`;
        txt.textContent = `#${t}`;
        txt.addEventListener('click', () => window.__crApplyTagFilter?.(t));
        pill.appendChild(txt);
        const rm = document.createElement('button');
        rm.type = 'button';
        rm.className = 'cr-tag-remove';
        rm.title = '移除标签';
        rm.textContent = '×';
        rm.addEventListener('click', () => saveTags(currentTags.filter((x) => x !== t)));
        pill.appendChild(rm);
        tagGroup.appendChild(pill);
      });

      const addTagBtn = document.createElement('button');
      addTagBtn.type = 'button';
      addTagBtn.className = 'cr-head-pill';
      addTagBtn.title = '添加标签';
      addTagBtn.textContent = '+ #';
      addTagBtn.addEventListener('click', () => {
        const inp = document.createElement('input');
        inp.className = 'cr-tag-input';
        inp.placeholder = '标签名…';
        inp.maxLength = 24;
        let done = false;
        const finish = (commit) => {
          if (done) return;
          done = true;
          const val = inp.value.trim().replace(/^#+/, '');
          if (commit && val && !currentTags.includes(val)) {
            saveTags([...currentTags, val]);
          } else {
            renderTags();
          }
        };
        inp.addEventListener('keydown', (e) => {
          if (e.key === 'Enter') { e.preventDefault(); finish(true); }
          else if (e.key === 'Escape') { e.preventDefault(); finish(false); }
        });
        inp.addEventListener('blur', () => finish(true));
        addTagBtn.replaceWith(inp);
        inp.focus();
      });
      tagGroup.appendChild(addTagBtn);
    };

    renderTags();
    headPills.appendChild(tagGroup);
    window.__crSyncNavGroup?.();
  };

  let editingNote = false;
  const syncTopNotes = () => {};

  const ASR_ACTIVE_STATES = new Set(['processing', 'queued', 'resolving', 'downloading', 'extracting_audio', 'transcribing']);
  const isAsrInProgress = (detail) => ASR_ACTIVE_STATES.has(String(detail?.job_state || '').toLowerCase());
  let asrPollTimer = null;
  let asrPollItemId = null;

  const stopAsrHotRefresh = () => {
    if (asrPollTimer) {
      clearTimeout(asrPollTimer);
      asrPollTimer = null;
    }
    asrPollItemId = null;
  };

  const renderAudioAsrUi = (audioEl, audioTag, detail, sourceBlocks) => {
    audioEl.querySelectorAll('[data-cr-audio-asr-bar], [data-cr-audio-asr-panel]').forEach((n) => n.remove());
    const speechBlocks = sourceBlocks.filter((b) => b.text && String(b.text).trim());
    const bar = document.createElement('div');
    bar.className = 'cr-media-bar';
    bar.dataset.crAudioAsrBar = '1';

    if (speechBlocks.length) {
      const toggleBtn = document.createElement('button');
      toggleBtn.type = 'button';
      toggleBtn.className = 'cr-media-action';
      toggleBtn.dataset.crToggle = '1';
      toggleBtn.textContent = `▸ 展开转写（${speechBlocks.length} 段）`;
      const panel = document.createElement('div');
      panel.className = 'cr-inline-text hidden';
      panel.dataset.crAudioAsrPanel = '1';
      const COLLAPSE_SVG = '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m18 15-6-6-6 6"/></svg>';
      panel.innerHTML = speechBlocks.map((b) => {
        const tsBtn = b.start != null
          ? `<button type="button" class="cr-inline-ts" data-seek="${Number(b.start) || 0}">${fmtSec(b.start)}</button>`
          : '';
        return `<div class="cr-inline-line">${tsBtn}<span>${String(b.text).replace(/&/g, '&amp;').replace(/</g, '&lt;')}</span></div>`;
      }).join('') + `<div class="cr-inline-copy-row cr-inline-copy-row-centered"><button type="button" class="cr-ocr-collapse-icon" data-cr-collapse-inline title="收起转写" aria-label="收起转写">${COLLAPSE_SVG}</button><span style="flex:1"></span><button type="button" class="cr-ocr-link" data-cr-copy-inline>复制全文</button></div>`;

      panel.addEventListener('click', (e) => {
        if (e.target.closest('[data-cr-collapse-inline]')) {
          toggleBtn.click();
          bar.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
          return;
        }
        const seekBtn = e.target.closest('[data-seek]');
        if (seekBtn) {
          audioTag.currentTime = Number(seekBtn.dataset.seek) || 0;
          audioTag.play().catch(() => {});
          return;
        }
        const copyBtn = e.target.closest('[data-cr-copy-inline]');
        if (copyBtn) {
          const txt = speechBlocks.map((b) => String(b.text || '').trim()).filter(Boolean).join('\n');
          navigator.clipboard?.writeText(txt).catch(() => {});
          const old = copyBtn.textContent;
          copyBtn.textContent = '已复制';
          setTimeout(() => { copyBtn.textContent = old; }, 1200);
        }
      });
      toggleBtn.addEventListener('click', () => {
        const hidden = panel.classList.toggle('hidden');
        toggleBtn.textContent = hidden ? `▸ 展开转写（${speechBlocks.length} 段）` : `▾ 收起转写（${speechBlocks.length} 段）`;
      });
      bar.appendChild(toggleBtn);
      audioEl.appendChild(bar);
      audioEl.appendChild(panel);
    } else if (isAsrInProgress(detail)) {
      const hint = document.createElement('span');
      hint.className = 'cr-media-action';
      hint.style.cursor = 'default';
      hint.textContent = '转写中…';
      bar.appendChild(hint);
      audioEl.appendChild(bar);
    } else if (String(detail?.job_state || '').startsWith('failed')) {
      const errMsg = detail?.job_error?.user_message || detail?.job_error?.message || '转写失败';
      const errPill = document.createElement('span');
      errPill.className = 'cr-media-action is-error';
      errPill.style.cursor = 'default';
      errPill.title = errMsg;
      errPill.textContent = '转写失败';
      bar.appendChild(errPill);
      const retryBtn = document.createElement('button');
      retryBtn.type = 'button';
      retryBtn.className = 'cr-media-action';
      retryBtn.textContent = '↻ 重试转写';
      retryBtn.addEventListener('click', async () => {
        const curId = getActiveItemId();
        if (!curId) return;
        retryBtn.disabled = true;
        retryBtn.textContent = '已重新提交…';
        await fetch(`/api/items/${encodeURIComponent(curId)}/retry-asr`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
        detailCache.delete(curId);
        scheduleAsrHotRefresh(curId, { ...detail, job_state: 'processing' }, 0);
      });
      bar.appendChild(retryBtn);
      audioEl.appendChild(bar);
    } else if (detail?.asr?.no_speech) {
      const hint = document.createElement('span');
      hint.className = 'cr-media-action';
      hint.style.cursor = 'default';
      hint.style.opacity = '0.62';
      hint.textContent = '无人声转写';
      bar.appendChild(hint);
      audioEl.appendChild(bar);
    }
  };

  const scheduleAsrHotRefresh = (itemId, detail, attempt = 0) => {
    if (!itemId || !isAsrInProgress(detail)) {
      if (asrPollItemId === itemId) stopAsrHotRefresh();
      return;
    }
    if (attempt >= 150) {
      stopAsrHotRefresh();
      return;
    }
    if (asrPollItemId === itemId && asrPollTimer) return;
    stopAsrHotRefresh();
    asrPollItemId = itemId;
    asrPollTimer = setTimeout(async () => {
      asrPollTimer = null;
      if (getActiveItemId() !== itemId) {
        stopAsrHotRefresh();
        return;
      }
      if (document.hidden) {
        scheduleAsrHotRefresh(itemId, detail, attempt + 1);
        return;
      }
      try {
        const res = await fetch(`/api/items/${encodeURIComponent(itemId)}`, { cache: 'no-store' });
        if (!res.ok || getActiveItemId() !== itemId) {
          stopAsrHotRefresh();
          return;
        }
        const data = await res.json();
        const fresh = data?.item;
        if (!fresh) {
          scheduleAsrHotRefresh(itemId, detail, attempt + 1);
          return;
        }
        detailCache.set(itemId, fresh);
        const freshTimeline = Array.isArray(fresh.timeline) ? fresh.timeline : [];
        const hasSpeech = freshTimeline.some((b) => b.text && String(b.text).trim());
        if (hasSpeech || !isAsrInProgress(fresh)) {
          stopAsrHotRefresh();
          /* In-place hot swap without touching <audio> or <video> playback state */
          stream.querySelectorAll('.document-source').forEach((sourceEl) => {
            const sourceId = sourceEl.dataset.sourceId || '';
            const sourceBlocks = freshTimeline.filter((b) => !sourceId || !b.source_item_id || b.source_item_id === sourceId);
            if (!sourceEl.querySelector('.document-video-card')) {
              sourceEl.querySelectorAll('.document-audio[data-asset-id]').forEach((audioEl) => {
                const audioTag = audioEl.querySelector('audio');
                if (audioTag) renderAudioAsrUi(audioEl, audioTag, fresh, sourceBlocks);
              });
            }
            sourceEl.querySelectorAll('.document-video-card[data-asset-id]').forEach((videoEl) => {
              videoEl.querySelectorAll(':scope > .cr-media-bar, :scope > .cr-inline-text, :scope > .cr-select-check').forEach((n) => n.remove());
              delete videoEl.dataset.crEnhanced;
            });
          });
          if (stream.querySelector('.document-video-card[data-asset-id]')) {
            enhanceDocumentAssets();
          }
          return;
        }
        scheduleAsrHotRefresh(itemId, fresh, attempt + 1);
      } catch {
        scheduleAsrHotRefresh(itemId, detail, attempt + 1);
      }
    }, 4000);
  };

  const enhanceDocumentAssets = async () => {
    if (selectMode) exitSelectMode();
    const itemId = getActiveItemId();
    const detail = await fetchDetail(itemId);
    if (getActiveItemId() !== itemId) return;
    syncHeadPills(detail);
    syncTopNotes(detail);
    const fullTimeline = Array.isArray(detail?.timeline) ? detail.timeline : [];

    /* Dual-mode Markdown document renderer + click-to-edit raw source for .document-text */
    const hasDocMarkdown = (raw) => {
      if (!raw) return false;
      return /```|\[\[[^\]\n]+\]\]|\*\*[^*\n]+\*\*|==[^=\n]+==|~~[^~\n]+~~|`[^`\n]+`|\[[^\]\n]+\]\(https?:\/\/|(?:^|\n)\s*(?:#{1,4}\s+|>\s?|[-*•]\s+|\d+\.\s+|(?:---|\*\*\*|___)\s*$|\|.+\|)/m.test(raw);
    };

    const renderDocMarkdown = (raw) => {
      const escHtml = (s) => String(s || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');

      const renderInline = (line) => {
        const tokens = [];
        const stash = (html) => {
          const idx = tokens.length;
          tokens.push(html);
          return `\u0000M${idx}\u0000`;
        };
        let out = escHtml(line);
        // 1. Inline code
        out = out.replace(/`([^`\n]+)`/g, (_, code) => stash(`<code class="cr-md-code">${code}</code>`));
        // 2. Obsidian [[path|alias]] or [[path]]
        out = out.replace(/\[\[([^\]\n]+)\]\]/g, (_, inner) => {
          const parts = inner.split('|');
          const rawEsc = (parts[0] || '').trim().replace(/\.md$/i, '');
          const rawClean = rawEsc.replace(/&amp;/g, '&').replace(/&quot;/g, '"');
          const alias = (parts[1] || '').trim();
          const baseName = rawEsc.split('/').pop() || rawEsc;
          const label = alias || baseName;
          const href = `obsidian://open?file=${encodeURIComponent(rawClean)}`;
          return stash(`<a class="cr-md-wikilink" href="${href}" title="在 Obsidian 中打开：${rawEsc}"><span class="cr-md-wikilink-icon">↗</span><span>${label}</span></a>`);
        });
        // 3. Markdown links [label](https://...)
        out = out.replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => {
          const cleanUrl = url.replace(/&amp;/g, '&');
          return stash(`<a class="cr-md-link" href="${escHtml(cleanUrl)}" target="_blank" rel="noreferrer">${label}</a>`);
        });
        // 4. Highlight ==text==, Strike ~~text~~, Bold **text**, Italic *text*
        out = out.replace(/==([^=\n]+)==/g, '<mark class="cr-md-mark">$1</mark>');
        out = out.replace(/~~([^~\n]+)~~/g, '<del>$1</del>');
        out = out.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
        out = out.replace(/(^|[^\w*])\*([^*\s][^*\n]*?)\*(?!\*)/g, '$1<em>$2</em>');
        return out.replace(/\u0000M(\d+)\u0000/g, (_, idx) => tokens[Number(idx)] || '');
      };

      const lines = String(raw || '').split(/\r?\n/);
      const out = [];
      let i = 0;

      const isTableSep = (l) => /^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$/.test(l);
      const splitTableRow = (l) => {
        let s = l.trim();
        if (s.startsWith('|')) s = s.slice(1);
        if (s.endsWith('|')) s = s.slice(0, -1);
        return s.split('|').map((c) => c.trim());
      };

      while (i < lines.length) {
        const line = lines[i];

        // Blank line
        if (!line.trim()) {
          i += 1;
          continue;
        }

        // Fenced code block ```
        const fenceMatch = line.match(/^\s*```([a-zA-Z0-9_+-]*)\s*$/);
        if (fenceMatch) {
          const lang = fenceMatch[1] || '';
          const codeLines = [];
          i += 1;
          while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) {
            codeLines.push(lines[i]);
            i += 1;
          }
          if (i < lines.length) i += 1;
          const badge = lang ? `<div class="cr-md-code-lang">${escHtml(lang)}</div>` : '';
          out.push(`<div class="cr-md-pre-wrap">${badge}<pre class="cr-md-pre"><code>${escHtml(codeLines.join('\n'))}</code></pre></div>`);
          continue;
        }

        // Horizontal rule
        if (/^\s*(?:---+|\*\*\*+|___+)\s*$/.test(line)) {
          out.push('<hr class="cr-md-hr" />');
          i += 1;
          continue;
        }

        // Heading # ~ ####
        const hMatch = line.match(/^\s*(#{1,4})\s+(.+?)\s*#*$/);
        if (hMatch) {
          const lvl = hMatch[1].length;
          out.push(`<h${Math.min(lvl + 1, 5)} class="cr-md-h cr-md-h${lvl}">${renderInline(hMatch[2])}</h${Math.min(lvl + 1, 5)}>`);
          i += 1;
          continue;
        }

        // Markdown table
        if (line.includes('|') && i + 1 < lines.length && isTableSep(lines[i + 1])) {
          const headers = splitTableRow(line);
          i += 2;
          const rows = [];
          while (i < lines.length && lines[i].trim() && lines[i].includes('|')) {
            rows.push(splitTableRow(lines[i]));
            i += 1;
          }
          const thead = `<thead><tr>${headers.map((c) => `<th>${renderInline(c)}</th>`).join('')}</tr></thead>`;
          const tbody = rows.length
            ? `<tbody>${rows.map((r) => `<tr>${headers.map((_, ci) => `<td>${renderInline(r[ci] || '')}</td>`).join('')}</tr>`).join('')}</tbody>`
            : '';
          out.push(`<div class="cr-md-table-wrap"><table class="cr-md-table">${thead}${tbody}</table></div>`);
          continue;
        }

        // Blockquote (merge adjacent > lines)
        if (/^\s*>\s?/.test(line)) {
          const qLines = [];
          while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
            qLines.push(lines[i].replace(/^\s*>\s?/, ''));
            i += 1;
          }
          out.push(`<blockquote class="cr-md-quote">${qLines.map((ql) => (ql.trim() ? renderInline(ql) : '<br>')).join('<br>')}</blockquote>`);
          continue;
        }

        // Unordered / Task list
        if (/^\s*[-*•]\s+/.test(line)) {
          const items = [];
          while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
            const body = lines[i].replace(/^\s*[-*•]\s+/, '');
            const task = body.match(/^\[([ xX])\]\s+(.*)$/);
            if (task) {
              const checked = task[1].toLowerCase() === 'x';
              items.push(`<li class="cr-md-task${checked ? ' is-done' : ''}"><span class="cr-md-check">${checked ? '✓' : ''}</span><span>${renderInline(task[2])}</span></li>`);
            } else {
              items.push(`<li>${renderInline(body)}</li>`);
            }
            i += 1;
          }
          out.push(`<ul class="cr-md-ul">${items.join('')}</ul>`);
          continue;
        }

        // Ordered list
        if (/^\s*\d+\.\s+/.test(line)) {
          const items = [];
          while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
            items.push(`<li>${renderInline(lines[i].replace(/^\s*\d+\.\s+/, ''))}</li>`);
            i += 1;
          }
          out.push(`<ol class="cr-md-ol">${items.join('')}</ol>`);
          continue;
        }

        // Paragraph (preserve single line breaks cleanly as <br>)
        const pLines = [];
        while (
          i < lines.length &&
          lines[i].trim() &&
          !/^\s*```/.test(lines[i]) &&
          !/^\s*(?:---+|\*\*\*+|___+)\s*$/.test(lines[i]) &&
          !/^\s*#{1,4}\s+/.test(lines[i]) &&
          !/^\s*>\s?/.test(lines[i]) &&
          !/^\s*[-*•]\s+/.test(lines[i]) &&
          !/^\s*\d+\.\s+/.test(lines[i]) &&
          !(lines[i].includes('|') && i + 1 < lines.length && isTableSep(lines[i + 1]))
        ) {
          pLines.push(renderInline(lines[i]));
          i += 1;
        }
        out.push(`<p class="cr-md-p">${pLines.join('<br>')}</p>`);
      }

      return out.join('');
    };

    const enhanceDocumentText = (sourceEl, sourceId, detail, curItemId) => {
      if (sourceEl.classList.contains('document-note')) return;
      const textEl = sourceEl.querySelector(':scope > .document-text');
      if (!textEl || textEl.dataset.crDocEnhanced) return;
      textEl.dataset.crDocEnhanced = '1';

      const srcEntry = (detail?.source_items || []).find(
        (s) => s && s.role !== 'user_note' && (!sourceId || s.item_id === sourceId)
      );
      let currentRaw = String(
        srcEntry && typeof srcEntry.text === 'string'
          ? srcEntry.text
          : textEl.textContent || ''
      );

      const applyReadView = () => {
        const isPureText = sourceEl.classList.contains('source-kind-text') || !sourceEl.classList.contains('has-media');
        const useRichDoc = isPureText || hasDocMarkdown(currentRaw) || currentRaw.includes('\n');
        if (useRichDoc) {
          textEl.classList.add('cr-md-doc');
          textEl.innerHTML = currentRaw.trim()
            ? renderDocMarkdown(currentRaw)
            : '<p class="cr-md-empty">点击此处输入正文…</p>';
        } else {
          textEl.classList.remove('cr-md-doc');
          textEl.textContent = currentRaw;
        }
        textEl.title = '点击编辑原文（选中文字可直接复制）';
      };

      applyReadView();

      let editorWrap = null;
      let editing = false;
      let saving = false;

      const closeEditor = (restore = false) => {
        if (!editing) return;
        editing = false;
        if (editorWrap) {
          editorWrap.remove();
          editorWrap = null;
        }
        textEl.classList.remove('hidden');
        if (restore) applyReadView();
      };

      const saveEditor = async (ta, statusEl) => {
        if (saving) return;
        const nextVal = ta.value;
        if (nextVal === currentRaw) {
          closeEditor(false);
          return;
        }
        saving = true;
        if (statusEl) statusEl.textContent = '保存中…';
        try {
          const res = await fetch(`/api/items/${encodeURIComponent(curItemId)}/text`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: nextVal, source_id: sourceId }),
          });
          if (!res.ok) throw new Error('保存失败');
          currentRaw = nextVal;
          detailCache.delete(curItemId);
          applyReadView();
          closeEditor(false);
        } catch {
          if (statusEl) statusEl.textContent = '保存失败，请重试';
        } finally {
          saving = false;
        }
      };

      const openEditor = () => {
        if (editing) return;
        editing = true;
        editorWrap = document.createElement('div');
        editorWrap.className = 'cr-doc-editor-wrap';

        const ta = document.createElement('textarea');
        ta.className = 'cr-doc-editor';
        ta.spellcheck = false;
        ta.value = currentRaw;
        ta.placeholder = '输入正文，支持 Markdown（# 标题、**加粗**、> 引用、代码块、[[双链]]）…';

        const foot = document.createElement('div');
        foot.className = 'cr-doc-editor-foot';
        foot.innerHTML = `<span class="cr-doc-editor-hint">源码编辑 · Ctrl+Enter 保存 · Esc 取消</span><span class="cr-doc-editor-status"></span><span class="cr-doc-editor-actions"><button type="button" class="cr-doc-editor-btn" data-doc-cancel>取消</button><button type="button" class="cr-doc-editor-btn is-primary" data-doc-save>保存</button></span>`;
        const statusEl = foot.querySelector('.cr-doc-editor-status');
        const cancelBtn = foot.querySelector('[data-doc-cancel]');
        const saveBtn = foot.querySelector('[data-doc-save]');

        const autosize = () => {
          ta.style.height = 'auto';
          ta.style.height = `${Math.max(140, ta.scrollHeight + 4)}px`;
        };

        let ignoreBlur = false;
        cancelBtn.addEventListener('mousedown', () => { ignoreBlur = true; });
        saveBtn.addEventListener('mousedown', () => { ignoreBlur = true; });

        cancelBtn.addEventListener('click', (e) => {
          e.preventDefault();
          closeEditor(true);
        });
        saveBtn.addEventListener('click', (e) => {
          e.preventDefault();
          saveEditor(ta, statusEl);
        });

        ta.addEventListener('input', autosize);
        ta.addEventListener('keydown', (e) => {
          if (e.key === 'Escape') {
            e.preventDefault();
            closeEditor(true);
            return;
          }
          if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
            e.preventDefault();
            saveEditor(ta, statusEl);
            return;
          }
          if (e.key === 'Tab') {
            e.preventDefault();
            const start = ta.selectionStart ?? 0;
            const end = ta.selectionEnd ?? start;
            ta.value = `${ta.value.slice(0, start)}  ${ta.value.slice(end)}`;
            ta.selectionStart = ta.selectionEnd = start + 2;
            autosize();
          }
        });
        ta.addEventListener('blur', () => {
          setTimeout(() => {
            if (ignoreBlur) { ignoreBlur = false; return; }
            if (!editing) return;
            if (editorWrap && editorWrap.contains(document.activeElement)) return;
            saveEditor(ta, statusEl);
          }, 0);
        });

        editorWrap.appendChild(ta);
        editorWrap.appendChild(foot);
        textEl.classList.add('hidden');
        textEl.insertAdjacentElement('afterend', editorWrap);
        autosize();
        requestAnimationFrame(() => {
          ta.focus();
          ta.setSelectionRange(ta.value.length, ta.value.length);
          autosize();
        });
      };

      textEl.addEventListener('click', (e) => {
        if (e.target.closest('a.cr-md-wikilink, a.cr-md-link, button')) return;
        const sel = window.getSelection ? window.getSelection().toString().trim() : '';
        if (sel) return;
        openEditor();
      });
    };

    stream.querySelectorAll('.document-source').forEach((sourceEl) => {
      const sourceId = sourceEl.dataset.sourceId || '';
      enhanceDocumentText(sourceEl, sourceId, detail, itemId);
      const sourceBlocks = fullTimeline.filter((b) => !sourceId || !b.source_item_id || b.source_item_id === sourceId);

      sourceEl.querySelectorAll('.document-asset[data-asset-id]').forEach((assetEl) => {
        if (assetEl.dataset.crEnhanced) return;
        assetEl.dataset.crEnhanced = '1';
        const assetId = assetEl.dataset.assetId;
        const isVideo = assetEl.classList.contains('document-video-card');
        const isImage = assetEl.classList.contains('document-image');

        /* Video gets full timeline (ASR + timestamped frame OCR); each image/frame gets ONLY its own asset_id or frame_index OCR */
        const frameIdx = assetId.startsWith('frame-') ? Number(assetId.slice(6)) : NaN;
        const blocks = isVideo
          ? sourceBlocks.filter((b) => b.text && String(b.text).trim())
          : sourceBlocks.filter((b) => {
              if (!b.text || !String(b.text).trim() || b.type === 'speech') return false;
              if (b.asset_id === assetId) return true;
              if (!Number.isNaN(frameIdx) && b.type === 'video_frame' && Number(b.frame_index) === frameIdx) return true;
              return false;
            });

        /* Checkmark badge for multi-select (attached to media box only, not OCR text) */
        const check = document.createElement('span');
        check.className = 'cr-select-check';
        check.innerHTML = CHECK_SVG;
        const checkHost = assetEl.querySelector('.cr-live-box, .document-image-open') || assetEl;
        if (checkHost !== assetEl && getComputedStyle(checkHost).position === 'static') {
          checkHost.style.position = 'relative';
        }
        checkHost.appendChild(check);

        /* Inline caption bar */
        const bar = document.createElement('div');
        bar.className = 'cr-media-bar';

        const panel = document.createElement('div');
        panel.className = 'cr-inline-text hidden';

        if (blocks.length) {
          const cleanBlockText = (raw) => String(raw || '')
            .replace(/^画面\s*OCR[：:]\s*/i, '')
            .replace(/\s*当时语境[：:]\s*尚未生成[。.]?\s*$/g, '')
            .trim();

          const cropBlocks = blocks.filter((b) => b.source === 'crop_ocr');
          const autoBlocks = blocks.filter((b) => b.source !== 'crop_ocr');
          const escTxt = (s) => String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;');

          const renderAutoLine = (b) => {
            const isOcr = b.type && b.type !== 'speech';
            const tsBtn = isVideo && b.start != null
              ? `<button type="button" class="cr-inline-ts" data-seek="${Number(b.start) || 0}">${fmtSec(b.start)}</button>`
              : '';
            const ocrTag = isVideo && isOcr ? '<span class="cr-inline-ocr-tag">画面 OCR</span>' : '';
            const txt = cleanBlockText(b.text);
            return `<div class="cr-inline-line">${tsBtn}${ocrTag}<span>${escTxt(txt)}</span></div>`;
          };

          const videoMergedBlocks = isVideo
            ? blocks.map((b, i) => ({ b, i })).sort((x, y) => {
                const sa = x.b.start != null ? Number(x.b.start) : 1e9;
                const sb = y.b.start != null ? Number(y.b.start) : 1e9;
                return sa !== sb ? sa - sb : x.i - y.i;
              }).map((x) => x.b)
            : [];

          if (isVideo) {
            const mergedHtml = videoMergedBlocks.map((b) => {
              if (b.source === 'crop_ocr') {
                const cIdx = cropBlocks.indexOf(b);
                const txt = cleanBlockText(b.text);
                const tsBtn = b.start != null
                  ? `<button type="button" class="cr-inline-ts" data-seek="${Number(b.start) || 0}">${fmtSec(b.start)}</button>`
                  : '';
                return `<div class="cr-inline-line cr-inline-crop" data-crop-idx="${cIdx}" data-crop-text="${escTxt(txt)}">${tsBtn}<span class="cr-inline-crop-tag">框选</span><span class="cr-inline-crop-text">${escTxt(txt)}</span><span class="cr-crop-item-ops"><button type="button" data-cr-copy-one="${cIdx}">复制</button><button type="button" data-cr-del-one="${cIdx}" title="删除此条">×</button></span></div>`;
              }
              return renderAutoLine(b);
            }).join('');
            const COLLAPSE_SVG = '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m18 15-6-6-6 6"/></svg>';
            panel.innerHTML = mergedHtml + `<div class="cr-inline-copy-row cr-inline-copy-row-centered"><button type="button" class="cr-ocr-collapse-icon" data-cr-collapse-inline title="收起转写" aria-label="收起转写">${COLLAPSE_SVG}</button><span style="flex:1"></span><button type="button" class="cr-ocr-link" data-cr-copy-inline>复制全文</button></div>`;
          } else if (cropBlocks.length) {
            const cropHtml = cropBlocks.map((b, idx) => {
              const txt = cleanBlockText(b.text);
              return `<div class="cr-crop-item" data-crop-idx="${idx}" data-crop-text="${escTxt(txt)}"><span class="cr-inline-crop-tag">框选</span><div class="cr-crop-item-text">${escTxt(txt)}</div><div class="cr-crop-item-ops"><button type="button" data-cr-copy-one="${idx}">复制</button><button type="button" data-cr-del-one="${idx}" title="删除此条">×</button></div></div>`;
            }).join('');
            const autoHtml = autoBlocks.length
              ? `<div class="cr-auto-tier"><div class="cr-auto-body hidden">${autoBlocks.map(renderAutoLine).join('')}</div></div>`
              : '';
            const autoToggleBtn = autoBlocks.length
              ? `<button type="button" class="cr-ocr-link" data-cr-toggle-auto>▸ 自动识别全文</button>`
              : '';
            panel.innerHTML = `<div class="cr-crop-tier">${cropHtml}</div>${autoHtml}<div class="cr-inline-copy-row">${autoToggleBtn}<span style="flex:1"></span><button type="button" class="cr-ocr-link" data-cr-copy-inline>复制全部</button></div>`;
          } else {
            panel.innerHTML = blocks.map(renderAutoLine).join('') + `<div class="cr-inline-copy-row"><span style="flex:1"></span><button type="button" class="cr-ocr-link" data-cr-copy-inline>复制此段文字</button></div>`;
          }

          panel.addEventListener('click', async (e) => {
            if (e.target.closest('[data-cr-collapse-inline]')) {
              bar.querySelector('[data-cr-toggle]')?.click();
              bar.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
              return;
            }
            const autoBtn = e.target.closest('[data-cr-toggle-auto]');
            if (autoBtn) {
              const body = panel.querySelector('.cr-auto-body');
              if (body) {
                const hidden = body.classList.toggle('hidden');
                autoBtn.textContent = hidden ? '▸ 自动识别全文' : '▾ 收起自动全文';
              }
              return;
            }
            const copyOne = e.target.closest('[data-cr-copy-one]');
            if (copyOne) {
              const idx = Number(copyOne.dataset.crCopyOne);
              const txt = cleanBlockText(cropBlocks[idx]?.text || '');
              navigator.clipboard?.writeText(txt).catch(() => {});
              copyOne.textContent = '已复制';
              setTimeout(() => { copyOne.textContent = '复制'; }, 1100);
              return;
            }
            const delOne = e.target.closest('[data-cr-del-one]');
            if (delOne) {
              const idx = Number(delOne.dataset.crDelOne);
              const rawTxt = cropBlocks[idx]?.text || '';
              const curId = getActiveItemId();
              if (!curId || !rawTxt) return;
              delOne.disabled = true;
              try {
                await fetch(`/api/items/${encodeURIComponent(curId)}/ocr-delete`, {
                  method: 'POST',
                  headers: { 'Content-Type': 'application/json' },
                  body: JSON.stringify({ asset_id: assetId, text: rawTxt }),
                });
                detailCache.delete(curId);
                autoExpandAssets.add(assetId);
                reloadCurrentItem();
              } catch { delOne.disabled = false; }
              return;
            }
            const seekBtn = e.target.closest('[data-seek]');
            if (seekBtn && isVideo) {
              const video = assetEl.querySelector('video');
              if (video) {
                video.currentTime = Number(seekBtn.dataset.seek) || 0;
                video.play().catch(() => {});
              }
              return;
            }
            if (e.target.closest('[data-cr-copy-inline]')) {
              let txt = '';
              if (isVideo) {
                txt = videoMergedBlocks.map((b) => {
                  const t = cleanBlockText(b.text);
                  if (b.source === 'crop_ocr') {
                    const tsPrefix = b.start != null ? `${fmtSec(b.start)} ` : '';
                    return `[${tsPrefix}框选] ${t}`;
                  }
                  return t;
                }).join('\n');
              } else {
                const targetBlocks = cropBlocks.length ? cropBlocks : blocks;
                txt = targetBlocks.map((b) => cleanBlockText(b.text)).join('\n');
              }
              navigator.clipboard?.writeText(txt).catch(() => {});
              const btn = e.target.closest('[data-cr-copy-inline]');
              const old = btn.textContent;
              btn.textContent = '已复制';
              setTimeout(() => { btn.textContent = old; }, 1200);
            }
          });
        }

        if (isVideo) {
          if (blocks.length) {
            const toggleBtn = document.createElement('button');
            toggleBtn.type = 'button';
            toggleBtn.className = 'cr-media-action';
            toggleBtn.dataset.crToggle = '1';
            toggleBtn.dataset.crToggle = '1';
            const expanded = autoExpandAssets.has(assetId);
            if (expanded) {
              panel.classList.remove('hidden');
              autoExpandAssets.delete(assetId);
            }
            toggleBtn.textContent = expanded ? `▾ 收起转写（${blocks.length} 段）` : `▸ 展开转写（${blocks.length} 段）`;
            toggleBtn.addEventListener('click', () => {
              const open = panel.classList.toggle('hidden');
              toggleBtn.textContent = open ? `▸ 展开转写（${blocks.length} 段）` : `▾ 收起转写（${blocks.length} 段）`;
            });
            bar.appendChild(toggleBtn);
            const sep = document.createElement('span');
            sep.className = 'cr-media-sep';
            sep.textContent = '·';
            bar.appendChild(sep);
          } else if (isAsrInProgress(detail)) {
            const hint = document.createElement('span');
            hint.className = 'cr-media-action';
            hint.style.cursor = 'default';
            hint.textContent = '转写中…';
            bar.appendChild(hint);
          } else if (String(detail?.job_state || '').startsWith('failed')) {
            const errMsg = detail?.job_error?.user_message || detail?.job_error?.message || '转写失败';
            const errPill = document.createElement('span');
            errPill.className = 'cr-media-action is-error';
            errPill.style.cursor = 'default';
            errPill.title = errMsg;
            errPill.textContent = '转写失败';
            bar.appendChild(errPill);
            const retryBtn = document.createElement('button');
            retryBtn.type = 'button';
            retryBtn.className = 'cr-media-action';
            retryBtn.textContent = '↻ 重试转写';
            retryBtn.addEventListener('click', async () => {
              const curId = getActiveItemId();
              if (!curId) return;
              retryBtn.disabled = true;
              retryBtn.textContent = '已重新提交…';
              await fetch(`/api/items/${encodeURIComponent(curId)}/retry-asr`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
              detailCache.delete(curId);
            });
            bar.appendChild(retryBtn);
          } else if (detail?.asr?.no_speech) {
            const hint = document.createElement('span');
            hint.className = 'cr-media-action';
            hint.style.cursor = 'default';
            hint.style.opacity = '0.62';
            hint.textContent = '无人声转写';
            bar.appendChild(hint);
          }

          const CROP_SVG = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px;margin-right:4px"><path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/></svg>';
          const cropCount = blocks.filter((b) => b.source === 'crop_ocr').length;
          const cropLabel = cropCount > 0 ? `框选识字 · ${cropCount}` : '框选识字';
          const cropBtn = document.createElement('button');
          cropBtn.type = 'button';
          cropBtn.className = 'cr-media-action';
          cropBtn.innerHTML = `${CROP_SVG}<span>${cropLabel}</span>`;
          cropBtn.addEventListener('click', () => {
            window.__crStartCropOcr?.(assetEl, assetId, cropBtn);
          });
          bar.appendChild(cropBtn);
          if (window.__crLastCropFlash && window.__crLastCropFlash.assetId === assetId) {
            const flashTxt = window.__crLastCropFlash.text;
            window.__crLastCropFlash = null;
            cropBtn.innerHTML = `${CROP_SVG}<span>✓ 已复制</span>`;
            setTimeout(() => { cropBtn.innerHTML = `${CROP_SVG}<span>${cropLabel}</span>`; }, 1500);
            requestAnimationFrame(() => {
              const rows = panel.querySelectorAll('.cr-inline-crop, .cr-crop-item');
              const target = Array.from(rows).find((r) => r.dataset.cropText === flashTxt) || rows[0];
              if (target) {
                target.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                target.classList.add('cr-crop-flash');
                setTimeout(() => target.classList.remove('cr-crop-flash'), 1700);
              }
            });
          }
        } else if (isImage) {
          if (blocks.length) {
            const toggleBtn = document.createElement('button');
            toggleBtn.type = 'button';
            toggleBtn.className = 'cr-media-action';
            toggleBtn.dataset.crToggle = '1';
            const expanded = autoExpandAssets.has(assetId);
            if (expanded) {
              panel.classList.remove('hidden');
              autoExpandAssets.delete(assetId);
            }
            toggleBtn.textContent = expanded ? '▾ 收起识别文字' : '▸ 查看识别文字';
            toggleBtn.addEventListener('click', () => {
              const hidden = panel.classList.toggle('hidden');
              toggleBtn.textContent = hidden ? '▸ 查看识别文字' : '▾ 收起识别文字';
            });
            bar.appendChild(toggleBtn);

            const sep = document.createElement('span');
            sep.className = 'cr-media-sep';
            sep.textContent = '·';
            bar.appendChild(sep);
          }
          const CROP_SVG = '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px;margin-right:4px"><path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/></svg>';
          const cropCount = blocks.filter((b) => b.source === 'crop_ocr').length;
          const cropLabel = cropCount > 0 ? `框选识字 · ${cropCount}` : '框选识字';
          const cropBtn = document.createElement('button');
          cropBtn.type = 'button';
          cropBtn.className = 'cr-media-action';
          cropBtn.innerHTML = `${CROP_SVG}<span>${cropLabel}</span>`;
          cropBtn.addEventListener('click', () => {
            window.__crStartCropOcr?.(assetEl, assetId, cropBtn);
          });
          bar.appendChild(cropBtn);
          if (window.__crLastCropFlash && window.__crLastCropFlash.assetId === assetId) {
            const flashTxt = window.__crLastCropFlash.text;
            window.__crLastCropFlash = null;
            cropBtn.innerHTML = `${CROP_SVG}<span>✓ 已复制</span>`;
            setTimeout(() => { cropBtn.innerHTML = `${CROP_SVG}<span>${cropLabel}</span>`; }, 1500);
            requestAnimationFrame(() => {
              const rows = panel.querySelectorAll('.cr-crop-item');
              const target = Array.from(rows).find((r) => r.dataset.cropText === flashTxt) || rows[0];
              if (target) {
                target.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
                target.classList.add('cr-crop-flash');
                setTimeout(() => target.classList.remove('cr-crop-flash'), 1700);
              }
            });
          }
          if (false) {
            const ocrBtn = document.createElement('button');
            ocrBtn.type = 'button';
            ocrBtn.className = 'cr-media-action';
            ocrBtn.textContent = '识别图中文字';
            ocrBtn.addEventListener('click', () => runOcr(ocrBtn));
            bar.appendChild(ocrBtn);
          }
        }

        if (bar.childNodes.length) {
          assetEl.appendChild(bar);
          if (blocks.length) assetEl.appendChild(panel);
        }
      });

      /* Colored format file cards (.document-file) */
      const formatMeta = (name) => {
        const ext = (String(name || '').split('.').pop() || '').toLowerCase();
        if (['docx', 'doc'].includes(ext)) return { cls: 'fmt-docx', badge: ext.toUpperCase(), label: 'Word 文档' };
        if (['xlsx', 'xls', 'csv'].includes(ext)) return { cls: 'fmt-xlsx', badge: ext.toUpperCase(), label: '表格文档' };
        if (['pptx', 'ppt'].includes(ext)) return { cls: 'fmt-pptx', badge: ext.toUpperCase(), label: '演示文稿' };
        if (ext === 'pdf') return { cls: 'fmt-pdf', badge: 'PDF', label: 'PDF 文档' };
        if (['txt', 'md', 'markdown', 'json', 'yaml', 'yml', 'log', 'py', 'js', 'ts', 'html', 'css'].includes(ext)) {
          return { cls: 'fmt-txt', badge: ext.slice(0, 4).toUpperCase(), label: '文本文件' };
        }
        if (['zip', 'rar', '7z', 'tar', 'gz'].includes(ext)) return { cls: 'fmt-zip', badge: ext.toUpperCase(), label: '压缩包' };
        return { cls: 'fmt-other', badge: (ext || 'FILE').slice(0, 4).toUpperCase(), label: '文件附件' };
      };
      const fmtSize = (bytes) => {
        if (!bytes || bytes <= 0) return '';
        if (bytes < 1024) return `${bytes} B`;
        if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`;
        return `${(bytes / 1048576).toFixed(1)} MB`;
      };

      const fileAssets = (detail?.assets || []).filter((a) => !['image', 'frame', 'video', 'audio'].includes(a.kind));
      sourceEl.querySelectorAll('.document-file').forEach((fileEl, fIdx) => {
        if (fileEl.dataset.crEnhanced) return;
        fileEl.dataset.crEnhanced = '1';
        const link = fileEl.querySelector('a[href]');
        const nameEl = fileEl.querySelector('b');
        const asset = fileAssets[fIdx] || {};
        const fileName = asset.name || nameEl?.textContent?.trim() || '未命名文件';
        const href = asset.url || link?.getAttribute('href') || '#';
        const fmt = formatMeta(fileName);
        const sizeStr = fmtSize(asset.size);
        const metaText = [fmt.label, sizeStr].filter(Boolean).join(' · ');

        const card = document.createElement('div');
        card.className = 'cr-file-card';
        card.innerHTML = `
          <div class="cr-file-badge ${fmt.cls}">${fmt.badge}</div>
          <div class="cr-file-info">
            <div class="cr-file-name" title="${fileName.replace(/"/g, '&quot;')}">${fileName.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</div>
            <div class="cr-file-meta">${metaText}</div>
          </div>
          <a class="cr-file-dl" href="${href}" download>下载</a>
        `;
        fileEl.innerHTML = '';
        fileEl.appendChild(card);

        const extracted = String(asset.extracted_text || '').trim();
        if (extracted) {
          const bar = document.createElement('div');
          bar.className = 'cr-media-bar';
          const toggleBtn = document.createElement('button');
          toggleBtn.type = 'button';
          toggleBtn.className = 'cr-media-action';
          toggleBtn.textContent = '▸ 查看提取文字';
          const panel = document.createElement('div');
          panel.className = 'cr-inline-text hidden';
          panel.style.whiteSpace = 'pre-wrap';
          panel.textContent = extracted;
          toggleBtn.addEventListener('click', () => {
            const hidden = panel.classList.toggle('hidden');
            toggleBtn.textContent = hidden ? '▸ 查看提取文字' : '▾ 收起提取文字';
          });
          bar.appendChild(toggleBtn);
          fileEl.appendChild(bar);
          fileEl.appendChild(panel);
        }
      });

      /* Standalone uploaded audio cards (not video-derived) */
      if (!sourceEl.querySelector('.document-video-card')) {
        sourceEl.querySelectorAll('.document-audio[data-asset-id]').forEach((audioEl) => {
          const audioTag = audioEl.querySelector('audio');
          if (!audioTag) return;
          if (!audioEl.dataset.crAudioCard) {
            audioEl.dataset.crAudioCard = '1';
            const assetId = audioEl.dataset.assetId;
            const asset = (detail?.assets || []).find((a) => a.asset_id === assetId) || {};
            const fileName = asset.name || '音频文件';
            const ext = (fileName.split('.').pop() || 'MP3').slice(0, 4).toUpperCase();
            const sizeStr = fmtSize(asset.size);
            const metaText = ['音频文件', sizeStr].filter(Boolean).join(' · ');

            const card = document.createElement('div');
            card.className = 'cr-audio-card';
            const head = document.createElement('div');
            head.className = 'cr-audio-card-head';
            head.innerHTML = `
              <div class="cr-file-badge fmt-audio">${ext}</div>
              <div class="cr-file-info">
                <div class="cr-file-name" title="${fileName.replace(/"/g, '&quot;')}">${fileName.replace(/&/g, '&amp;').replace(/</g, '&lt;')}</div>
                <div class="cr-file-meta">${metaText}</div>
              </div>
              <a class="cr-file-dl" href="${asset.url || '#'}" download>下载</a>
            `;
            card.appendChild(head);
            card.appendChild(audioTag);
            audioEl.querySelector('.document-media-caption')?.remove();
            audioEl.prepend(card);
          }
          renderAudioAsrUi(audioEl, audioTag, detail, sourceBlocks);
        });
      }
      window.__crOnMediaEnhanced?.(itemId);
    });
    const hasMedia = Boolean(stream.querySelector('.document-video-card, .document-audio'));
    const hasSpeech = fullTimeline.some((b) => b.text && String(b.text).trim());
    if (hasMedia && !hasSpeech && isAsrInProgress(detail)) {
      scheduleAsrHotRefresh(itemId, detail, 0);
    } else if (asrPollItemId && asrPollItemId !== itemId) {
      stopAsrHotRefresh();
    } else if (!isAsrInProgress(detail)) {
      stopAsrHotRefresh();
    }
  };

  /* Long-press detection on .document-asset to enter multi-select download mode */
  let pressTimer = null;
  let pressStart = null;
  let suppressNextClick = false;

  stream.addEventListener('pointerdown', (event) => {
    if (event.button !== 0) return;
    if (event.target.closest('.cr-media-bar, .cr-inline-text, .cr-crop-overlay, .cr-crop-result, button:not(.document-image-open)')) return;
    const assetEl = event.target.closest('.document-asset[data-asset-id]');
    if (!assetEl || selectMode) return;
    pressStart = { x: event.clientX, y: event.clientY, id: assetEl.dataset.assetId };
    clearTimeout(pressTimer);
    pressTimer = setTimeout(() => {
      if (!pressStart) return;
      selectMode = true;
      selectedAssets.add(pressStart.id);
      suppressNextClick = true;
      syncSelectUI();
    }, 360);
  }, true);

  stream.addEventListener('pointermove', (event) => {
    if (!pressStart) return;
    if (Math.hypot(event.clientX - pressStart.x, event.clientY - pressStart.y) > 8) {
      clearTimeout(pressTimer);
      pressStart = null;
    }
  }, true);

  const cancelPress = () => {
    clearTimeout(pressTimer);
    pressStart = null;
  };
  stream.addEventListener('pointerup', cancelPress, true);
  stream.addEventListener('pointercancel', cancelPress, true);

  stream.addEventListener('click', (event) => {
    if (suppressNextClick) {
      suppressNextClick = false;
      event.preventDefault();
      event.stopPropagation();
      return;
    }
    const assetEl = event.target.closest('.document-asset[data-asset-id]');
    if (!assetEl) return;

    if (selectMode) {
      if (event.target.closest('.cr-media-bar, .cr-inline-text')) return;
      event.preventDefault();
      event.stopPropagation();
      const id = assetEl.dataset.assetId;
      if (selectedAssets.has(id)) selectedAssets.delete(id);
      else selectedAssets.add(id);
      syncSelectUI();
      return;
    }

    /* Disable legacy heavy modal popup when clicking images */
    if (event.target.closest('.document-image-open')) {
      event.preventDefault();
      event.stopPropagation();
    }
  }, true);

  let enhancing = false;
  const streamObserver = new MutationObserver(() => {
    if (enhancing || editingNote) return;
    enhanceDocumentAssets();
  });

  const runEnhance = async () => {
    if (enhancing) return;
    enhancing = true;
    streamObserver.disconnect();
    try {
      await enhanceDocumentAssets();
    } finally {
      enhancing = false;
      streamObserver.observe(stream, { childList: true });
    }
  };

  streamObserver.disconnect();
  const safeObserver = new MutationObserver(() => {
    if (!enhancing && !editingNote) runEnhance();
  });
  safeObserver.observe(stream, { childList: true });
  runEnhance();
})();

/* Minimal 600px Quick-Intake Modal Enhancement (Ctrl+V paste image, full-card drag-drop, Ctrl+Enter submit) */
(() => {
  const dialog = document.getElementById('intakeDialog');
  const form = document.getElementById('intakeForm');
  const textEl = document.getElementById('intakeText');
  const filesInput = document.getElementById('intakeFiles');
  const submitBtn = document.getElementById('submitIntake');
  const footer = dialog?.querySelector('.intake-footer');
  const heading = dialog?.querySelector('.intake-head h2');
  if (!dialog || !form || !textEl || !filesInput || !submitBtn || !footer) return;

  if (heading) heading.textContent = '收进 Miso';
  textEl.placeholder = '粘贴文字、链接、抖音文案，或直接 Ctrl+V 贴图 / 拖入文件…';
  submitBtn.textContent = '收纳';

  if (!footer.querySelector('.cr-intake-attach-btn')) {
    const attachBtn = document.createElement('button');
    attachBtn.type = 'button';
    attachBtn.className = 'cr-intake-attach-btn';
    attachBtn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg><span>添加文件</span>`;
    attachBtn.addEventListener('click', () => filesInput.click());
    footer.prepend(attachBtn);
  }

  const pushFilesToInput = (fileList) => {
    const incoming = Array.from(fileList || []).filter((f) => f && f.size > 0);
    if (!incoming.length) return;
    const dt = new DataTransfer();
    incoming.forEach((f) => dt.items.add(f));
    filesInput.files = dt.files;
    filesInput.dispatchEvent(new Event('change', { bubbles: true }));
  };

  /* Ctrl+Enter / Cmd+Enter to submit */
  textEl.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !submitBtn.disabled) {
      e.preventDefault();
      if (typeof form.requestSubmit === 'function') form.requestSubmit();
      else submitBtn.click();
    }
  });

  /* Ctrl+V paste screenshot / image files directly */
  textEl.addEventListener('paste', (e) => {
    const items = Array.from(e.clipboardData?.items || []);
    const pastedFiles = items
      .filter((it) => it.kind === 'file')
      .map((it) => it.getAsFile())
      .filter(Boolean);
    if (pastedFiles.length) {
      e.preventDefault();
      pushFilesToInput(pastedFiles);
    }
  });

  /* Drag & drop anywhere on the modal */
  let dragDepth = 0;
  form.addEventListener('dragenter', (e) => {
    if (e.dataTransfer?.types?.includes('Files')) {
      e.preventDefault();
      dragDepth += 1;
      form.classList.add('cr-drop-active');
    }
  });
  form.addEventListener('dragover', (e) => {
    if (e.dataTransfer?.types?.includes('Files')) {
      e.preventDefault();
    }
  });
  form.addEventListener('dragleave', () => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) form.classList.remove('cr-drop-active');
  });
  form.addEventListener('drop', (e) => {
    e.preventDefault();
    dragDepth = 0;
    form.classList.remove('cr-drop-active');
    if (e.dataTransfer?.files?.length) {
      pushFilesToInput(e.dataTransfer.files);
    }
  });
})();

/* Miso Brand Identity: Sculpted B (Arch M x Wave S with rounded negative-space I + Orb O) + Mona Sans wdth 125 Wordmark */
(() => {
  document.title = 'Miso';
  if (!document.querySelector('link[href*="Mona+Sans"]')) {
    const gf = document.createElement('link');
    gf.rel = 'stylesheet';
    gf.href = 'https://fonts.googleapis.com/css2?family=Mona+Sans:wdth,wght@75..125,400..700&display=swap';
    document.head.appendChild(gf);
  }
  const sculptIconInner = `
    <defs>
      <linearGradient id="misoGrad" x1="2" y1="2" x2="54" y2="32" gradientUnits="userSpaceOnUse">
        <stop stop-color="#152256"/><stop offset="1" stop-color="#0880F7"/>
      </linearGradient>
      <mask id="misoXorMask">
        <rect width="56" height="34" fill="white"/>
        <rect x="20.4" y="6.8" width="5.4" height="20.4" rx="2.7" fill="black"/>
      </mask>
    </defs>
    <g mask="url(#misoXorMask)">
      <path d="M 2 14 C 2 7.4 7.4 2 14 2 C 20.6 2 26 7.4 26 14 V 31 H 2 Z" fill="url(#misoGrad)"/>
      <path d="M 20.5 10 C 20.5 5 24.8 2 30.8 2 C 36.5 2 40 5.4 40 9.6 C 40 13.5 37 15.6 32.8 17 C 37.5 18.4 40.5 21 40.5 25.2 C 40.5 29.5 36.5 32 30.5 32 C 24.5 32 20.5 29 20.5 24 Z" fill="url(#misoGrad)"/>
    </g>
    <circle cx="48.5" cy="24.5" r="5.5" fill="#0880F7"/>
  `;

  const favSvg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 56 34" fill="none">${sculptIconInner}</svg>`;
  let link = document.querySelector('link[rel="icon"]');
  if (!link) {
    link = document.createElement('link');
    link.rel = 'icon';
    document.head.appendChild(link);
  }
  link.type = 'image/svg+xml';
  link.href = 'data:image/svg+xml,' + encodeURIComponent(favSvg);

  const misoLockup = `<span class="miso-brand-lockup" aria-label="Miso"><svg width="28" height="17" viewBox="0 0 56 34" fill="none">${sculptIconInner}</svg><span class="miso-wordmark">miso</span></span>`;

  const brandEl = document.querySelector('.brand strong, .brand h1, .brand');
  if (brandEl) {
    brandEl.innerHTML = misoLockup;
    brandEl.style.display = 'inline-flex';
    brandEl.style.alignItems = 'center';
  }
})();

/* Sidebar Scroll UX: (1) On-demand Back-to-Top button; (2) Preserve scrollTop across calendar date filter open/close */
(() => {
  const sidebar = document.querySelector('.sidebar');
  const itemList = document.getElementById('itemList');
  if (!sidebar || !itemList) return;

  /* 1. On-demand Back-to-Top button */
  let topBtn = document.getElementById('crSidebarTopBtn');
  if (!topBtn) {
    topBtn = document.createElement('button');
    topBtn.id = 'crSidebarTopBtn';
    topBtn.type = 'button';
    topBtn.className = 'cr-sidebar-top-btn';
    topBtn.title = '回到顶部（今天）';
    topBtn.setAttribute('aria-label', '回到顶部');
    topBtn.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m18 15-6-6-6 6"/></svg>`;
    topBtn.addEventListener('click', () => {
      itemList.scrollTo({ top: 0, behavior: 'smooth' });
    });
    sidebar.appendChild(topBtn);
  }

  const syncTopBtn = () => {
    topBtn.classList.toggle('show', itemList.scrollTop > 260);
  };
  itemList.addEventListener('scroll', syncTopBtn, { passive: true });
  syncTopBtn();

  /* 2. Remember scroll position before entering calendar date filter, and restore it when clearing date filter */
  let savedScrollBeforeDate = null;
  const cal = document.getElementById('sidebarCalendar');
  const dateFilter = document.getElementById('sidebarDateFilter');
  const clearDateBtn = document.getElementById('clearSidebarDate');

  cal?.addEventListener('click', (e) => {
    if (!e.target.closest('button')) return;
    if (dateFilter?.classList.contains('hidden')) {
      savedScrollBeforeDate = itemList.scrollTop;
    }
  }, true);

  clearDateBtn?.addEventListener('click', () => {
    if (savedScrollBeforeDate == null) return;
    const targetY = savedScrollBeforeDate;
    savedScrollBeforeDate = null;
    requestAnimationFrame(() => {
      setTimeout(() => {
        itemList.scrollTop = targetY;
        syncTopBtn();
      }, 40);
    });
  });
})();

/* Miso System Health: True Two-Layer Matte Page-Peel Corner + 600px Diagnostics Modal */
(() => {
  const content = document.querySelector('.content');
  if (!content) return;

  const deskActions = document.createElement('div');
  deskActions.className = 'cr-desk-actions';

  const archiveDeskBtn = document.createElement('button');
  archiveDeskBtn.id = 'crDeskArchiveBtn';
  archiveDeskBtn.type = 'button';
  archiveDeskBtn.className = 'cr-desk-gear-btn';
  archiveDeskBtn.title = '查看已归档记录';
  archiveDeskBtn.innerHTML = `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><polyline points="21 8 21 21 3 21 3 8"/><rect x="1" y="3" width="22" height="5"/><line x1="10" y1="12" x2="14" y2="12"/></svg>`;

  const trigger = document.createElement('button');
  trigger.id = 'crHealthTrigger';
  trigger.type = 'button';
  trigger.className = 'cr-desk-gear-btn';
  trigger.title = 'Miso 系统体检与设置';
  trigger.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.604.852.997 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg><span class="cr-desk-dot"></span>`;

  deskActions.appendChild(archiveDeskBtn);
  deskActions.appendChild(trigger);
  content.prepend(deskActions);

  const flapWrap = document.createElement('div');
  flapWrap.className = 'cr-paper-flap-wrap';
  flapWrap.innerHTML = '<div class="cr-paper-flap"></div>';
  content.appendChild(flapWrap);

  const detailEl = content.querySelector('.detail');
  let isPeeled = false;
  let peelIdleTimer = null;
  const setPeeled = (want) => {
    if (want === isPeeled) return;
    isPeeled = want;
    if (peelIdleTimer) {
      clearTimeout(peelIdleTimer);
      peelIdleTimer = null;
    }
    if (want) {
      if (!content.classList.contains('cr-peel-anim')) {
        content.classList.add('cr-peel-anim');
        void content.offsetWidth;
      }
      content.classList.add('cr-peeled');
    } else {
      content.classList.remove('cr-peeled');
      peelIdleTimer = setTimeout(() => {
        peelIdleTimer = null;
        if (!isPeeled) content.classList.remove('cr-peel-anim');
      }, 320);
    }
  };

  const resetPeelImmediate = () => {
    isPeeled = false;
    if (peelIdleTimer) {
      clearTimeout(peelIdleTimer);
      peelIdleTimer = null;
    }
    content.classList.remove('cr-peeled', 'cr-peel-anim');
  };

  if (detailEl) {
    new MutationObserver(() => {
      if (detailEl.classList.contains('hidden')) resetPeelImmediate();
    }).observe(detailEl, { attributes: true, attributeFilter: ['class'] });
  }

  content.addEventListener('pointermove', (e) => {
    if (!detailEl || detailEl.classList.contains('hidden')) {
      resetPeelImmediate();
      return;
    }
    const detailRect = detailEl.getBoundingClientRect();
    if (!detailRect || detailRect.width <= 0) {
      resetPeelImmediate();
      return;
    }
    const fromRight = detailRect.right - e.clientX;
    const y = e.clientY - detailRect.top;
    setPeeled(fromRight >= -8 && y >= -6 && fromRight <= 88 && y <= 88);
  });
  content.addEventListener('pointerleave', () => {
    setPeeled(false);
  });

  const backdrop = document.createElement('div');
  backdrop.id = 'crHealthModal';
  backdrop.className = 'cr-health-backdrop';
  backdrop.innerHTML = `
    <div class="cr-health-card" role="dialog" aria-modal="true" aria-label="Miso 系统体检">
      <div class="cr-health-head">
        <strong>Miso 系统体检</strong>
        <button type="button" class="cr-spotlight-clear" id="crHealthClose" aria-label="关闭">×</button>
      </div>
      <div class="cr-health-list" id="crHealthList"></div>
      <div class="cr-health-foot">
        <button type="button" class="cr-intake-attach-btn" id="crHealthRefresh">↻ 立即复检</button>
        <button type="button" class="cr-intake-attach-btn" id="crHealthCopy">复制诊断单</button>
      </div>
    </div>
  `;
  document.body.appendChild(backdrop);

  let lastHealth = null;
  const listEl = backdrop.querySelector('#crHealthList');

  const renderHealth = (data) => {
    lastHealth = data;
    content.classList.toggle('cr-health-warn', data.overall === 'warn');
    content.classList.toggle('cr-health-error', data.overall === 'error');
    trigger.title = data.issue_count > 0 ? `Miso 系统体检：${data.issue_count} 项异常` : 'Miso 运行正常（点击查看体检与设置）';

    listEl.innerHTML = (data.checks || []).map((c) => {
      const failedHtml = (c.failed_items || []).length
        ? `<div class="cr-health-failed-list">${c.failed_items.map((f) => `
            <div class="cr-health-failed-item">
              <span>${f.id} · ${String(f.message || '').replace(/</g, '&lt;')}</span>
              <button type="button" class="cr-media-action" data-retry-asr="${f.id}">↻ 重试</button>
            </div>
          `).join('')}</div>`
        : '';
      return `
        <div class="cr-health-row ${c.status}">
          <span class="cr-health-row-dot"></span>
          <div class="cr-health-row-body">
            <div class="cr-health-row-top">
              <span class="cr-health-row-name">${c.name}</span>
              ${c.code ? `<span class="cr-health-code">${c.code}</span>` : ''}
              ${c.id === 'bridge' && !c.disabled ? `<button type="button" class="cr-dy-entry-btn ${c.status !== 'ok' ? 'is-alert' : ''}" data-open-douyin-login="1">${c.status !== 'ok' ? '去扫码登录' : '抖音接收台'}</button>` : ''}
            </div>
            <div class="cr-health-row-desc">${String(c.summary || '').replace(/</g, '&lt;')}</div>
            ${failedHtml}
          </div>
        </div>
      `;
    }).join('');
  };

  const fetchHealth = async () => {
    try {
      const res = await fetch('/api/system-health');
      if (!res.ok) return;
      renderHealth(await res.json());
    } catch {
      renderHealth({
        overall: 'error',
        issue_count: 1,
        checks: [{ id: 'net', name: 'Miso 服务连接', status: 'error', code: 'E-NET-OFFLINE', summary: '无法连接到 Miso 后端接口，请检查网络或服务状态' }],
      });
    }
  };

  trigger.addEventListener('click', () => {
    backdrop.classList.add('open');
    fetchHealth();
  });
  backdrop.addEventListener('click', (e) => {
    if (e.target === backdrop || e.target.closest('#crHealthClose')) {
      backdrop.classList.remove('open');
    }
    if (e.target.closest('[data-open-douyin-login]')) {
      backdrop.classList.remove('open');
      openDouyinLoginModal();
      return;
    }
    const retryBtn = e.target.closest('[data-retry-asr]');
    if (retryBtn) {
      const id = retryBtn.dataset.retryAsr;
      retryBtn.disabled = true;
      retryBtn.textContent = '已提交…';
      fetch(`/api/items/${encodeURIComponent(id)}/retry-asr`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
    }
  });
  backdrop.querySelector('#crHealthRefresh')?.addEventListener('click', fetchHealth);
  const openArchiveMode = async () => {
    backdrop.classList.remove('open');
    const itemList = document.getElementById('itemList');
    if (!itemList) return;
    let archList = document.getElementById('crArchivedList');
    if (!archList) {
      archList = document.createElement('div');
      archList.id = 'crArchivedList';
      archList.className = 'item-list';
      itemList.insertAdjacentElement('afterend', archList);
    }
    const bar = document.getElementById('crTagFilterBar') || (() => {
      const anchor = document.getElementById('sidebarDateFilter') || document.getElementById('sidebarCalendar');
      if (!anchor) return null;
      const d = document.createElement('div');
      d.id = 'crTagFilterBar';
      d.className = 'cr-tag-filter-bar hidden';
      anchor.insertAdjacentElement('afterend', d);
      return d;
    })();
    if (!bar) return;
    try {
      const res = await fetch('/api/archived');
      if (!res.ok) return;
      const data = await res.json();
      const items = data.items || [];
      window.__crArchiveMode = true;
      document.body.classList.add('cr-archive-mode');
      bar.innerHTML = `<span class="cr-tag-filter-pill is-archive"><span>📦 已归档 · ${items.length} 条</span><button type="button" class="cr-tag-filter-clear" id="crExitArchive" aria-label="退出已归档">×</button></span>`;
      bar.classList.remove('hidden');
      bar.querySelector('#crExitArchive')?.addEventListener('click', () => {
        window.__crArchiveMode = false;
        document.body.classList.remove('cr-archive-mode');
        bar.classList.add('hidden');
        document.getElementById('refresh')?.click();
      });

      const cleanArchivedTitle = (raw) => String(raw || '').split(/\s*#\s*/u)[0].trim() || String(raw || '');
      archList.innerHTML = items.length
        ? items.map((it) => `
            <div class="item" data-id="${String(it.id).replace(/"/g, '&quot;')}" data-archived="1">
              <div class="item-title">${cleanArchivedTitle(it.title || it.id).replace(/&/g, '&amp;').replace(/</g, '&lt;')}</div>
              <button type="button" class="item-title-edit" data-unarchive-id="${String(it.id).replace(/"/g, '&quot;')}" title="取消归档" aria-label="取消归档">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 14 4 9 9 4"/><path d="M20 20v-7a4 4 0 0 0-4-4H4"/></svg>
              </button>
            </div>
          `).join('')
        : '<div style="padding:28px 14px;text-align:center;color:#8b96a3;font-size:12.5px">暂无已归档记录</div>';

      if (typeof window.openItem === 'function' && !window.openItem._crArchiveWrapped) {
        const origOpenItem = window.openItem;
        const wrappedOpenItem = async function (id, rerender = true) {
          if (document.body.classList.contains('cr-archive-mode')) {
            const al = document.getElementById('crArchivedList');
            const isArch = al && al.querySelector(`.item[data-id="${CSS.escape(String(id || ''))}"]`);
            if (!isArch) return;
          }
          return origOpenItem.call(this, id, rerender);
        };
        wrappedOpenItem._crArchiveWrapped = true;
        window.openItem = wrappedOpenItem;
      }

      const openArchivedRow = (row) => {
        if (!row) return;
        archList.querySelectorAll('.item.active').forEach((x) => x.classList.remove('active'));
        row.classList.add('active');
        const id = row.dataset.id;
        if (id && typeof window.openItem === 'function') {
          window.openItem(id, false);
        }
      };

      archList.querySelectorAll('.item[data-archived="1"]').forEach((row) => {
        row.addEventListener('click', (e) => {
          if (e.target.closest('[data-unarchive-id]')) return;
          openArchivedRow(row);
        });
      });

      const firstArchRow = archList.querySelector('.item[data-archived="1"]');
      if (firstArchRow) openArchivedRow(firstArchRow);

      archList.querySelectorAll('[data-unarchive-id]').forEach((btn) => {
        btn.addEventListener('click', async (e) => {
          e.preventDefault();
          e.stopPropagation();
          const id = btn.dataset.unarchiveId;
          btn.disabled = true;
          const r = await fetch(`/api/items/${encodeURIComponent(id)}/unarchive`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
          if (r.ok) {
            btn.closest('.item')?.remove();
            const left = archList.querySelectorAll('.item[data-archived="1"]').length;
            const span = bar.querySelector('.cr-tag-filter-pill > span');
            if (span) span.textContent = `📦 已归档 · ${left} 条`;
          }
        });
      });
    } catch {}
  };
  /* Unified In-Place Douyin Receiver Console (Status Card when logged in -> Direct Live CDP Canvas when logged out) */
  const dyBackdrop = document.createElement('div');
  dyBackdrop.id = 'crDouyinLoginModal';
  dyBackdrop.className = 'cr-health-backdrop cr-dy-backdrop';
  dyBackdrop.innerHTML = `
    <div class="cr-dy-card" role="dialog" aria-modal="true" aria-label="抖音接收台">
      <div class="cr-health-head cr-dy-head">
        <div class="cr-dy-title-group">
          <strong>抖音接收台</strong>
          <span class="cr-dy-badge" id="crDyStatusBadge">检测中…</span>
        </div>
        <div class="cr-dy-head-actions">
          <button type="button" class="cr-intake-attach-btn hidden" id="crDyBackStatus">返回状态</button>
          <button type="button" class="cr-spotlight-clear" id="crDyClose" aria-label="关闭">×</button>
        </div>
      </div>
      <div class="cr-dy-body">
        <div class="cr-dy-pane" data-dy-pane="status">
          <div class="cr-dy-qr-stage" id="crDyStatusStage">
            <div class="cr-dy-loading">正在检查抖音浏览器状态…</div>
          </div>
        </div>
        <div class="cr-dy-pane hidden" data-dy-pane="live">
          <div class="cr-dy-live-stage" id="crDyLiveStage">
            <canvas id="crDyCanvas" width="777" height="514"></canvas>
            <div class="cr-dy-live-overlay" id="crDyLiveOverlay">正在连接实时画面…</div>
          </div>
          <div class="cr-dy-toolbar">
            <input type="text" id="crDyTextInput" class="cr-dy-input" placeholder="手机端可在此输入手机号/验证码发送，电脑端点击画面后可直接打字…" autocomplete="off" />
            <button type="button" class="cr-intake-attach-btn is-primary" id="crDySendText">发送输入</button>
            <button type="button" class="cr-intake-attach-btn" data-dy-key="Enter">回车</button>
            <button type="button" class="cr-intake-attach-btn" data-dy-key="Backspace">退格</button>
            <button type="button" class="cr-intake-attach-btn" id="crDyReloadPage">↻ 刷新页</button>
          </div>
          <div class="cr-dy-tip">直接扫码、点击画面刷新二维码或拖滑块；点击输入框后可直接用键盘打字（支持 Ctrl+V 粘贴）· 关窗自动停止推流</div>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(dyBackdrop);

  const dyBadge = dyBackdrop.querySelector('#crDyStatusBadge');
  const dyStatusStage = dyBackdrop.querySelector('#crDyStatusStage');
  const dyBackStatusBtn = dyBackdrop.querySelector('#crDyBackStatus');
  const dyLiveStage = dyBackdrop.querySelector('#crDyLiveStage');
  const dyCanvas = dyBackdrop.querySelector('#crDyCanvas');
  const dyCtx = dyCanvas?.getContext('2d');
  const dyOverlay = dyBackdrop.querySelector('#crDyLiveOverlay');
  const dyTextInput = dyBackdrop.querySelector('#crDyTextInput');

  let dyView = 'status'; // 'status' | 'live'
  let dyEs = null;
  let dyPollTimer = 0;
  let dyViewportW = 777;
  let dyViewportH = 514;
  let dyLastStatus = null;
  let dyWasLoggedOut = false;

  const stopDyStream = () => {
    if (dyEs) {
      try { dyEs.close(); } catch {}
      dyEs = null;
    }
  };

  const stopDyPolling = () => {
    if (dyPollTimer) {
      clearInterval(dyPollTimer);
      dyPollTimer = 0;
    }
  };

  // Strictly serialized input transport: only 1 POST in flight at a time so
  // mouseMoved / mouseReleased never arrive out-of-order over remote tunnels.
  let dyInputQueue = [];
  let dyInputInFlight = false;

  const compactMoveQueue = (queue) => {
    const out = [];
    let i = 0;
    while (i < queue.length) {
      const ev = queue[i];
      if (ev.type !== 'mouseMoved') {
        out.push(ev);
        i += 1;
        continue;
      }
      let j = i;
      while (j < queue.length && queue[j].type === 'mouseMoved' && queue[j].buttons === ev.buttons) {
        j += 1;
      }
      const run = queue.slice(i, j);
      if (run.length <= 5) {
        out.push(...run);
      } else {
        // Keep smooth trajectory endpoints + evenly spaced samples, always preserving latest coord
        const maxKeep = 5;
        for (let k = 0; k < maxKeep - 1; k += 1) {
          const idx = Math.round((k * (run.length - 1)) / (maxKeep - 1));
          out.push(run[idx]);
        }
        out.push(run[run.length - 1]);
      }
      i = j;
    }
    return out;
  };

  const pumpDyInput = () => {
    if (dyInputInFlight || !dyInputQueue.length) return;
    dyInputInFlight = true;
    const batch = compactMoveQueue(dyInputQueue);
    dyInputQueue = [];
    fetch('/api/douyin-login/input', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ events: batch }),
    })
      .catch(() => {})
      .finally(() => {
        dyInputInFlight = false;
        if (dyInputQueue.length) pumpDyInput();
      });
  };

  const sendDyInput = (events) => {
    if (!events || !events.length) return Promise.resolve();
    dyInputQueue.push(...events);
    pumpDyInput();
    return Promise.resolve();
  };

  const showClickRipple = (clientX, clientY) => {
    if (!dyLiveStage) return;
    const sr = dyLiveStage.getBoundingClientRect();
    const dot = document.createElement('span');
    dot.className = 'cr-dy-click-dot';
    dot.style.left = `${clientX - sr.left}px`;
    dot.style.top = `${clientY - sr.top}px`;
    dyLiveStage.appendChild(dot);
    setTimeout(() => dot.remove(), 380);
  };

  const startDyStream = () => {
    stopDyStream();
    if (dyOverlay) {
      dyOverlay.textContent = '正在连接实时画面…';
      dyOverlay.classList.remove('hidden');
    }
    const es = new EventSource('/api/douyin-login/stream');
    dyEs = es;
    let frameImg = new Image();
    let drawing = false;
    let pendingFrame = null;

    const paintFrame = (msg) => {
      if (msg.vw && msg.vh) {
        dyViewportW = Number(msg.vw) || 777;
        dyViewportH = Number(msg.vh) || 514;
        if (dyCanvas) dyCanvas.style.aspectRatio = `${dyViewportW} / ${dyViewportH}`;
      }
      drawing = true;
      frameImg.onload = () => {
        if (dyCanvas && dyCtx) {
          if (dyCanvas.width !== frameImg.naturalWidth || dyCanvas.height !== frameImg.naturalHeight) {
            dyCanvas.width = frameImg.naturalWidth || dyViewportW;
            dyCanvas.height = frameImg.naturalHeight || dyViewportH;
          }
          dyCtx.drawImage(frameImg, 0, 0, dyCanvas.width, dyCanvas.height);
        }
        if (dyOverlay) dyOverlay.classList.add('hidden');
        drawing = false;
        if (pendingFrame) {
          const next = pendingFrame;
          pendingFrame = null;
          paintFrame(next);
        }
      };
      frameImg.onerror = () => {
        drawing = false;
        if (pendingFrame) {
          const next = pendingFrame;
          pendingFrame = null;
          paintFrame(next);
        }
      };
      frameImg.src = `data:image/jpeg;base64,${msg.jpeg}`;
    };

    es.onmessage = (ev) => {
      if (dyEs !== es) return;
      try {
        const msg = JSON.parse(ev.data || '{}');
        if (msg.type === 'frame' && msg.jpeg) {
          if (drawing) {
            pendingFrame = msg;
            return;
          }
          paintFrame(msg);
        } else if (msg.type === 'error' || msg.type === 'timeout') {
          if (dyOverlay) {
            dyOverlay.textContent = msg.message || '推流已结束，请重新切入';
            dyOverlay.classList.remove('hidden');
          }
          stopDyStream();
        }
      } catch {}
    };
    es.onerror = () => {
      if (dyEs !== es) return;
      if (dyOverlay) {
        dyOverlay.textContent = '实时画面连接中断，请刷新或重开';
        dyOverlay.classList.remove('hidden');
      }
      stopDyStream();
    };
  };

  let dyLogoutConfirmTimer = null;
  const resetDyLogoutConfirm = () => {
    if (dyLogoutConfirmTimer) { clearTimeout(dyLogoutConfirmTimer); dyLogoutConfirmTimer = null; }
    const btn = dyBackdrop.querySelector('#crDyLogoutBtn');
    if (btn && !btn.disabled) {
      btn.classList.remove('is-confirming');
      btn.textContent = '退出登录';
    }
  };

  const renderDyStatusCard = (st) => {
    if (!dyStatusStage) return;
    resetDyLogoutConfirm();
    if (!st || !st.cdp_reachable) {
      dyStatusStage.innerHTML = `
        <div class="cr-dy-state-card is-warn">
          <div class="cr-dy-state-title">未检测到抖音后台浏览器</div>
          <div class="cr-dy-state-desc">${String(st?.error || '请确认 douyin-intake-browser 服务已启动（本机 CDP 9223）').replace(/</g, '&lt;')}</div>
          <div class="cr-dy-inline-btns">
            <button type="button" class="cr-intake-attach-btn" data-dy-recheck="1">↻ 重新检测</button>
          </div>
        </div>`;
      return;
    }
    dyStatusStage.innerHTML = `
      <div class="cr-dy-state-card is-ok">
        <div class="cr-dy-state-icon">✓</div>
        <div class="cr-dy-state-title">抖音接收号已在线</div>
        <div class="cr-dy-state-desc">私信接收链路运行正常，无需扫码。如需查看后台浏览器画面、处理弹窗或切换账号，可在此操作。</div>
        <div class="cr-dy-inline-btns">
          <button type="button" class="cr-intake-attach-btn" data-dy-switch="live">查看实时画面</button>
          <button type="button" class="cr-intake-attach-btn" data-dy-recheck="1">↻ 重新检测</button>
          <button type="button" class="cr-intake-attach-btn cr-dy-logout-btn" id="crDyLogoutBtn" data-dy-logout="1">退出登录</button>
        </div>
      </div>`;
  };

  const setDyBadge = (st) => {
    if (!dyBadge) return;
    dyBadge.className = 'cr-dy-badge';
    if (!st || !st.cdp_reachable) {
      dyBadge.classList.add('is-err');
      dyBadge.textContent = '未连接';
    } else if (st.logged_in) {
      dyBadge.classList.add('is-ok');
      dyBadge.textContent = '● 已登录';
    } else if (st.has_captcha) {
      dyBadge.classList.add('is-err');
      dyBadge.textContent = '● 需过验证';
    } else {
      dyBadge.classList.add('is-warn');
      dyBadge.textContent = '● 待登录';
    }
  };

  const setDyView = (view) => {
    dyView = view === 'live' ? 'live' : 'status';
    dyBackdrop.querySelectorAll('[data-dy-pane]').forEach((p) => {
      p.classList.toggle('hidden', p.dataset.dyPane !== dyView);
    });
    if (dyBackStatusBtn) {
      dyBackStatusBtn.classList.toggle('hidden', !(dyView === 'live' && dyLastStatus?.logged_in));
    }
    if (dyView === 'live') {
      if (!dyEs) startDyStream();
    } else {
      stopDyStream();
      renderDyStatusCard(dyLastStatus);
    }
  };

  const fetchDyStatus = async () => {
    try {
      const res = await fetch('/api/douyin-login/status', { cache: 'no-store' });
      const st = await res.json();
      dyLastStatus = st;
      if (st?.viewport?.width && st?.viewport?.height) {
        dyViewportW = st.viewport.width;
        dyViewportH = st.viewport.height;
      }
      setDyBadge(st);
      if (!st || !st.cdp_reachable) {
        stopDyPolling();
        setDyView('status');
      } else if (st.logged_in) {
        if (dyWasLoggedOut) {
          dyWasLoggedOut = false;
          stopDyPolling();
          fetchHealth();
          if (typeof window.showToast === 'function') window.showToast('✓ 抖音登录已恢复');
          setDyView('status');
        } else if (dyView === 'status') {
          renderDyStatusCard(st);
        } else if (dyBackStatusBtn) {
          dyBackStatusBtn.classList.remove('hidden');
        }
      } else {
        dyWasLoggedOut = true;
        if (dyView !== 'live') setDyView('live');
        if (!dyPollTimer && dyBackdrop.classList.contains('open')) {
          dyPollTimer = setInterval(() => {
            if (!dyBackdrop.classList.contains('open')) { stopDyPolling(); return; }
            fetchDyStatus();
          }, 3500);
        }
      }
      return st;
    } catch {
      setDyBadge(null);
      setDyView('status');
      return null;
    }
  };

  const closeDouyinLoginModal = () => {
    dyBackdrop.classList.remove('open');
    resetDyLogoutConfirm();
    stopDyStream();
    stopDyPolling();
  };

  const openDouyinLoginModal = () => {
    dyBackdrop.classList.add('open');
    dyWasLoggedOut = false;
    dyView = 'status';
    dyBackdrop.querySelectorAll('[data-dy-pane]').forEach((p) => {
      p.classList.toggle('hidden', p.dataset.dyPane !== 'status');
    });
    if (dyBackStatusBtn) dyBackStatusBtn.classList.add('hidden');
    if (dyStatusStage) dyStatusStage.innerHTML = '<div class="cr-dy-loading">正在检查抖音浏览器状态…</div>';
    fetchDyStatus();
  };

  // Pointer + touch + wheel forwarding on live CDP canvas (exact CSS viewport coords + drag trajectory)
  if (dyCanvas) {
    let dragging = false;
    let moveQueue = [];
    let flushTimer = 0;

    const mapPt = (ev) => {
      const rect = dyCanvas.getBoundingClientRect();
      if (!rect.width || !rect.height) return { x: 0, y: 0 };
      const rx = Math.max(0, Math.min(1, (ev.clientX - rect.left) / rect.width));
      const ry = Math.max(0, Math.min(1, (ev.clientY - rect.top) / rect.height));
      return { x: Math.round(rx * dyViewportW), y: Math.round(ry * dyViewportH) };
    };

    const flushMoves = () => {
      if (flushTimer) { clearTimeout(flushTimer); flushTimer = 0; }
      if (!moveQueue.length) return;
      const batch = moveQueue;
      moveQueue = [];
      sendDyInput(batch);
    };

    dyCanvas.addEventListener('pointerdown', (ev) => {
      ev.preventDefault();
      if (dyTextInput && document.activeElement === dyTextInput) dyTextInput.blur();
      try { dyCanvas.setPointerCapture(ev.pointerId); } catch {}
      dragging = true;
      moveQueue = [];
      const pt = mapPt(ev);
      showClickRipple(ev.clientX, ev.clientY);
      sendDyInput([
        { type: 'mouseMoved', x: pt.x, y: pt.y, buttons: 0 },
        { type: 'mousePressed', x: pt.x, y: pt.y, button: 'left', clickCount: 1 },
      ]);
    });

    dyCanvas.addEventListener('pointermove', (ev) => {
      if (!dragging) return;
      ev.preventDefault();
      const pt = mapPt(ev);
      moveQueue.push({ type: 'mouseMoved', x: pt.x, y: pt.y, buttons: 1 });
      if (moveQueue.length >= 8) {
        flushMoves();
      } else if (!flushTimer) {
        flushTimer = setTimeout(flushMoves, 28);
      }
    });

    const endDrag = (ev) => {
      if (!dragging) return;
      dragging = false;
      try { dyCanvas.releasePointerCapture(ev.pointerId); } catch {}
      const pt = mapPt(ev);
      const batch = moveQueue.slice();
      moveQueue = [];
      if (flushTimer) { clearTimeout(flushTimer); flushTimer = 0; }
      batch.push({ type: 'mouseReleased', x: pt.x, y: pt.y, button: 'left', clickCount: 1 });
      sendDyInput(batch);
    };

    dyCanvas.addEventListener('pointerup', endDrag);
    dyCanvas.addEventListener('pointercancel', endDrag);
    dyCanvas.addEventListener('wheel', (ev) => {
      ev.preventDefault();
      const pt = mapPt(ev);
      sendDyInput([{ type: 'mouseWheel', x: pt.x, y: pt.y, deltaX: Math.round(ev.deltaX), deltaY: Math.round(ev.deltaY) }]);
    }, { passive: false });
  }

  dyBackdrop.addEventListener('click', async (e) => {
    if (e.target === dyBackdrop || e.target.closest('#crDyClose')) {
      closeDouyinLoginModal();
      return;
    }
    if (e.target.closest('#crDyBackStatus')) {
      setDyView('status');
      return;
    }
    if (e.target.closest('[data-dy-switch="live"]')) {
      setDyView('live');
      return;
    }
    if (e.target.closest('[data-dy-recheck]')) {
      fetchDyStatus();
      return;
    }
    const logoutBtn = e.target.closest('#crDyLogoutBtn');
    if (logoutBtn) {
      if (logoutBtn.disabled) return;
      if (!logoutBtn.classList.contains('is-confirming')) {
        logoutBtn.classList.add('is-confirming');
        logoutBtn.textContent = '确认退出？';
        if (dyLogoutConfirmTimer) clearTimeout(dyLogoutConfirmTimer);
        dyLogoutConfirmTimer = setTimeout(() => {
          dyLogoutConfirmTimer = null;
          resetDyLogoutConfirm();
        }, 4500);
        return;
      }
      if (dyLogoutConfirmTimer) { clearTimeout(dyLogoutConfirmTimer); dyLogoutConfirmTimer = null; }
      logoutBtn.disabled = true;
      logoutBtn.textContent = '正在退出…';
      try {
        const res = await fetch('/api/douyin-login/logout', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: '{}',
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.ok) {
          throw new Error(data.error || `HTTP ${res.status}`);
        }
        dyWasLoggedOut = true;
        if (typeof window.showToast === 'function') window.showToast('已退出当前抖音账号，可在实时画面扫码登录');
        await fetchDyStatus();
        fetchHealth();
      } catch (err) {
        if (typeof window.showToast === 'function') window.showToast(`退出登录失败：${err.message || '请稍后重试'}`);
        logoutBtn.disabled = false;
        resetDyLogoutConfirm();
      }
      return;
    }
    const keyBtn = e.target.closest('[data-dy-key]');
    if (keyBtn) {
      sendDyInput([{ type: 'keyPress', key: keyBtn.dataset.dyKey }]);
      return;
    }
    if (e.target.closest('#crDyReloadPage')) {
      sendDyInput([{ type: 'reload' }]);
      return;
    }
    if (e.target.closest('#crDySendText')) {
      const val = (dyTextInput?.value || '').trim();
      if (!val) return;
      await sendDyInput([{ type: 'insertText', text: val }]);
      if (dyTextInput) dyTextInput.value = '';
    }
  });

  dyTextInput?.addEventListener('keydown', async (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      const val = (dyTextInput.value || '').trim();
      if (!val) return;
      await sendDyInput([{ type: 'insertText', text: val }]);
      dyTextInput.value = '';
    }
  });

  // Direct desktop keyboard & paste forwarding onto live CDP canvas
  document.addEventListener('keydown', (e) => {
    if (!dyBackdrop.classList.contains('open')) return;
    if (e.key === 'Escape') {
      closeDouyinLoginModal();
      return;
    }
    if (dyView !== 'live') return;
    const tag = (document.activeElement?.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'TEXTAREA') return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (['Enter', 'Backspace', 'Delete', 'Tab', 'ArrowLeft', 'ArrowRight'].includes(e.key)) {
      e.preventDefault();
      sendDyInput([{ type: 'keyPress', key: e.key }]);
    } else if (e.key && e.key.length === 1) {
      e.preventDefault();
      sendDyInput([{ type: 'insertText', text: e.key }]);
    }
  });

  document.addEventListener('paste', (e) => {
    if (!dyBackdrop.classList.contains('open') || dyView !== 'live') return;
    const tag = (document.activeElement?.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'TEXTAREA') return;
    const text = (e.clipboardData?.getData('text') || '').trim();
    if (text) {
      e.preventDefault();
      sendDyInput([{ type: 'insertText', text }]);
    }
  });

  archiveDeskBtn.addEventListener('click', openArchiveMode);
  backdrop.querySelector('#crHealthCopy')?.addEventListener('click', (e) => {
    if (!lastHealth) return;
    navigator.clipboard?.writeText(JSON.stringify(lastHealth, null, 2)).catch(() => {});
    const btn = e.currentTarget;
    btn.textContent = '已复制';
    setTimeout(() => { btn.textContent = '复制诊断单'; }, 1200);
  });

  fetchHealth();
  setInterval(fetchHealth, 60000);
})();

/* Silky Lenis-style Inertial Wheel Smooth Scrolling for #itemList (fixes mechanical Windows mouse wheel stepping) */
(() => {
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
  const attachSmoothWheel = (el) => {
    if (!el || el.dataset.crSmoothWheel) return;
    el.dataset.crSmoothWheel = '1';
    let targetY = el.scrollTop;
    let currentY = el.scrollTop;
    let rafId = 0;

    const tick = () => {
      const diff = targetY - currentY;
      if (Math.abs(diff) < 0.5) {
        el.scrollTop = targetY;
        rafId = 0;
        return;
      }
      currentY += diff * 0.16;
      el.scrollTop = currentY;
      rafId = requestAnimationFrame(tick);
    };

    el.addEventListener('wheel', (e) => {
      if (e.ctrlKey || e.metaKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
      /* Only smooth discrete mouse wheel ticks; keep fine trackpad gestures native */
      if (e.deltaMode === 0 && Math.abs(e.deltaY) < 28) return;
      e.preventDefault();
      if (!rafId) {
        currentY = el.scrollTop;
        targetY = el.scrollTop;
      }
      const delta = e.deltaMode === 1 ? e.deltaY * 32 : e.deltaY * 1.15;
      const maxScroll = Math.max(0, el.scrollHeight - el.clientHeight);
      targetY = Math.max(0, Math.min(maxScroll, targetY + delta));
      if (!rafId) rafId = requestAnimationFrame(tick);
    }, { passive: false });

    /* Cancel inertia immediately if user grabs scrollbar or programmatic scroll jumps */
    el.addEventListener('pointerdown', () => {
      if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
    });
  };

  attachSmoothWheel(document.getElementById('itemList'));
})();

/* Fast Item Switching: immediately abort/release previous video/audio HTTP Range streams on openItem() */
(() => {
  const wrapOpen = () => {
    if (typeof window.openItem !== 'function' || window.openItem._crFastSwitchWrapped) return;
    const orig = window.openItem;
    const wrapped = async function (id, rerender = true) {
      if (document.body.classList.contains('cr-archive-mode')) {
        const al = document.getElementById('crArchivedList');
        const isArch = al && al.querySelector(`.item[data-id="${CSS.escape(String(id || ''))}"]`);
        if (!isArch) return;
      }
      /* Optimistic 0ms title switch + subtle fade while single gzipped detail JSON loads */
      const detailEl = document.getElementById('detail');
      const titleEl = document.getElementById('title');
      const rowSel = `.item[data-id="${CSS.escape(String(id || ''))}"] .item-title`;
      const rowTitle = (document.body.classList.contains('cr-archive-mode')
        ? document.querySelector(`#crArchivedList ${rowSel}`)
        : document.querySelector(`#itemList ${rowSel}`))?.textContent?.trim();
      if (rowTitle && titleEl) titleEl.textContent = rowTitle;
      detailEl?.classList.add('cr-loading-detail');
      try {
        return await orig.call(this, id, rerender);
      } finally {
        detailEl?.classList.remove('cr-loading-detail');
      }
    };
    wrapped._crFastSwitchWrapped = true;
    wrapped._crArchiveWrapped = true;
    window.openItem = wrapped;
  };
  wrapOpen();
  window.addEventListener('DOMContentLoaded', wrapOpen);
})();

/* Full-screen Frosted Breathing Splash Controller (~1s minimum + wait for initial detail ready) */
(() => {
  const splash = document.getElementById('misoSplash');
  if (!splash) return;
  const startedAt = performance.now();
  const MIN_MS = 950;
  const MAX_MS = 3800;
  let dismissed = false;

  const dismiss = () => {
    if (dismissed) return;
    dismissed = true;
    const elapsed = performance.now() - startedAt;
    const wait = Math.max(0, MIN_MS - elapsed);
    setTimeout(() => {
      let cleaned = false;
      const cleanup = () => {
        if (cleaned) return;
        cleaned = true;
        splash.remove();
      };
      splash.addEventListener('transitionend', (ev) => {
        if (ev.target === splash && ev.propertyName === 'transform') cleanup();
      });
      splash.classList.add('is-done');
      setTimeout(cleanup, 760);
    }, wait);
  };

  const isReady = () => {
    const detail = document.getElementById('detail');
    const list = document.getElementById('itemList');
    const pills = document.querySelector('.cr-head-pills');
    const detailShown = detail && !detail.classList.contains('hidden');
    const listLoaded = list && list.children.length > 0;
    const pillsReady = pills && pills.children.length > 0;
    return Boolean(detailShown && listLoaded && pillsReady);
  };

  if (isReady()) {
    dismiss();
  } else {
    const obs = new MutationObserver(() => {
      if (isReady()) {
        obs.disconnect();
        dismiss();
      }
    });
    const target = document.querySelector('.workspace') || document.body;
    obs.observe(target, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
    setTimeout(() => {
      obs.disconnect();
      dismiss();
    }, MAX_MS);
  }
})();

/* Prevent hidden legacy #mediaStage from firing duplicate background <video>/<audio> HTTP 206 downloads */
(() => {
  const stage = document.getElementById('mediaStage');
  if (!stage) return;
  const purgeHiddenMedia = () => {
    stage.querySelectorAll('video, audio').forEach((el) => {
      try {
        el.pause();
        el.preload = 'none';
        el.removeAttribute('src');
        el.remove();
      } catch {}
    });
  };
  new MutationObserver(purgeHiddenMedia).observe(stage, { childList: true, subtree: true });
  purgeHiddenMedia();
})();

/* Format sidebar calendar month label from "2026 年 11 月" to minimal "2026 · 11" */
(() => {
  const label = document.getElementById('sidebarMonthLabel');
  if (!label) return;
  const formatMonth = () => {
    const raw = (label.textContent || '').trim();
    const m = raw.match(/(\d{4})\s*年\s*(\d{1,2})\s*月/);
    if (m) {
      const next = `${m[1]} · ${String(m[2]).padStart(2, '0')}`;
      if (label.textContent !== next) label.textContent = next;
    }
  };
  new MutationObserver(formatMonth).observe(label, { childList: true, characterData: true, subtree: true });
  formatMonth();
})();

/* Mark "今天" date group for Miso blue dot accent */
(() => {
  const list = document.getElementById('itemList');
  if (!list) return;
  const markToday = () => {
    list.querySelectorAll('.date-group').forEach((g) => {
      const txt = g.querySelector('.date-group-head strong')?.textContent?.trim();
      g.classList.toggle('cr-is-today', txt === '今天');
    });
  };
  new MutationObserver(markToday).observe(list, { childList: true });
  markToday();
})();


/* Miso standalone title editor: own textarea, no fighting with app.js focus/blur logic */
(() => {
  const titleRow = document.getElementById('titleRow');
  const titleEl = document.getElementById('title');
  const editBtn = document.getElementById('editTitle');
  const legacyForm = document.getElementById('inlineTitleEditor');
  if (!titleRow || !titleEl || !editBtn) return;

  const wrap = document.createElement('div');
  wrap.id = 'crTitleWrap';
  wrap.className = 'cr-title-wrap';

  const ta = document.createElement('textarea');
  ta.id = 'crTitleEditing';
  ta.rows = 1;
  ta.spellcheck = false;
  ta.setAttribute('aria-label', '标题');
  wrap.appendChild(ta);
  titleRow.parentNode.insertBefore(wrap, titleRow.nextSibling);

  let open = false;
  let initial = '';

  const autosize = () => {
    ta.style.height = 'auto';
    ta.style.height = `${ta.scrollHeight}px`;
  };

  const activeId = () => {
    const taskId = document.getElementById('taskId')?.textContent?.trim();
    if (taskId) return taskId;
    const row = document.querySelector('#itemList .item.active, #crArchivedList .item.active');
    return row?.dataset?.id || new URLSearchParams(location.search).get('item') || '';
  };

  const cleanTitle = (value) => String(value || '').split(/\s*#\s*/u)[0]
    .replace(/^[\s:：;；/|·._-]+|[\s:：;；/|·._-]+$/g, '').trim();

  const close = () => {
    open = false;
    wrap.classList.remove('open');
    document.body.classList.remove('cr-title-editing');
  };

  const commit = () => {
    if (!open) return;
    const next = ta.value.trim();
    const id = activeId();
    close();
    if (!next || next === initial || !id) return;
    if (typeof window.renameItem === 'function') {
      window.renameItem(id, next, null);
    } else {
      fetch(`/api/items/${encodeURIComponent(id)}/rename`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: next }),
      }).then(() => window.openItem && window.openItem(id, false)).catch(() => {});
    }
  };

  const start = () => {
    if (open) return;
    if (legacyForm) legacyForm.classList.add('hidden');
    const current = titleEl.textContent || '';
    initial = cleanTitle(current) || current.trim();
    ta.value = initial;
    open = true;
    document.body.classList.add('cr-title-editing');
    wrap.classList.add('open');
    autosize();
    requestAnimationFrame(() => {
      ta.focus();
      ta.select();
      autosize();
    });
  };

  editBtn.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopImmediatePropagation();
    start();
  }, true);

  titleEl.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopImmediatePropagation();
    start();
  }, true);

  ta.addEventListener('input', autosize);

  ta.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      close();
      return;
    }
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      commit();
    }
  });

  ta.addEventListener('blur', () => {
    setTimeout(() => {
      if (!open) return;
      if (document.activeElement === ta) return;
      commit();
    }, 0);
  });

  /* leaving the item or closing detail also ends editing safely */
  document.addEventListener('pointerdown', (e) => {
    if (!open) return;
    if (wrap.contains(e.target)) return;
    commit();
  }, true);
})();

/* Preserve original caption line breaks (\n) and leading numbers (e.g. "11月审美积累") in displayTitle() */
(() => {
  window.displayTitle = function (value) {
    const original = String(value || '')
      .replace(/[ \t]+/g, ' ')
      .replace(/\n[ \t]*/g, '\n')
      .replace(/[ \t]*\n/g, '\n')
      .trim();
    if (!original) return '未命名记录';
    let title = original
      .replace(/https?:\/\/\S+/gi, ' ')
      .replace(/(?:复制打开抖音|打开抖音|复制此链接|打开Dou音搜索|直接观看视频)[，,：: \t]*/gi, ' ')
      .replace(/[ \t]+/g, ' ')
      .replace(/\n{2,}/g, '\n')
      .trim();
    const bracket = title.match(/^【[^】]{1,36}】[ \t]*(.+)$/s);
    if (bracket && bracket[1] && bracket[1].trim()) title = bracket[1].trim();
    title = title
      .replace(/#[^\s#]+/gu, '')
      .replace(/[ \t]{2,}/g, ' ')
      .replace(/[ \t]*\n[ \t]*/g, '\n')
      .replace(/\n{2,}/g, '\n')
      .replace(/^[\s:：;；/|·._-]+|[\s:：;；/|·._-]+$/g, '')
      .trim();
    return title || original;
  };
})();

/* Remove native browser title="..." tooltip on #title so it never duplicates #titleTooltip */
(() => {
  const titleEl = document.getElementById('title');
  if (!titleEl) return;
  const clearNativeTitle = () => {
    if (titleEl.hasAttribute('title')) titleEl.removeAttribute('title');
  };
  new MutationObserver(clearNativeTitle).observe(titleEl, { attributes: true, attributeFilter: ['title'] });
  clearNativeTitle();
})();

/* Douyin Live Photo: attach lazy hover/tap muted loop playback to images with live_video_url */
(() => {
  const stream = document.getElementById('documentStream');
  if (!stream) return;

  const wireLivePhotos = () => {
    const taskId = document.getElementById('taskId')?.textContent?.trim();
    const detail = taskId && window.__crDetailCache?.get(taskId);
    const assets = Array.isArray(detail?.assets) ? detail.assets : [];
    if (!assets.length) return;
    const liveMap = new Map();
    assets.forEach((a) => {
      if (a?.asset_id && a?.live_video_url) liveMap.set(a.asset_id, a.live_video_url);
    });
    if (!liveMap.size) return;

    stream.querySelectorAll('.document-image[data-asset-id]').forEach((fig) => {
      if (fig.dataset.crLiveWired) return;
      const liveUrl = liveMap.get(fig.dataset.assetId);
      if (!liveUrl) return;
      const box = fig.querySelector('.document-image-open');
      if (!box) return;
      fig.dataset.crLiveWired = '1';
      fig.classList.add('cr-has-live');

      const vid = document.createElement('video');
      vid.className = 'cr-live-video';
      vid.muted = true;
      vid.loop = true;
      vid.playsInline = true;
      vid.preload = 'none';
      box.appendChild(vid);

      const startLive = () => {
        if (!vid.src) vid.src = liveUrl;
        fig.classList.add('cr-live-playing');
        vid.play().catch(() => {});
      };
      const pauseLive = () => {
        try { vid.pause(); } catch {}
      };

      /* Add subtle mute/unmute pill to the existing bottom .cr-media-bar (Option A: zero overlay on canvas) */
      const mediaBar = fig.querySelector('.cr-media-bar');
      if (mediaBar && !mediaBar.querySelector('.cr-live-mute-btn')) {
        const muteBtn = document.createElement('button');
        muteBtn.type = 'button';
        muteBtn.className = 'cr-media-action cr-live-mute-btn';
        muteBtn.textContent = '🔇 静音';
        muteBtn.addEventListener('click', (e) => {
          e.preventDefault();
          e.stopPropagation();
          vid.muted = !vid.muted;
          muteBtn.textContent = vid.muted ? '🔇 静音' : '🔊 有声';
          if (!vid.muted) startLive();
        });
        mediaBar.appendChild(muteBtn);
      }

      /* Auto-play muted loop when scrolled into view; pause when out of view */
      let inView = false;
      const io = new IntersectionObserver((entries) => {
        inView = Boolean(entries[0]?.isIntersecting);
        if (inView) startLive();
        else pauseLive();
      }, { threshold: 0.15 });
      io.observe(fig);

      /* Gentle 350ms hover dwell to pause (never abrupt on quick mouse pass); resume on leave */
      let hoverPauseTimer = 0;
      box.addEventListener('pointerenter', () => {
        clearTimeout(hoverPauseTimer);
        hoverPauseTimer = setTimeout(() => {
          pauseLive();
        }, 350);
      });
      box.addEventListener('pointerleave', () => {
        clearTimeout(hoverPauseTimer);
        if (inView) startLive();
      });
      box.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        clearTimeout(hoverPauseTimer);
        if (vid.paused) startLive();
        else pauseLive();
      });
    });
  };

  new MutationObserver(() => requestAnimationFrame(wireLivePhotos)).observe(stream, { childList: true, subtree: true });
  wireLivePhotos();
})();

/* Unified Region Crop OCR Controller (works identically on video, live photo, and static image) */
(() => {
  const fmtSec = (s) => {
    const n = Math.max(0, Math.floor(Number(s) || 0));
    return `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`;
  };

  window.__crStartCropOcr = (assetEl, assetId, triggerBtn) => {
    if (!assetEl) return;
    /* Toggle off if already cropping */
    const existing = assetEl.querySelector('.cr-crop-overlay');
    if (existing) {
      existing.remove();
      return;
    }

    const liveVid = assetEl.querySelector('video.cr-live-video');
    const mainVid = assetEl.querySelector('video:not(.cr-live-video)');
    const imgEl = assetEl.querySelector('img');
    const mediaEl = (liveVid && liveVid.readyState >= 2) ? liveVid : (mainVid || imgEl);
    if (!mediaEl) return;

    const isVideo = mediaEl.tagName === 'VIDEO';
    if (isVideo) {
      try { mediaEl.pause(); } catch {}
    }

    const host = mediaEl.closest('.document-image-open') || mediaEl.parentElement;
    if (!host) return;
    host.classList.add('cr-crop-host');

    const overlay = document.createElement('div');
    overlay.className = 'cr-crop-overlay';
    overlay.innerHTML = '<div class="cr-crop-rect"></div>';
    const rectEl = overlay.querySelector('.cr-crop-rect');
    host.appendChild(overlay);

    const cleanup = () => {
      overlay.remove();
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('pointerdown', onOutsideDown, true);
    };
    const onKey = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        cleanup();
      }
    };
    const onOutsideDown = (e) => {
      if (!overlay.contains(e.target) && (!triggerBtn || !triggerBtn.contains(e.target))) {
        cleanup();
      }
    };
    document.addEventListener('keydown', onKey);
    requestAnimationFrame(() => document.addEventListener('pointerdown', onOutsideDown, true));

    let startX = 0, startY = 0, dragging = false;
    const getRel = (e) => {
      const r = overlay.getBoundingClientRect();
      return {
        x: Math.max(0, Math.min(r.width, e.clientX - r.left)),
        y: Math.max(0, Math.min(r.height, e.clientY - r.top)),
        w: r.width,
        h: r.height,
      };
    };

    overlay.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      e.stopPropagation();
      const pt = getRel(e);
      startX = pt.x;
      startY = pt.y;
      dragging = true;
      rectEl.style.display = 'block';
      rectEl.style.left = `${startX}px`;
      rectEl.style.top = `${startY}px`;
      rectEl.style.width = '0px';
      rectEl.style.height = '0px';
      overlay.setPointerCapture?.(e.pointerId);
    });

    overlay.addEventListener('pointermove', (e) => {
      if (!dragging) return;
      const pt = getRel(e);
      const x = Math.min(startX, pt.x);
      const y = Math.min(startY, pt.y);
      const w = Math.abs(pt.x - startX);
      const h = Math.abs(pt.y - startY);
      rectEl.style.left = `${x}px`;
      rectEl.style.top = `${y}px`;
      rectEl.style.width = `${w}px`;
      rectEl.style.height = `${h}px`;
    });

    overlay.addEventListener('pointerup', async (e) => {
      if (!dragging) return;
      dragging = false;
      const pt = getRel(e);
      const bx = Math.min(startX, pt.x);
      const by = Math.min(startY, pt.y);
      const bw = Math.abs(pt.x - startX);
      const bh = Math.abs(pt.y - startY);
      const overlayRect = overlay.getBoundingClientRect();
      const mediaRect = mediaEl.getBoundingClientRect();
      cleanup();
      if (bw < 12 || bh < 12) return;

      const natW = isVideo ? mediaEl.videoWidth : mediaEl.naturalWidth;
      const natH = isVideo ? mediaEl.videoHeight : mediaEl.naturalHeight;
      if (!natW || !natH) return;

      /* Compute actual rendered media box inside object-fit: contain */
      const elemW = mediaRect.width;
      const elemH = mediaRect.height;
      const scale = Math.min(elemW / natW, elemH / natH);
      const renW = natW * scale;
      const renH = natH * scale;
      const offX = (mediaRect.left - overlayRect.left) + (elemW - renW) / 2;
      const offY = (mediaRect.top - overlayRect.top) + (elemH - renH) / 2;

      const sx = Math.max(0, Math.round((bx - offX) / scale));
      const sy = Math.max(0, Math.round((by - offY) / scale));
      const sw = Math.min(natW - sx, Math.round(bw / scale));
      const sh = Math.min(natH - sy, Math.round(bh / scale));
      if (sw < 8 || sh < 8) return;

      const canvas = document.createElement('canvas');
      canvas.width = sw;
      canvas.height = sh;
      const ctx = canvas.getContext('2d');
      ctx.drawImage(mediaEl, sx, sy, sw, sh, 0, 0, sw, sh);
      const dataUrl = canvas.toDataURL('image/png');

      const curId = document.getElementById('taskId')?.textContent?.trim();
      if (!curId) return;
      const videoTime = isVideo ? Math.round((mediaEl.currentTime || 0) * 100) / 100 : null;

      const oldLabel = triggerBtn?.textContent || '⌖ 框选识字';
      if (triggerBtn) {
        triggerBtn.disabled = true;
        triggerBtn.textContent = '识别中…';
      }
      try {
        const res = await fetch(`/api/items/${encodeURIComponent(curId)}/ocr-crop`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ image_data_url: dataUrl, asset_id: assetId || '', video_time: videoTime }),
        });
        const data = await res.json();
        if (!res.ok || !data.ok) throw new Error(data.error || '框选识别失败');

        window.__crDetailCache?.delete(curId);
        const txt = (data.text || '').trim();
        if (!txt) {
          alert('未识别到文字');
        } else {
          navigator.clipboard?.writeText(txt).catch(() => {});
          window.__crAutoExpandAssets?.add(assetId);
          window.__crLastCropFlash = { assetId, text: txt };
          if (typeof window.openItem === 'function') {
            window.openItem(curId, false);
          }
        }
      } catch (err) {
        alert(err?.message || '框选识别失败');
      } finally {
        if (triggerBtn) {
          triggerBtn.disabled = false;
          triggerBtn.textContent = oldLabel;
        }
      }
    });
  };
})();


/* In-Page Search Highlighter & Auto-Expand Navigator (triggered when opening an item from Spotlight) */
(() => {
  let pendingFind = null;
  let activeMarks = [];
  let activeIdx = 0;
  let retryTimer = 0;

  const findBar = document.createElement('div');
  findBar.id = 'crFindBar';
  findBar.className = 'cr-find-bar hidden';
  findBar.innerHTML = `
    <span class="cr-find-query" id="crFindQuery"></span>
    <span class="cr-find-count" id="crFindCount"></span>
    <button type="button" class="cr-find-btn" id="crFindPrev" title="上一处">↑</button>
    <button type="button" class="cr-find-btn" id="crFindNext" title="下一处">↓</button>
    <button type="button" class="cr-find-btn" id="crFindClose" title="关闭 (Esc)">×</button>
  `;
  document.body.appendChild(findBar);

  const queryEl = findBar.querySelector('#crFindQuery');
  const countEl = findBar.querySelector('#crFindCount');

  const clearMarks = () => {
    clearTimeout(retryTimer);
    document.querySelectorAll('mark.cr-find-mark').forEach((m) => {
      const parent = m.parentNode;
      if (!parent) return;
      parent.replaceChild(document.createTextNode(m.textContent || ''), m);
      parent.normalize();
    });
    activeMarks = [];
    activeIdx = 0;
    findBar.classList.add('hidden');
  };

  const focusMark = (idx) => {
    if (!activeMarks.length) return;
    activeIdx = ((idx % activeMarks.length) + activeMarks.length) % activeMarks.length;
    activeMarks.forEach((m, i) => m.classList.toggle('is-current', i === activeIdx));
    const cur = activeMarks[activeIdx];
    cur.scrollIntoView({ behavior: 'smooth', block: 'center' });
    countEl.textContent = `${activeIdx + 1} / ${activeMarks.length}`;
  };

  const highlightInRoot = (root, regex) => {
    if (!root) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        const p = node.parentElement;
        if (!p) return NodeFilter.FILTER_REJECT;
        if (p.closest('.hidden, script, style, button, .cr-media-bar, .cr-crop-item-ops, .cr-inline-ts, .cr-inline-crop-tag, .cr-inline-ocr-tag, mark.cr-find-mark')) {
          return NodeFilter.FILTER_REJECT;
        }
        return regex.test(node.nodeValue) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
      },
    });
    const nodes = [];
    let n;
    while ((n = walker.nextNode())) nodes.push(n);
    nodes.forEach((textNode) => {
      const text = textNode.nodeValue;
      regex.lastIndex = 0;
      const frag = document.createDocumentFragment();
      let last = 0;
      let match;
      while ((match = regex.exec(text)) !== null) {
        if (match.index > last) frag.appendChild(document.createTextNode(text.slice(last, match.index)));
        const mark = document.createElement('mark');
        mark.className = 'cr-find-mark';
        mark.textContent = match[0];
        frag.appendChild(mark);
        activeMarks.push(mark);
        last = match.index + match[0].length;
        if (match[0].length === 0) break;
      }
      if (last < text.length) frag.appendChild(document.createTextNode(text.slice(last)));
      textNode.parentNode?.replaceChild(frag, textNode);
    });
  };

  const applyPendingFind = (attempt = 0) => {
    if (!pendingFind) return;
    const curId = document.getElementById('taskId')?.textContent?.trim() || '';
    const stream = document.getElementById('documentStream');
    if (curId !== pendingFind.itemId || !stream || !stream.children.length) {
      if (attempt < 20) retryTimer = setTimeout(() => applyPendingFind(attempt + 1), 120);
      return;
    }
    const { query } = pendingFind;
    const tokens = query
      .split(/\s+/)
      .filter((t) => t && !t.startsWith('#'))
      .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
    if (!tokens.length) {
      pendingFind = null;
      return;
    }
    /* Wait briefly for media panels (.cr-inline-text) to finish hydrating */
    if (attempt < 6 && !stream.querySelector('.cr-inline-text') && stream.querySelector('.document-asset')) {
      retryTimer = setTimeout(() => applyPendingFind(attempt + 1), 140);
      return;
    }

    pendingFind = null;
    clearMarks();
    const regex = new RegExp(`(${tokens.join('|')})`, 'gi');

    /* Auto-expand any OCR / transcript panel that contains a match */
    stream.querySelectorAll('.cr-inline-text').forEach((panel) => {
      if (!regex.test(panel.textContent || '')) return;
      regex.lastIndex = 0;
      if (panel.classList.contains('hidden')) {
        panel.classList.remove('hidden');
        const toggleBtn = panel.previousElementSibling?.querySelector('[data-cr-toggle]');
        if (toggleBtn) {
          toggleBtn.textContent = toggleBtn.textContent.replace('▸', '▾').replace('查看', '收起').replace('展开', '收起');
        }
      }
      const autoBody = panel.querySelector('.cr-auto-body.hidden');
      if (autoBody && regex.test(autoBody.textContent || '')) {
        regex.lastIndex = 0;
        autoBody.classList.remove('hidden');
        const autoBtn = panel.querySelector('[data-cr-toggle-auto]');
        if (autoBtn) autoBtn.textContent = '▾ 收起自动全文';
      }
    });

    highlightInRoot(document.getElementById('title'), regex);
    highlightInRoot(stream, regex);

    if (activeMarks.length) {
      queryEl.textContent = query;
      findBar.classList.remove('hidden');
      focusMark(0);
    }
  };

  findBar.querySelector('#crFindPrev').addEventListener('click', () => focusMark(activeIdx - 1));
  findBar.querySelector('#crFindNext').addEventListener('click', () => focusMark(activeIdx + 1));
  findBar.querySelector('#crFindClose').addEventListener('click', clearMarks);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !findBar.classList.contains('hidden')) {
      clearMarks();
    }
  });

  window.__crScheduleInPageFind = (itemId, query) => {
    clearMarks();
    pendingFind = { itemId, query };
    retryTimer = setTimeout(() => applyPendingFind(0), 600);
  };
  window.__crOnMediaEnhanced = (itemId) => {
    if (pendingFind && pendingFind.itemId === itemId) {
      clearTimeout(retryTimer);
      requestAnimationFrame(() => applyPendingFind(10));
    }
  };
})();


/* Plan 2: Floating Frosted-Glass Bookmark Pill on Unified #detail Scroll */
(() => {
  const detail = document.getElementById('detail');
  const detailHead = detail?.querySelector('.detail-head');
  const titleEl = document.getElementById('title');
  if (!detail || !detailHead || !titleEl) return;

  const anchor = document.createElement('div');
  anchor.id = 'crFloatTitleAnchor';
  anchor.className = 'cr-float-title-anchor';
  anchor.innerHTML = `
    <div id="crFloatTitlePill" class="cr-float-title-pill" role="region" aria-label="当前标题">
      <span id="crFloatProgressFill" class="cr-float-progress-fill" aria-hidden="true"></span>
      <span id="crFloatProgressHit" class="cr-float-progress-hit" title="点击或拖动定位进度"></span>
      <button type="button" id="crFloatTitleBtn" class="cr-float-title-btn" title="回到顶部">
        <span class="cr-float-title-arrow">
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="m18 15-6-6-6 6"/></svg>
          <span id="crFloatPct">TOP</span>
        </span>
        <span id="crFloatTitleText" class="cr-float-title-btn-text"></span>
      </button>
    </div>
  `;
  detail.prepend(anchor);

  const pill = anchor.querySelector('#crFloatTitlePill');
  const titleBtn = anchor.querySelector('#crFloatTitleBtn');
  const titleTxtEl = anchor.querySelector('#crFloatTitleText');
  const pctEl = anchor.querySelector('#crFloatPct');
  const fillEl = anchor.querySelector('#crFloatProgressFill');
  const leftHit = anchor.querySelector('#crFloatProgressHit');

  /* Right-edge slim custom scrollbar (starts 112px below top to clear the top-right paper peel) */
  const contentHost = detail.parentElement;
  const rightTrack = document.createElement('div');
  rightTrack.id = 'crRightScrollTrack';
  rightTrack.className = 'cr-right-scroll-track is-hidden';
  rightTrack.innerHTML = '<div id="crRightScrollThumb" class="cr-right-scroll-thumb"></div>';
  if (contentHost) {
    if (getComputedStyle(contentHost).position === 'static') contentHost.style.position = 'relative';
    contentHost.appendChild(rightTrack);
  }
  const rightThumb = rightTrack.querySelector('#crRightScrollThumb');
  let fadeTimer = 0;

  const syncTitle = () => {
    const raw = (titleEl.textContent || '').trim().split(/\r?\n/)[0].trim();
    titleTxtEl.textContent = raw || '未命名记录';
  };
  const syncVisibility = () => {
    const padLeft = parseFloat(getComputedStyle(detailHead).paddingLeft) || 0;
    const hasLeftSpace = padLeft >= 132;
    if (hasLeftSpace) {
      pill.style.width = `${Math.min(156, Math.floor(padLeft - 36))}px`;
    }
    const maxScroll = Math.max(0, detail.scrollHeight - detail.clientHeight);
    const ratio = maxScroll > 0 ? Math.max(0, Math.min(1, detail.scrollTop / maxScroll)) : 0;
    const pct = Math.round(ratio * 100);
    if (pctEl) pctEl.textContent = `${pct}%`;
    if (fillEl) fillEl.style.height = `${pct}%`;
    const threshold = Math.max(72, detailHead.offsetHeight - 12);
    pill.classList.toggle('is-visible', hasLeftSpace && detail.scrollTop > threshold);

    /* Sync right slim scrollbar thumb */
    const needScroll = maxScroll > 16 && !detail.classList.contains('hidden');
    rightTrack.classList.toggle('is-hidden', !needScroll);
    if (needScroll && rightThumb) {
      const trackH = rightTrack.clientHeight || 200;
      const thumbH = Math.max(36, Math.min(trackH * 0.55, Math.round((detail.clientHeight / detail.scrollHeight) * trackH)));
      const thumbTop = Math.round(ratio * (trackH - thumbH));
      rightThumb.style.height = `${thumbH}px`;
      rightThumb.style.transform = `translateY(${thumbTop}px)`;
    }
  };
  const showRightBriefly = () => {
    rightTrack.classList.add('is-active');
    clearTimeout(fadeTimer);
    fadeTimer = setTimeout(() => rightTrack.classList.remove('is-active'), 950);
  };

  /* Scrubbing helper for both left rail and right slim track */
  const bindScrub = (el, isRightTrack) => {
    if (!el) return;
    const scrubTo = (clientY) => {
      const rect = el.getBoundingClientRect();
      const r = Math.max(0, Math.min(1, (clientY - rect.top) / Math.max(1, rect.height)));
      const maxScroll = Math.max(0, detail.scrollHeight - detail.clientHeight);
      detail.scrollTop = r * maxScroll;
    };
    el.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (isRightTrack) rightTrack.classList.add('is-dragging');
      el.setPointerCapture?.(e.pointerId);
      scrubTo(e.clientY);
      const onMove = (ev) => scrubTo(ev.clientY);
      const onUp = () => {
        if (isRightTrack) rightTrack.classList.remove('is-dragging');
        el.removeEventListener('pointermove', onMove);
        el.removeEventListener('pointerup', onUp);
        el.removeEventListener('pointercancel', onUp);
      };
      el.addEventListener('pointermove', onMove);
      el.addEventListener('pointerup', onUp);
      el.addEventListener('pointercancel', onUp);
    });
  };
  bindScrub(leftHit, false);
  bindScrub(rightTrack, true);

  detail.addEventListener('scroll', () => {
    syncVisibility();
    showRightBriefly();
  }, { passive: true });
  window.addEventListener('resize', syncVisibility, { passive: true });

  detail.addEventListener('scroll', syncVisibility, { passive: true });
  new MutationObserver(() => {
    syncTitle();
    syncVisibility();
  }).observe(titleEl, { childList: true, characterData: true, subtree: true });

  titleBtn.addEventListener('click', () => {
    detail.scrollTo({ top: 0, behavior: 'smooth' });
  });

  syncTitle();
  syncVisibility();
})();

/* Independent Layered ✦ AI Understanding Panel (never shares DOM with app.js #documentStream) */
(() => {
  const mediaPane = document.getElementById('mediaPane');
  const stream = document.getElementById('documentStream');
  if (!mediaPane || !stream) return;

  let host = document.getElementById('crAiAnalysisHost');
  if (!host) {
    host = document.createElement('section');
    host.id = 'crAiAnalysisHost';
    host.className = 'cr-ai-section hidden';
    host.setAttribute('aria-label', 'AI 理解');
    stream.insertAdjacentElement('afterend', host);
  }

  const esc = (s) => String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');

  const renderInline = (line) => {
    let out = esc(line);
    out = out.replace(/`([^`\n]+)`/g, '<code>$1</code>');
    out = out.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
    out = out.replace(/(^|[^\w*])\*([^*\s][^*\n]*?)\*(?!\*)/g, '$1<em>$2</em>');
    return out;
  };

  const renderMarkdown = (raw) => {
    const lines = String(raw || '').split(/\r?\n/);
    const parts = [];
    let inList = false;
    const closeList = () => {
      if (inList) { parts.push('</ul>'); inList = false; }
    };
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) {
        closeList();
        continue;
      }
      const h = trimmed.match(/^(#{1,4})\s+(.+)$/);
      if (h) {
        closeList();
        const tag = h[1].length <= 2 ? 'h3' : 'h4';
        parts.push(`<${tag}>${renderInline(h[2])}</${tag}>`);
        continue;
      }
      const q = trimmed.match(/^>\s?(.*)$/);
      if (q) {
        closeList();
        parts.push(`<blockquote>${renderInline(q[1])}</blockquote>`);
        continue;
      }
      const li = trimmed.match(/^[-*•]\s+(.+)$/);
      if (li) {
        if (!inList) { parts.push('<ul>'); inList = true; }
        parts.push(`<li>${renderInline(li[1])}</li>`);
        continue;
      }
      closeList();
      parts.push(`<p>${renderInline(trimmed)}</p>`);
    }
    closeList();
    return parts.join('');
  };

  let lastRenderedKey = '';

  const renderAiPanel = (detail) => {
    const list = Array.isArray(detail?.ai_analyses) ? detail.ai_analyses : [];
    const itemId = detail?.id || '';
    if (!itemId || !list.length) {
      host.classList.add('hidden');
      host.innerHTML = '';
      lastRenderedKey = '';
      return;
    }
    const key = `${itemId}:${list.map((x) => `${x.id}:${x.updated_at}`).join(',')}`;
    if (key === lastRenderedKey && !host.classList.contains('hidden')) return;
    lastRenderedKey = key;

    const cardsHtml = list.map((entry, idx) => {
      const agent = esc(entry.source_agent || 'AI Agent');
      const model = entry.model ? ` · ${esc(entry.model)}` : '';
      const ts = entry.updated_at ? String(entry.updated_at).replace('T', ' ').slice(0, 16) : '';
      const titleHtml = entry.title ? `<div class="cr-ai-card-title">${esc(entry.title)}</div>` : '';
      return `
        <article class="cr-ai-card" data-ai-id="${esc(entry.id)}">
          <div class="cr-ai-card-head">
            <div class="cr-ai-card-meta">
              <span class="cr-ai-agent-pill">${agent}${model}</span>
              ${ts ? `<span>${esc(ts)}</span>` : ''}
            </div>
            <div class="cr-ai-card-ops">
              <button type="button" class="cr-ai-op-btn" data-ai-copy="${idx}">复制</button>
              <button type="button" class="cr-ai-op-btn is-danger" data-ai-del="${esc(entry.id)}">删除</button>
            </div>
          </div>
          ${titleHtml}
          <div class="cr-ai-body">${renderMarkdown(entry.content)}</div>
        </article>
      `;
    }).join('');

    host.innerHTML = `
      <div class="cr-ai-shell">
        <button type="button" class="cr-ai-header" id="crAiToggleBtn" aria-expanded="true">
          <span class="cr-ai-header-left">
            <span class="cr-ai-spark">✦</span>
            <span>AI 理解</span>
            <span class="cr-ai-count">${list.length} 条</span>
          </span>
          <span class="cr-ai-chevron" id="crAiChevron">▾ 收起</span>
        </button>
        <div class="cr-ai-list" id="crAiList">${cardsHtml}</div>
      </div>
    `;
    host.classList.remove('hidden');

    const toggleBtn = host.querySelector('#crAiToggleBtn');
    const listEl = host.querySelector('#crAiList');
    const chevEl = host.querySelector('#crAiChevron');
    toggleBtn?.addEventListener('click', () => {
      const hidden = listEl.classList.toggle('hidden');
      toggleBtn.setAttribute('aria-expanded', String(!hidden));
      if (chevEl) chevEl.textContent = hidden ? '▸ 展开' : '▾ 收起';
    });

    host.querySelectorAll('[data-ai-copy]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const idx = Number(btn.dataset.aiCopy);
        const raw = list[idx]?.content || '';
        navigator.clipboard?.writeText(raw).catch(() => {});
        btn.textContent = '已复制';
        setTimeout(() => { btn.textContent = '复制'; }, 1200);
      });
    });

    host.querySelectorAll('[data-ai-del]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const aid = btn.dataset.aiDel;
        if (!aid || !itemId) return;
        btn.disabled = true;
        try {
          const res = await fetch(`/api/items/${encodeURIComponent(itemId)}/ai-analysis-delete`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: aid }),
          });
          if (res.ok) {
            window.__crDetailCache?.delete(itemId);
            const data = await res.json();
            renderAiPanel({ ...detail, ai_analyses: data.ai_analyses || [] });
          } else {
            btn.disabled = false;
          }
        } catch {
          btn.disabled = false;
        }
      });
    });
  };

  window.__crRenderAiAnalyses = renderAiPanel;
})();
