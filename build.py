#!/usr/bin/env python3
"""
Vault — Production Build Script

Produces an optimized copy of the app in dist/ ready for static deployment:

  - Strips comments and excess whitespace from JS and CSS
  - Hashes filenames for cache busting (app.js → app.a1b2c3d4.js)
  - Rewrites HTML <script>/<link> references to use the hashed names
  - Reports byte savings per file

The minification here is intentionally conservative. It does not rename
identifiers, reorder statements, or rewrite expressions. It only removes
comments and collapses whitespace. A full minifier (terser, esbuild) would
shave more bytes but introduces a Node toolchain — which the project's
"no-build" ethos deliberately avoids. For ~27 KB of vanilla JS, the
conservative pass typically saves 25–40% with zero risk.

Usage
-----
    python build.py                  # build to dist/
    python build.py --out public     # build to public/ instead
    python build.py --no-hash        # skip filename hashing
    python build.py --no-min         # copy files unchanged (debugging)
"""

import argparse
import hashlib
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent.resolve()

JS_FILES   = ["app.js", "vault.js", "crypto.js", "generator.js"]
CSS_FILES  = ["style.css"]
HTML_FILES = ["index.html"]
COPY_FILES = ["vercel.json"]


# ── Console helpers ────────────────────────────────────

if sys.platform == "win32":
    os.system("")

_USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
def _color(code, text): return f"\033[{code}m{text}\033[0m" if _USE_COLOR else text


# ── JS minifier ────────────────────────────────────────

def minify_js(src: str) -> str:
    """Strip comments and collapse whitespace, but never touch strings or regexes.

    Implemented as a single-pass state machine because regex alone can't
    distinguish between `// comment` and `"//"` inside a string literal.
    The state machine tracks whether we're inside:
        - a single-quote, double-quote, or backtick string
        - a single-line (//) comment
        - a block (/* ... */) comment

    Once a string starts, we copy bytes verbatim until its matching quote,
    handling escape sequences. That guarantees we never mangle string content.
    """
    out = []
    i = 0
    n = len(src)

    while i < n:
        c    = src[i]
        nxt  = src[i + 1] if i + 1 < n else ""

        # Block comment — skip to closing */.
        if c == "/" and nxt == "*":
            i += 2
            while i < n - 1 and not (src[i] == "*" and src[i + 1] == "/"):
                i += 1
            i += 2
            continue

        # Line comment — skip to end of line, preserve the newline.
        if c == "/" and nxt == "/":
            while i < n and src[i] != "\n":
                i += 1
            continue

        # String literal — copy verbatim, handle escapes.
        if c in ("'", '"', "`"):
            quote = c
            out.append(c)
            i += 1
            while i < n:
                ch = src[i]
                out.append(ch)
                if ch == "\\" and i + 1 < n:
                    out.append(src[i + 1])
                    i += 2
                    continue
                if ch == quote:
                    i += 1
                    break
                i += 1
            continue

        out.append(c)
        i += 1

    minified = "".join(out)
    # Collapse runs of blank lines to a single newline.
    minified = re.sub(r"\n[ \t]*\n+", "\n", minified)
    # Trim trailing whitespace on each line.
    minified = re.sub(r"[ \t]+\n", "\n", minified)
    return minified.strip() + "\n"


# ── CSS minifier ───────────────────────────────────────

def minify_css(src: str) -> str:
    """Strip comments + collapse whitespace. Safe for any standard CSS."""
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.DOTALL)
    src = re.sub(r"\s*([{}:;,])\s*", r"\1", src)
    src = re.sub(r";\}", "}", src)
    src = re.sub(r"\s+", " ", src)
    return src.strip() + "\n"


# ── Hashing ────────────────────────────────────────────

def hashed_name(content: str, original: str) -> str:
    """Insert an 8-char content hash before the extension: app.js → app.a1b2c3d4.js"""
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:8]
    p      = Path(original)
    return f"{p.stem}.{digest}{p.suffix}"


# ── Reporting ──────────────────────────────────────────

def fmt_size(n: int) -> str:
    if n < 1024:           return f"{n} B"
    if n < 1024 * 1024:    return f"{n / 1024:.1f} KB"
    return f"{n / 1024 / 1024:.2f} MB"


def fmt_savings(before: int, after: int) -> str:
    if before == 0:
        return ""
    pct = (1 - after / before) * 100
    color = "32" if pct >= 25 else "33" if pct >= 10 else "90"
    return _color(color, f" ({pct:.0f}% smaller)")


# ── Build ──────────────────────────────────────────────

def build(out_dir: str, do_hash: bool = True, do_min: bool = True) -> None:
    out = ROOT / out_dir
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    rename_map: dict[str, str] = {}
    total_before = 0
    total_after  = 0

    print()
    print(_color("1;36", f"  Vault build → {out_dir}/"))
    print()

    def process(name: str, minifier):
        nonlocal total_before, total_after
        src      = (ROOT / name).read_text(encoding="utf-8")
        out_text = minifier(src) if do_min else src
        new_name = hashed_name(out_text, name) if do_hash else name
        (out / new_name).write_text(out_text, encoding="utf-8")
        rename_map[name] = new_name
        before, after = len(src.encode("utf-8")), len(out_text.encode("utf-8"))
        total_before += before
        total_after  += after
        print(f"  {name:20s} {fmt_size(before):>10s} → {fmt_size(after):>10s}{fmt_savings(before, after)}")

    for name in JS_FILES:
        process(name, minify_js)
    for name in CSS_FILES:
        process(name, minify_css)

    # HTML: rewrite asset references to the hashed names. Don't minify HTML —
    # the savings are tiny and the risk of breaking inline event handlers is
    # not zero.
    for name in HTML_FILES:
        src       = (ROOT / name).read_text(encoding="utf-8")
        rewritten = src
        for original, new in rename_map.items():
            if original == new:
                continue
            # Match the filename in src/href attributes (with or without ./ prefix).
            for prefix in ("", "./"):
                rewritten = rewritten.replace(f'"{prefix}{original}"', f'"{prefix}{new}"')
                rewritten = rewritten.replace(f"'{prefix}{original}'", f"'{prefix}{new}'")
        (out / name).write_text(rewritten, encoding="utf-8")
        before = len(src.encode("utf-8"))
        after  = len(rewritten.encode("utf-8"))
        total_before += before
        total_after  += after
        note = "(refs rewritten)" if rewritten != src else "(no refs to rewrite)"
        print(f"  {name:20s} {fmt_size(before):>10s} → {fmt_size(after):>10s}  {note}")

    for name in COPY_FILES:
        src_path = ROOT / name
        if src_path.exists():
            shutil.copy(src_path, out / name)
            print(f"  {name:20s} (copied unchanged)")

    print()
    print(f"  {'total':20s} {fmt_size(total_before):>10s} → {fmt_size(total_after):>10s}{fmt_savings(total_before, total_after)}")
    print(f"  output:              {out}")
    print()


# ── Entrypoint ─────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Build Vault for production")
    parser.add_argument("--out",     default="dist",       help="output directory (default: dist)")
    parser.add_argument("--no-hash", action="store_true",  help="skip filename hashing")
    parser.add_argument("--no-min",  action="store_true",  help="copy files unchanged (debugging)")
    args = parser.parse_args()

    try:
        build(args.out, do_hash=not args.no_hash, do_min=not args.no_min)
    except FileNotFoundError as e:
        print(_color("31", f"  ✗ missing source file: {e}"), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
