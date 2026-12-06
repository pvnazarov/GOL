#!/usr/bin/env python3
"""Generate the static catalogue/tree JSON that the GOL webapp loads at startup.

Reads libs/meta.zip (catalog.tsv + categories.tsv) for rich book metadata, and
independently walks the libs/ filesystem for the raw folder/file structure
(so the Files view stays correct even if the catalogue is stale or missing
entries). Libraries are discovered automatically -- adding a new top-level
folder under libs/ with .zip books in it is enough, no code change needed.

Books that catalog.tsv doesn't know but that hold a FictionBook (.fb2) file get
their author and title from the FB2's own <title-info>, so new FB2 sets need no
catalogue edits either.

scripts/catalog_fixes.json corrects wrong catalogue records
({"<library>/<category>/<file>": {"a": author, "t": title}}), e.g. a letter
catalogued under its subject instead of its writer.

scripts/book_order.json can give a category a hand-picked reading order
({"<library>/<category>": [filename, ...]}); listed books get an "o" (order)
field and are shown first, in that order, before any unlisted ones.

scripts/category_order.json can give a library a hand-picked folder order
({"<library>": [category, ...]}); it lands in libraries.json as "categoryOrder",
and the webapp lists those folders first, in that order, then the rest A-Z.

Usage:
    .venv/bin/python scripts/build_catalog.py [libs_dir]

Output (written to <libs_dir>/data/):
    catalog.json     one record per book known to catalog.tsv AND present on disk
    categories.json  category code -> display name (meta.zip, plus scripts/category_labels.json)
    tree.json        library -> category -> [{n: filename, s: size_bytes}], from disk
    libraries.json   library id -> label + counts, from disk, in library_labels.json order;
                     plus an optional note (library_notes.json) shown under its lists
                     (a "library/CATEGORY" key: a note for that folder only)
                     and folder order (category_order.json)
    summaries/<library>/<category>.json  book filename -> summary, from summaries/
                     (claude-haiku, then GigaChat Q4_K_M; SUMMARY_SKIP_BOOKS left out)
"""
import argparse
import html
import io
import json
import re
import shutil
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

SKIP_DIRS = {"assets", "data"}  # app code / generated output, not library folders
FB2_NS = "{http://www.gribuser.ru/xml/fictionbook/2.0}"


def load_meta(libs_dir: Path):
    meta_path = libs_dir / "meta.zip"
    if not meta_path.is_file():
        sys.exit(f"meta.zip not found at {meta_path}")
    with zipfile.ZipFile(meta_path) as zf:
        catalog_name = next(n for n in zf.namelist() if n.lower().endswith("catalog.tsv"))
        categories_name = next(n for n in zf.namelist() if n.lower().endswith("categories.tsv"))
        catalog_text = zf.read(catalog_name).decode("utf-8")
        categories_text = zf.read(categories_name).decode("utf-8")
    return catalog_text, categories_text


def parse_categories(text: str):
    names = {}
    for line in text.splitlines():
        line = line.rstrip("\r\n")
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0]:
            names[parts[0]] = parts[1]
    return names


def split_tsv_row(line: str, n_fields: int):
    parts = line.split("\t")
    if len(parts) == n_fields:
        return parts
    if len(parts) > n_fields:
        # a stray tab inside the last free-text field (TITLE) -- rejoin the tail
        return parts[:n_fields - 1] + ["\t".join(parts[n_fields - 1:])]
    return parts + [""] * (n_fields - len(parts))  # missing trailing fields


def parse_catalog(text: str):
    lines = [l.rstrip("\r\n") for l in text.splitlines() if l.strip()]
    if not lines:
        return []
    header = lines[0].split("\t")
    n = len(header)
    idx = {name: i for i, name in enumerate(header)}
    rows = []
    for line in lines[1:]:
        fields = split_tsv_row(line, n)
        rows.append({
            "path": fields[idx["FILEPATH"]].strip().replace("\\", "/"),
            "category": fields[idx["CATEGORY"]].strip(),
            "author": fields[idx["AUTHOR"]].strip(),
            "title": fields[idx["TITLE"]].strip(),
            "size_kb": fields[idx["SIZE_KB"]].strip(),
        })
    return rows


