#!/usr/bin/env python3
"""Build the «Статьи (Articles)» library: libs/articles/<CATEGORY>/<stem>.html.zip.

An article is a Markdown file scripts/articles/<name>/<stem>.md with a small front
matter block (title, subtitle, author, date, lang, category, ...). Each one becomes
a self-contained HTML page (inline CSS, inline SVG figures, MathML formulas, optional
inline script), zipped like every other GOL book. The GOL reader shows .html books
in a sandboxed frame (see renderHtmlArticle in main.js).

Figures: a block
    <!-- FIG:key -->
    ...plain-text fallback, kept so the .md reads on its own...
    <!-- /FIG -->
is replaced by scripts/articles/<name>/figs/<lang>/<key>.html. If <name>/<key>.js
exists for a figure (e.g. the interactive Diffie-Hellman demo), it is inlined once
at the end of the page.

Markdown -> HTML is done by pandoc (formulas in $$...$$ become MathML).

Usage: python3 scripts/articles/build.py [name ...]     (default: every article)
Then:  .venv/bin/python scripts/build_catalog.py
"""
import html
import re
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "libs" / "articles"
FIG_RE = re.compile(r"<!-- FIG:(\w+) -->.*?<!-- /FIG -->", re.S)
SCRIPT_FOR_FIG = {"dh": "dh_demo.js"}


def front_matter(text: str):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise SystemExit("missing front matter")
    meta = {}
    for line in m.group(1).splitlines():
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip().strip('"')
    return meta, text[m.end():]


def pandoc(markdown: str) -> str:
    return subprocess.run(
        ["pandoc", "-f", "markdown-auto_identifiers", "-t", "html5", "--mathml", "--no-highlight", "--wrap=none"],
        input=markdown, capture_output=True, text=True, check=True).stdout


def number_headings(body: str):
    """h2 -> id section-N (h3 -> section-N-M); returns body and the h2 list for the TOC."""
    toc, n2, n3 = [], 0, 0

    def repl(m):
        nonlocal n2, n3
        level, inner = m.group(1), m.group(2)
        if level == "2":
            n2, n3 = n2 + 1, 0
            ident = f"section-{n2}"
            toc.append((ident, inner, ""))
        else:
            n3 += 1
            ident = f"section-{n2}-{n3}"
            toc.append((ident, inner, "sub"))
        return f'<h{level} id="{ident}">{inner}</h{level}>'

    return re.sub(r"<h([23])>(.*?)</h\1>", repl, body), toc


def build(md_path: Path):
    meta, text = front_matter(md_path.read_text(encoding="utf-8"))
    lang = meta["lang"]
    art_dir = md_path.parent
    figs = []

    def fig(m):
        figs.append(m.group(1))
        return f"\n\nGOLFIG:{m.group(1)}\n\n"

    body = pandoc(FIG_RE.sub(fig, text))
    for key in figs:
        snippet = (art_dir / "figs" / lang / f"{key}.html").read_text(encoding="utf-8").strip()
        body = body.replace(f"<p>GOLFIG:{key}</p>", snippet)
    assert "GOLFIG:" not in body, md_path
    body = re.sub(r"<table>", '<div class="table-scroll"><table>', body)
    body = body.replace("</table>", "</table></div>")
    # A paragraph holding only display math -> a centred formula box.
    # (pandoc 3.1 writes <p><math display="block">; newer versions wrap it in a span.)
    body = re.sub(r'<p>(?:<span class="math display">)?(<math display="block".*?</math>)(?:</span>)?</p>',
                  r'<div class="formula">\1</div>', body, flags=re.S)
    body, toc = number_headings(body)
    nav = (f'<nav aria-label="{html.escape(meta["toc_title"])}"><strong>{html.escape(meta["toc_title"])}</strong>'
           + "".join(f'<a href="#{i}"{f' class="{c}"' if c else ""}>{t}</a>' for i, t, c in toc) + "</nav>")
    body = body.replace('<h2 id="section-1">', nav + '<h2 id="section-1">', 1)

    css = (HERE / "article.css").read_text(encoding="utf-8")
    defs = (HERE / "svg_defs.html").read_text(encoding="utf-8").strip()
    scripts = "".join(
        "<script>" + (art_dir / SCRIPT_FOR_FIG[k]).read_text(encoding="utf-8").strip() + "</script>"
        for k in figs if k in SCRIPT_FOR_FIG)
    e = html.escape
    page = f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="author" content="{e(meta['author'])}"><title>{e(meta['title'])}</title><style>
{css}</style></head><body>{defs}<main id="top"><h1>{e(meta['title'])}</h1>
<p><strong>{e(meta['subtitle'])}</strong><br/>
{e(meta['author'])} · {e(meta['date'])}</p>
{body}</main><footer><a href="#top">{e(meta['top_link'])}</a> · {e(meta['footer'])}</footer>{scripts}</body></html>
"""
    out_dir = OUT / meta["category"]
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = md_path.stem
    dest = out_dir / f"{stem}.html.zip"
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr(f"{stem}.html", page)
    print(f"{dest.relative_to(ROOT)}  ({len(page) // 1024} KB html, {len(figs)} figures)")


def main():
    names = sys.argv[1:] or sorted(p.name for p in HERE.iterdir() if p.is_dir() and not p.name.startswith(("_", ".")))
    for name in names:
        for md in sorted((HERE / name).glob("*.md")):
            build(md)


if __name__ == "__main__":
    main()
