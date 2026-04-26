import { hasVault, initVault, unlockVault, saveVault, exportVault, importVault, changeMasterPassword, clearVault } from './vault.js';
import { generatePassword, checkStrength } from './generator.js';

// ── State ────────────────────────────────────────────────

const state = {
  key:            null,
  data:           null,   // { credentials: [], settings: {} }
  editingId:      null,   // null = new, string = editing existing
  filterTag:      null,
  searchQuery:    '',
  lockTimer:      null,
  genOptions:     { length: 16, upper: true, numbers: true, symbols: true }
};

// ── DOM refs ─────────────────────────────────────────────

const $ = id => document.getElementById(id);

// ── View routing ─────────────────────────────────────────

function showView(id) {
  document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
  const el = $(id);
  if (el) el.classList.add('active');

  const isApp = id !== 'view-lock';
  $('app-shell').classList.toggle('hidden', !isApp);

  if (isApp) {
    document.querySelectorAll('.nav-btn').forEach(b => {
      b.classList.toggle('active', b.dataset.view === id);
    });
  }
}

// ── Session / auto-lock ──────────────────────────────────

function resetLockTimer() {
  clearTimeout(state.lockTimer);
  const mins = state.data?.settings?.autoLockMinutes ?? 15;
  if (mins === 0) return;
  state.lockTimer = setTimeout(lock, mins * 60 * 1000);
}

function lock() {
  state.key  = null;
  state.data = null;
  clearTimeout(state.lockTimer);
  showView('view-lock');
  $('input-master').value = '';
  $('unlock-error').classList.add('hidden');
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden && state.key) lock();
});

['mousemove', 'keydown', 'pointerdown'].forEach(ev => {
  document.addEventListener(ev, () => { if (state.key) resetLockTimer(); }, { passive: true });
});

// ── Persistence helpers ──────────────────────────────────

async function persist() {
  await saveVault(state.data, state.key);
}

function newId() {
  return crypto.randomUUID();
}

// ── Lock screen ──────────────────────────────────────────

$('form-unlock').addEventListener('submit', async e => {
  e.preventDefault();
  const pwd = $('input-master').value;
  const btn = $('form-unlock').querySelector('button');
  btn.disabled = true;
  btn.textContent = 'Unlocking…';

  try {
    let result;
    if (hasVault()) {
      result = await unlockVault(pwd);
    } else {
      result = await initVault(pwd);
    }
    state.key  = result.key;
    state.data = result.data;
    $('unlock-error').classList.add('hidden');
    resetLockTimer();
    navigateTo('view-vault');
  } catch {
    $('unlock-error').classList.remove('hidden');
  } finally {
    btn.disabled = false;
    btn.textContent = hasVault() ? 'Unlock' : 'Create Vault';
  }
});

// Update button label based on whether vault exists
function refreshLockScreen() {
  const isNew = !hasVault();
  $('form-unlock').querySelector('button').textContent = isNew ? 'Create Vault' : 'Unlock';
  $('lock-tagline').textContent = isNew
    ? 'Set a master password to create your vault.'
    : 'Your team\'s credentials, secured.';
  $('lock-setup-hint').classList.toggle('hidden', !isNew);
}

$('btn-lock').addEventListener('click', lock);

// ── Navigation ───────────────────────────────────────────

function navigateTo(viewId) {
  showView(viewId);
  if (viewId === 'view-vault')   renderVault();
  if (viewId === 'view-health')  renderHealth();
  if (viewId === 'view-settings') renderSettings();
}

document.querySelectorAll('.nav-btn').forEach(btn => {
  btn.addEventListener('click', () => navigateTo(btn.dataset.view));
});

// ── Vault overview ───────────────────────────────────────

function renderVault() {
  const q      = state.searchQuery.toLowerCase();
  const creds  = state.data.credentials.filter(c => {
    const matchTag  = !state.filterTag || (c.tags || []).includes(state.filterTag);
    const matchText = !q ||
      c.service.toLowerCase().includes(q) ||
      c.username.toLowerCase().includes(q) ||
      (c.url || '').toLowerCase().includes(q);
    return matchTag && matchText;
  });

  renderTagFilter();
  renderCredentialList(creds);
  $('vault-count').textContent = `${state.data.credentials.length} credential${state.data.credentials.length !== 1 ? 's' : ''}`;
}