def scan_disk(libs_dir: Path):
    """Ground-truth walk of libs/<library>/<category>/*.zip, independent of catalog.tsv."""
    tree = {}
    for library_dir in sorted(libs_dir.iterdir()):
        if not library_dir.is_dir() or library_dir.name in SKIP_DIRS or library_dir.name.startswith("."):
            continue
        categories = {}
        for category_dir in sorted(library_dir.iterdir()):
            if not category_dir.is_dir():
                continue
            files = []
            for zip_path in sorted(category_dir.glob("*.zip")):
                files.append({"n": zip_path.name, "s": zip_path.stat().st_size})
            if files:
                categories[category_dir.name] = files
        if categories:
            tree[library_dir.name] = categories
    return tree


def read_fb2_meta(zip_path: Path):
    """Return {author, title, size_kb} from the .fb2 inside a zip, or None.

    Author names are written "Last First Middle" to match catalog.tsv. Size is
    the book's body text, not the XML markup or embedded images, so it is
    comparable with the plain .txt books.
    """
    try:
        with zipfile.ZipFile(zip_path) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".fb2")]
            if not names:
                pages = [n for n in zf.namelist() if n.lower().endswith((".html", ".htm"))]
                return read_html_meta(zf.read(pages[0]).decode("utf-8")) if pages else None
            data = zf.read(names[0])
        if not data:
            return None
        root = ET.fromstring(data)
    except (zipfile.BadZipFile, ET.ParseError, OSError):
        return None

    info = root.find(f"{FB2_NS}description/{FB2_NS}title-info")
    if info is None:
        return None
    authors = []
    for author in info.findall(f"{FB2_NS}author"):
        parts = [(author.findtext(f"{FB2_NS}{k}") or "").strip()
                 for k in ("last-name", "first-name", "middle-name")]
        name = " ".join(p for p in parts if p) or (author.findtext(f"{FB2_NS}nickname") or "").strip()
        if name:
            authors.append(name)
    text_bytes = sum(len("".join(body.itertext()).encode("utf-8"))
                     for body in root.findall(f"{FB2_NS}body"))
    return {
        "author": ", ".join(authors),
        "title": " ".join((info.findtext(f"{FB2_NS}book-title") or "").split()),
        "size_kb": round(text_bytes / 1024),
    }


