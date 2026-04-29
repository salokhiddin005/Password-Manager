#!/usr/bin/env python3
"""
Vault — Backup File Inspector

Read a vault backup JSON (the file produced by Settings → Export) and report
on its structure WITHOUT decrypting. Useful for:

  - Confirming a backup file is well-formed before you trust it
  - Estimating roughly how many credentials it contains
  - Debugging "is this file corrupted, or am I typing the wrong password?"

The script never asks for the master password and never attempts to decrypt.
It only inspects the encrypted blob's shape — plaintext credentials cannot
be recovered with this tool. That's by design: a debugging utility for a
password manager must not become a decryption oracle.

Usage
-----
    python vault_inspect.py vault-backup-2026-04-29.json
    python vault_inspect.py path/to/backup.json --json   # machine-readable output
"""

import argparse
import base64
import binascii
import json
import os
import sys
from pathlib import Path

# Sizes baked into crypto.js. Mismatches usually mean a different vault
# implementation produced the file.
EXPECTED_SALT_BYTES = 16
EXPECTED_IV_BYTES   = 12
GCM_TAG_BYTES       = 16   # AES-GCM appends a 128-bit auth tag to ciphertext

# Rough JSON size per credential — used only for "estimated entries".
# Empirically: a typical credential serializes to 150–300 bytes including tags
# and notes. We give a range, not a number.
EST_BYTES_PER_CRED_LO = 150
EST_BYTES_PER_CRED_HI = 300


# ── Console helpers ────────────────────────────────────

if sys.platform == "win32":
    os.system("")

_USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
def _color(code, text): return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text


def fmt_size(n: int) -> str:
    if n < 1024:        return f"{n} B"
    if n < 1024 * 1024: return f"{n / 1024:.2f} KB"
    return f"{n / 1024 / 1024:.2f} MB"


# ── Inspection ─────────────────────────────────────────

def inspect(path: Path) -> dict:
    """Return a dict describing the backup, or raise ValueError on malformed input."""
    if not path.exists():
        raise ValueError(f"file not found: {path}")

    file_bytes = path.stat().st_size

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"not valid JSON: {e}")

    expected_keys = {"salt", "blob"}
    actual_keys   = set(data.keys())
    missing       = expected_keys - actual_keys
    if missing:
        raise ValueError(
            f"missing required keys: {', '.join(sorted(missing))} "
            f"(a valid Vault backup has {{salt, blob}})"
        )

    # Salt
    try:
        salt_bytes = base64.b64decode(data["salt"], validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError(f"salt is not valid base64: {e}")

    blob = data["blob"]
    if not isinstance(blob, dict) or "iv" not in blob or "data" not in blob:
        raise ValueError("blob is malformed (expected {iv, data})")

    try:
        iv_bytes = base64.b64decode(blob["iv"], validate=True)
        ct_bytes = base64.b64decode(blob["data"], validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError(f"blob fields are not valid base64: {e}")

    # Plaintext length is ciphertext minus the GCM auth tag.
    plaintext_len = max(0, len(ct_bytes) - GCM_TAG_BYTES)
    est_low       = plaintext_len // EST_BYTES_PER_CRED_HI
    est_high      = plaintext_len // EST_BYTES_PER_CRED_LO

    warnings: list[str] = []
    if len(salt_bytes) != EXPECTED_SALT_BYTES:
        warnings.append(f"salt is {len(salt_bytes)} bytes (Vault uses {EXPECTED_SALT_BYTES})")
    if len(iv_bytes) != EXPECTED_IV_BYTES:
        warnings.append(f"IV is {len(iv_bytes)} bytes (AES-GCM standard is {EXPECTED_IV_BYTES})")

    return {
        "path":               str(path),
        "file_bytes":         file_bytes,
        "salt_bytes":         len(salt_bytes),
        "iv_bytes":           len(iv_bytes),
        "ciphertext_bytes":   len(ct_bytes),
        "plaintext_estimate": plaintext_len,
        "estimated_entries":  [est_low, est_high],
        "warnings":           warnings,
        "valid":              True,
    }


# ── Output ─────────────────────────────────────────────

def print_human(report: dict) -> None:
    print()
    print(_color("1;36", "  Vault backup inspector"))
    print()
    print(f"  file:               {report['path']}")
    print(f"  file size:          {fmt_size(report['file_bytes'])}")
    print()
    print(f"  shape:              {_color('32', 'valid Vault backup')}")
    print(f"  salt:               {report['salt_bytes']} bytes")
    print(f"  iv:                 {report['iv_bytes']} bytes (AES-GCM)")
    print(f"  ciphertext:         {fmt_size(report['ciphertext_bytes'])}")
    low, high = report["estimated_entries"]
    print(f"  estimated entries:  {low}–{high}  (approximate)")

    if report["warnings"]:
        print()
        print(_color("33", "  warnings:"))
        for w in report["warnings"]:
            print(f"    ! {w}")

    print()
    print(_color("90", "  to verify decryptability, restore the backup in the app."))
    print()


# ── Entrypoint ─────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Inspect a Vault backup file (no decryption)")
    parser.add_argument("file",         help="path to vault-backup-*.json")
    parser.add_argument("--json",       action="store_true", help="machine-readable JSON output")
    args = parser.parse_args()

    path = Path(args.file)
    try:
        report = inspect(path)
    except ValueError as e:
        if args.json:
            print(json.dumps({"valid": False, "error": str(e), "path": str(path)}, indent=2))
        else:
            print(_color("31", f"  ✗ {e}"), file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_human(report)


if __name__ == "__main__":
    main()
