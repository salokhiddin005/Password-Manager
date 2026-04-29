#!/usr/bin/env python3
"""
Vault — Security and Shippability Audit

Static checks before a deploy:

  - PBKDF2 iteration count meets OWASP 2023 minimum (600,000 for SHA-256)
  - vercel.json declares the security headers a static site needs
  - No console.log / debugger statements left in production JS
  - No insecure http:// URLs in source (excluding localhost)
  - No obvious hardcoded secrets in tracked files
  - .gitignore covers backup and editor noise

Exit code is 0 if all checks pass. With --strict, warnings also fail.
Wire this into a pre-commit hook or your deploy script to catch regressions
before they ship.

Usage
-----
    python audit.py                  # run all checks
    python audit.py --strict         # treat warnings as failures
    python audit.py --quiet          # only print fails and the summary
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.resolve()

# OWASP 2023 minimum for PBKDF2-HMAC-SHA256.
PBKDF2_MIN = 600_000

JS_FILES   = ["app.js", "vault.js", "crypto.js", "generator.js"]
HTML_FILES = ["index.html"]

# A static-site password manager should ship at least these response headers.
REQUIRED_HEADERS = [
    "Content-Security-Policy",
    "X-Frame-Options",
    "X-Content-Type-Options",
    "Referrer-Policy",
]

# Directories that should never be scanned for secrets/issues.
SKIP_DIRS = {".git", ".claude", "__pycache__", "node_modules", "dist", "public", ".vscode", ".idea", "demo video"}


# ── Console helpers ────────────────────────────────────

if sys.platform == "win32":
    os.system("")

_USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
def _color(code, text): return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text


class Result:
    """Collects pass/warn/fail outcomes. Quiet mode hides passes and warns."""

    def __init__(self, quiet: bool = False):
        self.passed: list[str] = []
        self.warned: list[str] = []
        self.failed: list[str] = []
        self.quiet            = quiet

    def ok(self, msg: str):
        self.passed.append(msg)
        if not self.quiet:
            print(f"  {_color('32', '✓')} {msg}")

    def warn(self, msg: str):
        self.warned.append(msg)
        if not self.quiet:
            print(f"  {_color('33', '!')} {msg}")

    def fail(self, msg: str):
        self.failed.append(msg)
        print(f"  {_color('31', '✗')} {msg}")


# ── Checks ─────────────────────────────────────────────

def check_pbkdf2_iterations(r: Result):
    crypto_js = ROOT / "crypto.js"
    if not crypto_js.exists():
        r.fail("crypto.js: file missing")
        return
    src = crypto_js.read_text(encoding="utf-8")
    m   = re.search(r"PBKDF2_ITERATIONS\s*=\s*([\d_]+)", src)
    if not m:
        r.fail("crypto.js: PBKDF2_ITERATIONS constant not found")
        return
    iterations = int(m.group(1).replace("_", ""))
    if iterations < PBKDF2_MIN:
        r.warn(f"crypto.js: PBKDF2 iterations = {iterations:,} (OWASP 2023 minimum is {PBKDF2_MIN:,})")
    else:
        r.ok(f"crypto.js: PBKDF2 iterations = {iterations:,} (≥ OWASP minimum)")


def check_vercel_security_headers(r: Result):
    path = ROOT / "vercel.json"
    if not path.exists():
        r.warn("vercel.json: not found (skipping header audit)")
        return
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        r.fail(f"vercel.json: invalid JSON ({e})")
        return

    declared: list[str] = []
    for entry in config.get("headers", []):
        for h in entry.get("headers", []):
            key = h.get("key", "")
            if key:
                declared.append(key)

    missing = [h for h in REQUIRED_HEADERS if h not in declared]
    if missing:
        r.warn(f"vercel.json: missing security headers: {', '.join(missing)}")
    else:
        r.ok(f"vercel.json: all required security headers declared ({len(REQUIRED_HEADERS)})")


def check_no_console_log(r: Result):
    """Find console.* and debugger statements outside of comments."""
    found: list[str] = []
    pat_console  = re.compile(r"\bconsole\.(log|debug|info|warn|error|trace)\s*\(")
    pat_debugger = re.compile(r"\bdebugger\b")
    for name in JS_FILES:
        path = ROOT / name
        if not path.exists():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.lstrip()
            if stripped.startswith("//") or stripped.startswith("*"):
                continue
            if pat_console.search(line):
                found.append(f"{name}:{i}")
            if pat_debugger.search(line):
                found.append(f"{name}:{i} (debugger)")
    if found:
        sample = ", ".join(found[:5])
        suffix = f" (+{len(found) - 5} more)" if len(found) > 5 else ""
        r.warn(f"console/debugger statements: {sample}{suffix}")
    else:
        r.ok("no console.* or debugger statements in production JS")


def check_no_insecure_urls(r: Result):
    """Flag http:// URLs in source. Localhost is allowed."""
    found: list[str] = []
    for name in JS_FILES + HTML_FILES:
        path = ROOT / name
        if not path.exists():
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for match in re.finditer(r'http://[^\s"\'<>)]+', line):
                url = match.group(0)
                if "localhost" in url or "127.0.0.1" in url:
                    continue
                found.append(f"{name}:{i}  {url}")
    if found:
        r.fail(f"insecure http:// URLs: {found[:3]}")
    else:
        r.ok("no insecure http:// URLs (excluding localhost)")