def read_html_meta(page: str):
    """{author, title, size_kb} of a self-contained HTML article (libs/articles,
    see scripts/articles/build.py): <title>, <meta name="author">, and the size
    of the visible text of <main> (no CSS, scripts or SVG markup)."""
    def find(pattern):
        m = re.search(pattern, page, re.S | re.I)
        return html.unescape(m.group(1)).strip() if m else ""
    main_part = find(r"<main[^>]*>(.*)</main>") or page
    text = re.sub(r"<(script|style|svg|math)\b.*?</\1>", " ", main_part, flags=re.S | re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return {
        "author": find(r'<meta name="author" content="([^"]*)"'),
        "title": " ".join(find(r"<title>(.*?)</title>").split()),
        "size_kb": round(len(" ".join(text.split()).encode("utf-8")) / 1024),
    }


def build_catalog_json(catalog_rows, tree, libs_dir: Path):
    on_disk = set()
    for library, categories in tree.items():
        for category, files in categories.items():
            for f in files:
                on_disk.add(f"{library}/{category}/{f['n']}")

    entries = []
    seen_paths = set()
    missing_on_disk = 0
    for row in catalog_rows:
        path = row["path"]
        if not path or path in seen_paths:
            continue
        seen_paths.add(path)
        if path not in on_disk:
            missing_on_disk += 1
            continue
        parts = path.split("/")
        library = parts[0] if parts else ""
        try:
            size_kb = int(row["size_kb"]) if row["size_kb"] else None
        except ValueError:
            size_kb = None
        entries.append({
            "p": path,
            "l": library,
            "c": row["category"],
            "a": row["author"],
            "t": row["title"] or parts[-1].rsplit(".", 1)[0],
            "s": size_kb,
        })

    # Books catalog.tsv doesn't know: FB2 files describe themselves.
    from_fb2 = 0
    for path in sorted(on_disk - seen_paths):
        meta = read_fb2_meta(libs_dir / path)
        if not meta:
            continue
        library, category, filename = path.split("/")
        entries.append({
            "p": path,
            "l": library,
            "c": category,
            "a": meta["author"],
            "t": meta["title"] or filename.split(".", 1)[0],
            "s": meta["size_kb"],
        })
        seen_paths.add(path)
        from_fb2 += 1

    not_in_catalog = len(on_disk - seen_paths)
    return entries, missing_on_disk, not_in_catalog, from_fb2


def apply_catalog_fixes(entries, fixes):
    """Overwrite author/title of catalogue entries listed in catalog_fixes.json."""
    by_path = {e["p"]: e for e in entries}
    for path, fix in fixes.items():
        entry = by_path.get(path)
        if not entry:
            print(f"  warning: catalog_fixes.json lists {path}, which is not catalogued")
            continue
        entry.update({k: v for k, v in fix.items() if k in ("a", "t")})


def apply_book_order(entries, order):
    """Set "o" on catalogue entries listed in book_order.json; warn on stale names."""
    by_path = {e["p"]: e for e in entries}
    for folder, filenames in order.items():
        for position, filename in enumerate(filenames):
            entry = by_path.get(f"{folder}/{filename}")
            if entry:
                entry["o"] = position
            else:
                print(f"  warning: book_order.json lists {folder}/{filename}, which is not catalogued")


# Book summaries for the site: one file per folder, libs/data/summaries/<library>/<category>.json
# = {book filename: summary}, loaded when that folder or book opens. The first
# source that has a book wins. Books whose summaries describe sex involving
# minors are never shown (see TODO.md, "Content review"); their summaries are
# also kept out of git (.gitignore).
SUMMARY_SOURCES = ["claude-haiku", "hf.co-ai-sage-GigaChat3.1-10B-A1.8B-GGUF-Q4_K_M"]
SUMMARY_SKIP_BOOKS = {
    "eng1996/EROTIC/" + n + ".zip" for n in ("johns", "misty", "platon", "fdt", "accting")
} | {
    "rus1996/EROTIC/" + n + ".zip" for n in ("deflorat", "pansion", "plem", "inna", "montel", "10letter", "lesson", "betti")
} | {
    "rus2004/EROTIC/" + n + ".zip" for n in ("10letter", "lesson")
}


def write_summaries(tree, summaries_dir, out_dir):
    if out_dir.exists():
        shutil.rmtree(out_dir)
    n_books = n_files = 0
    for library_id, categories in tree.items():
        for code, files in categories.items():
            found = {}
            for f in files:
                name = f["n"]
                if f"{library_id}/{code}/{name}" in SUMMARY_SKIP_BOOKS:
                    continue
                stem = name[:-4] if name.lower().endswith(".zip") else name
                for source in SUMMARY_SOURCES:
                    path = summaries_dir / source / library_id / code / f"{stem}.json"
                    if not path.is_file():
                        continue
                    try:
                        text = (json.loads(path.read_text(encoding="utf-8")).get("summary") or "").strip()
                    except (ValueError, OSError):
                        text = ""
                    if text:
                        found[name] = text
                        break
            if found:
                target = out_dir / library_id / f"{code}.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(found, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                n_books += len(found)
                n_files += 1
    return n_books, n_files


def build_libraries_json(tree, labels_override, notes=None, cat_order=None):
    # Libraries appear in the order library_labels.json lists them; any it
    # doesn't list follow, alphabetically.
    listed = list(labels_override)
    ranked = sorted(tree.items(), key=lambda item: (
        listed.index(item[0]) if item[0] in listed else len(listed), item[0]))
    libraries = []
    for library_id, categories in ranked:
        book_count = sum(len(files) for files in categories.values())
        libraries.append({
            "id": library_id,
            "label": labels_override.get(library_id, library_id),
            "categoryCount": len(categories),
            "bookCount": book_count,
        })
        if notes and library_id in notes:
            libraries[-1]["note"] = notes[library_id]
        # "library/CATEGORY" keys give a note shown only in that folder.
        cat_notes = {key.split("/", 1)[1]: note for key, note in (notes or {}).items()
                     if key.startswith(library_id + "/")}
        for code in cat_notes:
            if code not in categories:
                print(f"  warning: library_notes.json has {library_id}/{code}, which is not on disk")
        if cat_notes:
            libraries[-1]["categoryNotes"] = cat_notes
        if cat_order and library_id in cat_order:
            for code in cat_order[library_id]:
                if code not in categories:
                    print(f"  warning: category_order.json lists {library_id}/{code}, which is not on disk")
            libraries[-1]["categoryOrder"] = [c for c in cat_order[library_id] if c in categories]
    return libraries


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    default_libs = Path(__file__).resolve().parent.parent / "libs"
    parser.add_argument("libs_dir", nargs="?", default=str(default_libs))
    args = parser.parse_args()

    libs_dir = Path(args.libs_dir)
    if not libs_dir.is_dir():
        sys.exit(f"libs directory not found: {libs_dir}")

    out_dir = libs_dir / "data"
    out_dir.mkdir(parents=True, exist_ok=True)

    labels_path = Path(__file__).resolve().parent / "library_labels.json"
    labels_override = json.loads(labels_path.read_text(encoding="utf-8")) if labels_path.is_file() else {}

    print("Reading meta.zip ...")
    catalog_text, categories_text = load_meta(libs_dir)
    categories = parse_categories(categories_text)
    # Category folders that meta.zip does not know (e.g. bushwacker/EGYPT) get their names here
    cat_labels_path = Path(__file__).resolve().parent / "category_labels.json"
    if cat_labels_path.is_file():
        categories.update(json.loads(cat_labels_path.read_text(encoding="utf-8")))
    catalog_rows = parse_catalog(catalog_text)
    print(f"  {len(catalog_rows)} catalog rows, {len(categories)} categories")

    print("Scanning libs/ on disk ...")
    tree = scan_disk(libs_dir)
    n_libraries = len(tree)
    n_files = sum(len(files) for cats in tree.values() for files in cats.values())
    print(f"  {n_libraries} libraries, {n_files} book files on disk")

    catalog_entries, missing_on_disk, not_in_catalog, from_fb2 = build_catalog_json(
        catalog_rows, tree, libs_dir)
    notes_path = Path(__file__).resolve().parent / "library_notes.json"
    notes = json.loads(notes_path.read_text(encoding="utf-8")) if notes_path.is_file() else {}
    cat_order_path = Path(__file__).resolve().parent / "category_order.json"
    cat_order = json.loads(cat_order_path.read_text(encoding="utf-8")) if cat_order_path.is_file() else {}
    libraries = build_libraries_json(tree, labels_override, notes, cat_order)

    fixes_path = Path(__file__).resolve().parent / "catalog_fixes.json"
    if fixes_path.is_file():
        apply_catalog_fixes(catalog_entries, json.loads(fixes_path.read_text(encoding="utf-8")))

    order_path = Path(__file__).resolve().parent / "book_order.json"
    if order_path.is_file():
        apply_book_order(catalog_entries, json.loads(order_path.read_text(encoding="utf-8")))

    if missing_on_disk:
        print(f"  warning: {missing_on_disk} catalog rows point to files not found on disk (skipped)")
    if from_fb2:
        print(f"  {from_fb2} books not in catalog.tsv catalogued from their FB2 metadata")
    if not_in_catalog:
        print(f"  warning: {not_in_catalog} files on disk have no catalog entry (shown in Files view only, with filename as title)")

    (out_dir / "catalog.json").write_text(
        json.dumps(catalog_entries, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out_dir / "categories.json").write_text(
        json.dumps(categories, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    (out_dir / "tree.json").write_text(
        json.dumps(tree, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (out_dir / "libraries.json").write_text(
        json.dumps(libraries, ensure_ascii=False, indent=2), encoding="utf-8")

    summaries_dir = Path(__file__).resolve().parent.parent / "summaries"
    n_summaries, n_summary_files = write_summaries(tree, summaries_dir, out_dir / "summaries")
    print(f"  {n_summaries} book summaries in {n_summary_files} folder files (data/summaries/)")

    print("\nWrote:")
    for name in ("catalog.json", "categories.json", "tree.json", "libraries.json"):
        p = out_dir / name
        print(f"  {p}  ({p.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