function allTags() {
  const set = new Set();
  state.data.credentials.forEach(c => (c.tags || []).forEach(t => set.add(t)));
  return [...set].sort();
}

function renderTagFilter() {
  const tags      = allTags();
  const container = $('tag-filter');
  container.innerHTML = '';

  const allBtn = makeTagChip('All', state.filterTag === null);
  allBtn.addEventListener('click', () => { state.filterTag = null; renderVault(); });
  container.appendChild(allBtn);

  tags.forEach(tag => {
    const chip = makeTagChip(tag, state.filterTag === tag);
    chip.addEventListener('click', () => {
      state.filterTag = state.filterTag === tag ? null : tag;
      renderVault();
    });
    container.appendChild(chip);
  });
}

function makeTagChip(label, active) {
  const btn = document.createElement('button');
  btn.className = 'tag-chip' + (active ? ' active' : '');
  btn.textContent = label;
  return btn;
}

function renderCredentialList(creds) {
  const list    = $('credential-list');
  const reused  = reusedPasswords();

  if (creds.length === 0) {
    list.innerHTML = state.data.credentials.length === 0
      ? emptyStateHTML('No credentials yet', 'Add your first credential to get started.', 'add-first-btn', '+ Add Credential')
      : '<div class="empty-state"><p class="empty-title">No results</p><p class="empty-sub">Try a different search or tag.</p></div>';
    if (state.data.credentials.length === 0) {
      list.querySelector('#add-first-btn')?.addEventListener('click', openAddForm);
    }
    return;
  }

  list.innerHTML = '';
  creds.forEach(c => {
    const isReused = reused.has(c.password);
    const strength = checkStrength(c.password);
    const card     = document.createElement('div');
    card.className = 'cred-card';
    card.innerHTML = `
      <div class="cred-main">
        <div class="cred-favicon" aria-hidden="true">${faviconLetter(c.service)}</div>
        <div class="cred-info">
          <div class="cred-service">
            ${escHtml(c.service)}
            ${isReused ? '<span class="badge badge-warn" title="Password reused">Reused</span>' : ''}
            <span class="badge badge-${strength.level}">${strength.level}</span>
          </div>
          <div class="cred-username">${escHtml(c.username)}</div>
          ${c.url ? `<div class="cred-url"><a href="${escHtml(c.url)}" target="_blank" rel="noopener">${escHtml(c.url)}</a></div>` : ''}
          ${(c.tags||[]).length ? `<div class="cred-tags">${c.tags.map(t=>`<span class="tag">${escHtml(t)}</span>`).join('')}</div>` : ''}
        </div>
      </div>
      <div class="cred-actions">
        <button class="btn-icon" data-action="copy-user" title="Copy username">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
          <span>User</span>
        </button>
        <button class="btn-icon" data-action="copy-pwd" title="Copy password">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
          <span>Password</span>
        </button>
        <button class="btn-icon" data-action="edit" title="Edit">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
        </button>
        <button class="btn-icon btn-danger" data-action="delete" title="Delete">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/></svg>
        </button>
      </div>
    `;

    card.addEventListener('click', async e => {
      const action = e.target.closest('[data-action]')?.dataset.action;
      if (!action) return;
      if (action === 'copy-user') await copyToClipboard(c.username, e.target.closest('button'));
      if (action === 'copy-pwd')  await copyToClipboard(c.password, e.target.closest('button'));
      if (action === 'edit')      openEditForm(c.id);
      if (action === 'delete')    { await deleteCredential(c.id); renderVault(); }
    });

    list.appendChild(card);
  });
}

function reusedPasswords() {
  const counts = new Map();
  state.data.credentials.forEach(c => {
    if (c.password) counts.set(c.password, (counts.get(c.password) || 0) + 1);
  });
  const reused = new Set();
  counts.forEach((n, pwd) => { if (n > 1) reused.add(pwd); });
  return reused;
}