def check_no_secrets(r: Result):
    """Pattern-match for things that look like leaked credentials."""
    patterns = [
        (re.compile(r'sk_live_[A-Za-z0-9]{20,}'),                 "Stripe live secret key"),
        (re.compile(r'sk_test_[A-Za-z0-9]{20,}'),                 "Stripe test secret key"),
        (re.compile(r'\bghp_[A-Za-z0-9]{36}\b'),                  "GitHub personal access token"),
        (re.compile(r'\bgithub_pat_[A-Za-z0-9_]{82}\b'),          "GitHub fine-grained PAT"),
        (re.compile(r'\bAKIA[0-9A-Z]{16}\b'),                     "AWS access key ID"),
        (re.compile(r'\bAIza[0-9A-Za-z_-]{35}\b'),                "Google API key"),
        (re.compile(r'-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----'), "PEM private key"),
        (re.compile(r'xox[baprs]-[A-Za-z0-9-]{10,}'),             "Slack token"),
    ]
    found: list[str] = []
    scan_exts = {".js", ".json", ".html", ".css", ".md", ".txt", ".env", ".yml", ".yaml", ".py"}

    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in scan_exts:
            continue
        # Skip ourselves — these regexes obviously match in audit.py.
        if path.name == "audit.py":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for pat, label in patterns:
            if pat.search(text):
                rel = path.relative_to(ROOT)
                found.append(f"{rel} ({label})")

    if found:
        r.fail(f"possible secrets detected: {', '.join(found)}")
    else:
        r.ok("no obvious secret patterns in tracked files")


def check_gitignore(r: Result):
    path = ROOT / ".gitignore"
    if not path.exists():
        r.warn(".gitignore: missing")
        return
    content = path.read_text(encoding="utf-8")
    expected = [".env", "dist", "__pycache__"]
    missing  = [p for p in expected if p not in content]
    if missing:
        r.warn(f".gitignore: consider adding: {', '.join(missing)}")
    else:
        r.ok(".gitignore: covers common noise")


# ── Main ───────────────────────────────────────────────

CHECKS = [
    ("PBKDF2 iteration count",     check_pbkdf2_iterations),
    ("vercel security headers",    check_vercel_security_headers),
    ("console.log / debugger",     check_no_console_log),
    ("insecure http:// URLs",      check_no_insecure_urls),
    ("hardcoded secrets",          check_no_secrets),
    (".gitignore coverage",        check_gitignore),
]


def main():
    parser = argparse.ArgumentParser(description="Audit Vault for security and shippability")
    parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    parser.add_argument("--quiet",  action="store_true", help="only print failures and the summary")
    args = parser.parse_args()

    print()
    print(_color("1;36", "  Vault security audit"))
    print()

    r = Result(quiet=args.quiet)
    for _, fn in CHECKS:
        fn(r)

    print()
    print(f"  passed:   {len(r.passed)}")
    print(f"  warned:   {len(r.warned)}")
    print(f"  failed:   {len(r.failed)}")
    print()

    if r.failed:
        print(_color("31", "  audit failed."))
        sys.exit(1)
    if args.strict and r.warned:
        print(_color("33", "  audit failed (--strict: warnings treated as failures)."))
        sys.exit(1)
    print(_color("32", "  audit passed."))
    sys.exit(0)


if __name__ == "__main__":
    main()
