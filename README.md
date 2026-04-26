# Vault — Team Password Manager

A secure, browser-based password manager for small teams. All credentials are encrypted in the browser using AES-256-GCM — the master password never leaves your device.

---

## Features

- AES-256-GCM encryption with PBKDF2 key derivation (200,000 iterations)
- Master password lock screen with auto-lock on inactivity and tab switch
- Add, edit, and delete credentials with tags, notes, and URL
- Built-in password generator — configurable length, uppercase, numbers, symbols
- Live password strength indicator (Weak / Fair / Strong)
- Reused password detection across all entries
- Tag-based filtering and full-text search
- Password Health Dashboard — overall vault score, weak/reused/stale breakdown
- Encrypted vault export and import for backup
- Change master password without losing data
- Responsive — works on desktop and tablet

---

## Run Locally

**Requires Python 3** (no install, no build step).

```bash
cd path/to/vault
python -m http.server 3000
```

Open `http://localhost:3000` in your browser.

> The app uses ES modules so it must be served over HTTP, not opened as a file.

---

## Deploy to Vercel

1. Push this folder to a GitHub repository
2. Go to [vercel.com](https://vercel.com) and import the repo
3. No build settings needed — Vercel serves it as a static site
4. Click Deploy

The app is entirely static — no server, no database.

---

## First Use

1. Open the app — you'll see the lock screen
2. Enter a master password to create your vault (choose carefully — it cannot be recovered)
3. Add credentials using the **+ Add** button
4. Use the **Health** tab to monitor password security across your vault
5. Export a backup regularly from **Settings → Export**

---

## Tech Stack

| Concern        | Choice                               |
| -------------- | ------------------------------------ |
| Encryption     | Web Crypto API — AES-256-GCM         |
| Key derivation | PBKDF2, 200,000 iterations, SHA-256  |
| Storage        | localStorage (encrypted blob)        |
| Frontend       | HTML + CSS + Vanilla JS (ES modules) |
| Deployment     | Vercel (static)                      |

---

## File Structure

```
vault/
├── index.html      — all views (lock, vault, form, health, settings)
├── style.css       — all styles
├── app.js          — UI logic, routing, state
├── crypto.js       — encryption / decryption
├── vault.js        — storage layer
└── generator.js    — password generator and strength checker
```

---

## Security Notes

- The master password is never stored — only used to derive the encryption key via PBKDF2
- Every save generates a fresh random IV — no two encrypted blobs are identical
- Wrong password = AES-GCM authentication tag failure — no data is exposed
- All credential data lives in an encrypted blob in localStorage — nothing is sent anywhere
