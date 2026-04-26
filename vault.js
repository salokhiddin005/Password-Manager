import { generateSalt, deriveKey, encrypt, decrypt } from './crypto.js';

const STORAGE_KEY = 'vault_v1';

// ── Helpers ──────────────────────────────────────────────

function load() {
  const raw = localStorage.getItem(STORAGE_KEY);
  return raw ? JSON.parse(raw) : null;
}

function save(obj) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(obj));
}

function saltBytes(stored) {
  return Uint8Array.from(atob(stored.salt), c => c.charCodeAt(0));
}

function saltToB64(salt) {
  return btoa(Array.from(salt, b => String.fromCharCode(b)).join(''));
}

// ── Public API ───────────────────────────────────────────

export function hasVault() {
  return load() !== null;
}

export async function initVault(password) {
  const salt      = generateSalt();
  const key       = await deriveKey(password, salt);
  const emptyData = { credentials: [], settings: { autoLockMinutes: 15 } };
  const blob      = await encrypt(emptyData, key);
  save({ salt: saltToB64(salt), blob });
  return { key, data: emptyData };
}

export async function unlockVault(password) {
  const stored = load();
  if (!stored) throw new Error('No vault found');
  const salt = saltBytes(stored);
  const key  = await deriveKey(password, salt);
  // throws if wrong password (GCM auth tag fails)
  const data = await decrypt(stored.blob, key);
  return { key, data };
}

export async function saveVault(data, key) {
  const stored = load();
  const blob   = await encrypt(data, key);
  save({ salt: stored.salt, blob });
}

export function exportVault() {
  const stored = load();
  if (!stored) return;
  const json = JSON.stringify(stored, null, 2);
  const url  = URL.createObjectURL(new Blob([json], { type: 'application/json' }));
  const a    = Object.assign(document.createElement('a'), {
    href:     url,
    download: `vault-backup-${new Date().toISOString().slice(0, 10)}.json`
  });
  a.click();
  URL.revokeObjectURL(url);
}

export async function importVault(file, password) {
  const text   = await file.text();
  const stored = JSON.parse(text);
  const salt   = saltBytes(stored);
  const key    = await deriveKey(password, salt);
  const data   = await decrypt(stored.blob, key);
  localStorage.setItem(STORAGE_KEY, text);
  return { key, data };
}

export async function changeMasterPassword(data, newPassword) {
  const newSalt = generateSalt();
  const newKey  = await deriveKey(newPassword, newSalt);
  const blob    = await encrypt(data, newKey);
  save({ salt: saltToB64(newSalt), blob });
  return newKey;
}

export function clearVault() {
  localStorage.removeItem(STORAGE_KEY);
}