function faviconLetter(service) {
  return (service || '?')[0].toUpperCase();
}

// ── Add / Edit form ──────────────────────────────────────

function openAddForm() {
  state.editingId = null;
  resetForm();
  $('form-title').textContent = 'New Credential';
  $('btn-delete-cred').classList.add('hidden');
  navigateTo('view-form');
}

function openEditForm(id) {
  const cred = state.data.credentials.find(c => c.id === id);
  if (!cred) return;
  state.editingId = id;
  fillForm(cred);
  $('form-title').textContent = 'Edit Credential';
  $('btn-delete-cred').classList.remove('hidden');
  navigateTo('view-form');
}

function resetForm() {
  $('form-cred').reset();
  $('generator-panel').classList.add('hidden');
  updateStrengthUI('');
  $('gen-preview').value = '';
}

function fillForm(cred) {
  $('field-service').value   = cred.service  || '';
  $('field-url').value       = cred.url       || '';
  $('field-username').value  = cred.username  || '';
  $('field-password').value  = cred.password  || '';
  $('field-notes').value     = cred.notes     || '';
  $('field-tags').value      = (cred.tags || []).join(', ');
  updateStrengthUI(cred.password || '');
}

$('btn-add-cred').addEventListener('click', openAddForm);

$('form-cred').addEventListener('submit', async e => {
  e.preventDefault();
  const cred = {
    id:       state.editingId || newId(),
    service:  $('field-service').value.trim(),
    url:      $('field-url').value.trim(),
    username: $('field-username').value.trim(),
    password: $('field-password').value,
    notes:    $('field-notes').value.trim(),
    tags:     $('field-tags').value.split(',').map(t => t.trim()).filter(Boolean),
    updatedAt: Date.now()
  };

  if (state.editingId) {
    const idx = state.data.credentials.findIndex(c => c.id === state.editingId);
    state.data.credentials[idx] = { ...state.data.credentials[idx], ...cred };
  } else {
    cred.createdAt = Date.now();
    state.data.credentials.push(cred);
  }

  await persist();
  navigateTo('view-vault');
});

$('btn-cancel-form').addEventListener('click', () => navigateTo('view-vault'));

$('btn-delete-cred').addEventListener('click', async () => {
  if (!confirm('Delete this credential?')) return;
  deleteCredential(state.editingId);
  navigateTo('view-vault');
});

async function deleteCredential(id) {
  state.data.credentials = state.data.credentials.filter(c => c.id !== id);
  await persist();
}

// Password field → live strength indicator
$('field-password').addEventListener('input', e => updateStrengthUI(e.target.value));

function updateStrengthUI(pwd) {
  const { level } = checkStrength(pwd);
  const bar  = $('strength-bar');
  const lbl  = $('strength-label');
  bar.className = 'strength-bar ' + level;
  lbl.textContent = pwd ? level.charAt(0).toUpperCase() + level.slice(1) : '';
}

// ── Password generator (in form) ─────────────────────────

$('btn-generate').addEventListener('click', () => {
  $('generator-panel').classList.toggle('hidden');
  if (!$('generator-panel').classList.contains('hidden')) refreshGenerator();
});

$('gen-length').addEventListener('input', e => {
  $('gen-length-val').textContent = e.target.value;
  state.genOptions.length = +e.target.value;
  refreshGenerator();
});

['gen-upper', 'gen-numbers', 'gen-symbols'].forEach(id => {
  $(id).addEventListener('change', () => {
    state.genOptions.upper   = $('gen-upper').checked;
    state.genOptions.numbers = $('gen-numbers').checked;
    state.genOptions.symbols = $('gen-symbols').checked;
    refreshGenerator();
  });
});

$('gen-refresh').addEventListener('click', refreshGenerator);

$('gen-copy').addEventListener('click', async () => {
  const pwd = $('gen-preview').value;
  if (pwd) await copyToClipboard(pwd, $('gen-copy'));
});

$('btn-use-generated').addEventListener('click', () => {
  $('field-password').value = $('gen-preview').value;
  updateStrengthUI($('gen-preview').value);
  $('generator-panel').classList.add('hidden');
});

function refreshGenerator() {
  const pwd = generatePassword(state.genOptions);
  $('gen-preview').value = pwd;
}

// ── Search ───────────────────────────────────────────────

$('search-input').addEventListener('input', e => {
  state.searchQuery = e.target.value;
  renderVault();
});

// ── Health Dashboard ─────────────────────────────────────

function renderHealth() {
  const creds     = state.data.credentials;
  const total     = creds.length;
  const reused    = reusedPasswords();
  const now       = Date.now();
  const staleMs   = 90 * 24 * 60 * 60 * 1000; // 90 days

  const weakCount   = creds.filter(c => checkStrength(c.password).level === 'weak').length;
  const fairCount   = creds.filter(c => checkStrength(c.password).level === 'fair').length;
  const reusedCount = creds.filter(c => reused.has(c.password)).length;
  const staleCount  = creds.filter(c => (now - (c.updatedAt || c.createdAt || now)) > staleMs).length;
  const issues      = weakCount + reusedCount + staleCount;
  const score       = total === 0 ? 100 : Math.max(0, Math.round(100 - (issues / total) * 100));

  const scoreClass = score >= 80 ? 'good' : score >= 50 ? 'fair' : 'poor';

  $('health-content').innerHTML = `
    <div class="health-score-wrap">
      <div class="health-score ${scoreClass}">
        <span class="score-num">${score}</span>
        <span class="score-label">Health Score</span>
      </div>
      <p class="health-summary">${healthSummaryText(score, issues)}</p>
    </div>
    <div class="health-grid">
      ${healthCard('Total Credentials', total, '', 'neutral')}
      ${healthCard('Weak Passwords',    weakCount,   weakCount   ? 'Fix these first' : 'All good', weakCount   ? 'danger' : 'ok')}
      ${healthCard('Fair Passwords',    fairCount,   fairCount   ? 'Consider improving' : 'All good', fairCount ? 'warn'   : 'ok')}
      ${healthCard('Reused Passwords',  reusedCount, reusedCount ? 'High risk' : 'No reuse found', reusedCount ? 'danger' : 'ok')}
      ${healthCard('Stale (90+ days)',  staleCount,  staleCount  ? 'Due for rotation' : 'All current', staleCount ? 'warn'  : 'ok')}
    </div>
    ${weakCount || reusedCount ? renderHealthList(creds, reused) : ''}
  `;
}

function healthSummaryText(score, issues) {
  if (issues === 0) return 'Your vault looks healthy. Keep it up.';
  if (score >= 80)  return `${issues} minor issue${issues > 1 ? 's' : ''} to address.`;
  if (score >= 50)  return `${issues} issues found — review the entries below.`;
  return `${issues} issues found — your vault needs attention.`;
}

function healthCard(label, value, sub, status) {
  return `
    <div class="health-card health-${status}">
      <div class="hcard-value">${value}</div>
      <div class="hcard-label">${label}</div>
      ${sub ? `<div class="hcard-sub">${sub}</div>` : ''}
    </div>`;
}

function renderHealthList(creds, reused) {
  const flagged = creds.filter(c =>
    checkStrength(c.password).level === 'weak' || reused.has(c.password)
  );
  const rows = flagged.map(c => {
    const reasons = [];
    if (checkStrength(c.password).level === 'weak') reasons.push('<span class="badge badge-weak">Weak</span>');
    if (reused.has(c.password)) reasons.push('<span class="badge badge-warn">Reused</span>');
    return `
      <div class="health-row">
        <div class="cred-favicon sm">${faviconLetter(c.service)}</div>
        <div class="health-row-info">
          <span class="health-row-name">${escHtml(c.service)}</span>
          <span class="health-row-user">${escHtml(c.username)}</span>
        </div>
        <div class="health-row-badges">${reasons.join('')}</div>
        <button class="btn-text" data-edit="${c.id}">Fix →</button>
      </div>`;
  }).join('');

  return `<div class="health-list"><div class="health-list-title">Needs Attention</div>${rows}</div>`;
}

$('health-content').addEventListener('click', e => {
  const id = e.target.dataset.edit;
  if (id) openEditForm(id);
});

// ── Settings ─────────────────────────────────────────────

function renderSettings() {
  const mins = state.data.settings?.autoLockMinutes ?? 15;
  $('setting-autolock').value = mins;
  $('pwd-change-error').classList.add('hidden');
  $('pwd-change-success').classList.add('hidden');
  $('form-change-pwd').reset();
}

$('setting-autolock').addEventListener('change', async e => {
  state.data.settings.autoLockMinutes = +e.target.value;
  resetLockTimer();
  await persist();
});

$('form-change-pwd').addEventListener('submit', async e => {
  e.preventDefault();
  const current = $('pwd-current').value;
  const next    = $('pwd-new').value;
  const confirm = $('pwd-confirm').value;

  if (next !== confirm) {
    showSettingsMsg('error', 'New passwords do not match.');
    return;
  }
  if (next.length < 8) {
    showSettingsMsg('error', 'Password must be at least 8 characters.');
    return;
  }

  try {
    // verify current password by re-deriving and trying to decrypt
    await unlockVault(current).catch(() => { throw new Error('wrong'); });
    state.key = await changeMasterPassword(state.data, next);
    showSettingsMsg('success', 'Master password changed.');
    $('form-change-pwd').reset();
  } catch {
    showSettingsMsg('error', 'Current password is incorrect.');
  }
});

function showSettingsMsg(type, msg) {
  const el = type === 'error' ? $('pwd-change-error') : $('pwd-change-success');
  const other = type === 'error' ? $('pwd-change-success') : $('pwd-change-error');
  other.classList.add('hidden');
  el.textContent = msg;
  el.classList.remove('hidden');
}

$('btn-export').addEventListener('click', exportVault);

$('btn-import').addEventListener('click', () => $('import-file').click());

$('import-file').addEventListener('change', async e => {
  const file = e.target.files[0];
  if (!file) return;
  const pwd = prompt('Enter the master password for this backup:');
  if (!pwd) return;
  try {
    const result = await importVault(file, pwd);
    state.key  = result.key;
    state.data = result.data;
    resetLockTimer();
    navigateTo('view-vault');
  } catch {
    alert('Could not import — wrong password or corrupted file.');
  }
  e.target.value = '';
});

$('btn-clear-vault').addEventListener('click', () => {
  if (!confirm('This will permanently delete all credentials. Are you sure?')) return;
  if (!confirm('Last chance — this cannot be undone.')) return;
  clearVault();
  lock();
  refreshLockScreen();
});

// ── Toggle password visibility ───────────────────────────

$('btn-toggle-pwd').addEventListener('click', () => {
  const input = $('field-password');
  const isHidden = input.type === 'password';
  input.type = isHidden ? 'text' : 'password';
  $('btn-toggle-pwd').setAttribute('aria-label', isHidden ? 'Hide password' : 'Show password');
});

// ── Clipboard helper ─────────────────────────────────────

async function copyToClipboard(text, btn) {
  await navigator.clipboard.writeText(text);
  const orig = btn.innerHTML;
  btn.innerHTML = '<span>Copied!</span>';
  setTimeout(() => { btn.innerHTML = orig; }, 1500);
}

// ── Utility ──────────────────────────────────────────────

function escHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function emptyStateHTML(title, sub, btnId, btnLabel) {
  return `
    <div class="empty-state">
      <div class="empty-icon">
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
          <rect x="3" y="11" width="18" height="11" rx="2"/>
          <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
        </svg>
      </div>
      <p class="empty-title">${title}</p>
      <p class="empty-sub">${sub}</p>
      <button id="${btnId}" class="btn-primary">${btnLabel}</button>
    </div>`;
}

// ── Boot ─────────────────────────────────────────────────

refreshLockScreen();
showView('view-lock');
