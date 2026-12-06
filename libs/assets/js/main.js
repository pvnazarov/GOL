import {
  loadLibraryData, getLibraries, getCategoriesForLibrary, getCategoryLabel,
  getBooksForCategory, getBookByPath, listFolder, getAllCatalog, getLibraryLabel, getLibraryNote, getCategoryNote, getBookSummary,
} from "./data.js";
import { runSearch } from "./search.js";
import { initRouter, navigate, currentHash, hashForLibraries, hashForFiles, hashForSearch, hashForBook } from "./router.js";
import { el, renderIncrementalList, renderBreadcrumb, bookRow, formatSize, libraryNote } from "./ui.js";
import { fetchBook, loadFb2, renderBookContent, getFontSize, setFontSize, getFontFamily, setFontFamily, FONT_FAMILIES } from "./reader.js";

const THEME_KEY = "gol-theme";
const LAST_BOOK_KEY = "gol-last-book";

const breadcrumbEl = document.getElementById("breadcrumb");
const viewRootEl = document.getElementById("view-root");
const statusEl = document.getElementById("status");
const themeToggleBtn = document.getElementById("theme-toggle");
const tabButtons = Array.from(document.querySelectorAll(".tab"));
const topbarEl = document.querySelector(".topbar");
const fontFamilyBtn = document.getElementById("font-family-toggle");
const fontDecBtn = document.getElementById("font-dec");
const fontIncBtn = document.getElementById("font-inc");
const fontValEl = document.getElementById("font-val");

// The header is fixed (see app.css) and can wrap to two lines on narrow
// screens, so its height isn't a constant -- keep --topbar-h in sync with
// the real rendered height so #app's padding-top and the reader toolbar's
// sticky offset never sit behind or leave a gap under it.
function syncTopbarHeight() {
  document.documentElement.style.setProperty("--topbar-h", topbarEl.offsetHeight + "px");
}
window.addEventListener("resize", syncTopbarHeight);
syncTopbarHeight();

let statusHideTimer = null;
function showStatus(message, sticky = false) {
  statusEl.textContent = message;
  statusEl.classList.add("visible");
  clearTimeout(statusHideTimer);
  if (!sticky) statusHideTimer = setTimeout(() => statusEl.classList.remove("visible"), 3500);
}

function showError(message, detail) {
  viewRootEl.innerHTML = "";
  const box = el("div", "error-box", [document.createTextNode(message)]);
  if (detail) {
    const small = document.createElement("div");
    small.style.marginTop = "6px";
    small.style.fontSize = "0.85em";
    small.style.opacity = "0.85";
    small.textContent = detail;
    box.appendChild(small);
  }
  viewRootEl.appendChild(box);
}

// ---------- theme ----------
function resolveTheme(mode) {
  return mode === "system" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : mode;
}
function themeIcon(mode, resolved) {
  if (mode === "system") return "🖥️";
  return resolved === "dark" ? "🌙" : "☀️";
}
function applyTheme(mode) {
  localStorage.setItem(THEME_KEY, mode);
  const resolved = resolveTheme(mode);
  document.documentElement.dataset.theme = resolved;
  themeToggleBtn.textContent = themeIcon(mode, resolved);
  themeToggleBtn.title = `Theme: ${mode} (click to change)`;
  themeToggleBtn.dataset.mode = mode;
}
themeToggleBtn.addEventListener("click", () => {
  const order = ["light", "dark", "system"];
  const current = themeToggleBtn.dataset.mode || "system";
  applyTheme(order[(order.indexOf(current) + 1) % order.length]);
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
  if ((localStorage.getItem(THEME_KEY) || "system") === "system") applyTheme("system");
});
applyTheme(localStorage.getItem(THEME_KEY) || "system");

// ---------- reader font (size + family), controls live in the header ----------
function refreshFontFamilyBtn(family) {
  fontFamilyBtn.textContent = FONT_FAMILIES[family].label;
  fontFamilyBtn.title = `Reader font: ${FONT_FAMILIES[family].label} (click to change)`;
}
function refreshFontVal(px) {
  fontValEl.textContent = px + "px";
}
fontFamilyBtn.addEventListener("click", () => {
  const order = Object.keys(FONT_FAMILIES);
  const next = order[(order.indexOf(getFontFamily()) + 1) % order.length];
  refreshFontFamilyBtn(setFontFamily(next));
});
fontDecBtn.addEventListener("click", () => { refreshFontVal(setFontSize(getFontSize() - 1)); sendArticleZoom(); });
fontIncBtn.addEventListener("click", () => { refreshFontVal(setFontSize(getFontSize() + 1)); sendArticleZoom(); });
refreshFontFamilyBtn(setFontFamily(getFontFamily()));
refreshFontVal(setFontSize(getFontSize()));

// ---------- tabs ----------
function setActiveTab(view) {
  for (const btn of tabButtons) btn.setAttribute("aria-selected", String(btn.dataset.view === view));
}
for (const btn of tabButtons) {
  btn.addEventListener("click", () => {
    if (btn.dataset.view === "libraries") navigate(hashForLibraries([]));
    if (btn.dataset.view === "search") navigate(hashForSearch(""));
    if (btn.dataset.view === "files") navigate(hashForFiles([]));
  });
}

// ---------- debounce ----------
function debounce(fn, wait) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), wait);
  };
}

// ---------- "continue reading" ----------
function getLastBook() {
  try { return JSON.parse(localStorage.getItem(LAST_BOOK_KEY) || "null"); } catch { return null; }
}
function setLastBook(path, title) {
  try { localStorage.setItem(LAST_BOOK_KEY, JSON.stringify({ path, title })); } catch {}
}

// ---------- Libraries view ----------
function renderLibrariesView(path) {
  const crumbs = [{ label: "Library", href: hashForLibraries([]) }];

  if (path.length === 0) {
    renderBreadcrumb(breadcrumbEl, crumbs);
    viewRootEl.innerHTML = "";

    const lastBook = getLastBook();
    if (lastBook) {
      const link = document.createElement("a");
      link.href = hashForBook(lastBook.path, hashForLibraries([]));
      link.textContent = `Continue reading: ${lastBook.title}`;
      link.className = "search-help";
      link.style.display = "block";
      link.style.marginBottom = "10px";
      viewRootEl.appendChild(link);
    }

    const grid = el("div", "lib-grid");
    for (const lib of getLibraries()) {
      const card = el("button", "lib-card");
      card.type = "button";
      card.appendChild(el("div", "lib-title", [document.createTextNode(lib.label)]));
      const meta = lib.categoryCount === 1 ? `${lib.bookCount} books` : `${lib.categoryCount} categories • ${lib.bookCount} books`;
      card.appendChild(el("div", "lib-meta", [document.createTextNode(meta)]));
      card.addEventListener("click", () => navigate(hashForLibraries([lib.id])));
      grid.appendChild(card);
    }
    viewRootEl.appendChild(grid);
    return;
  }

  if (path.length === 1) {
    const [libId] = path;
    crumbs.push({ label: getLibraryLabel(libId) });
    renderBreadcrumb(breadcrumbEl, crumbs);
    const cats = getCategoriesForLibrary(libId);
    // A library with a single category shows its books directly (no one-folder hop).
    if (cats.length === 1) {
      renderCategoryBooks(libId, cats[0].code);
      return;
    }
    renderIncrementalList(viewRootEl, cats, (cat) => {
      const row = el("button", "item-row");
      row.type = "button";
      row.appendChild(el("span", "item-icon", [document.createTextNode("📁")]));
      const main = el("div", "item-main");
      main.appendChild(el("div", "item-title", [document.createTextNode(cat.label)]));
      main.appendChild(el("div", "item-sub", [document.createTextNode(cat.code)]));
      row.appendChild(main);
      row.appendChild(el("span", "item-extra", [document.createTextNode(`${cat.bookCount} books`)]));
      row.addEventListener("click", () => navigate(hashForLibraries([libId, cat.code])));
      return row;
    }, "No categories in this library.", "cols");
    appendLibraryNote(libId);
    return;
  }

  const [libId, catCode] = path;
  crumbs.push({ label: getLibraryLabel(libId), href: hashForLibraries([libId]) });
  crumbs.push({ label: getCategoryLabel(catCode) });
  renderBreadcrumb(breadcrumbEl, crumbs);
  renderCategoryBooks(libId, catCode);
}

function renderCategoryBooks(libId, catCode) {
  const books = getBooksForCategory(libId, catCode);
  const from = currentHash();
  renderIncrementalList(viewRootEl, books, (b) => bookRow(b, (entry) => navigate(hashForBook(entry.p, from)), { summary: getBookSummary }), "No books in this category.");
  const catNote = getCategoryNote(libId, catCode);
  if (catNote) viewRootEl.appendChild(libraryNote(catNote));
  appendLibraryNote(libId);
}

// Below the list (the list's "show more" button stays directly under the list).
function appendLibraryNote(libId) {
  const note = getLibraryNote(libId);
  if (note) viewRootEl.appendChild(libraryNote(note));
}

// ---------- Files view ----------
function renderFilesView(path) {
  const crumbs = [{ label: "Files", href: hashForFiles([]) }];
  path.forEach((seg, i) => crumbs.push({ label: seg, href: hashForFiles(path.slice(0, i + 1)) }));
  renderBreadcrumb(breadcrumbEl, crumbs);

  const items = listFolder(path);
  const from = currentHash();
  renderIncrementalList(viewRootEl, items, (item) => {
    if (item.type === "dir") {
      const row = el("button", "item-row");
      row.type = "button";
      row.appendChild(el("span", "item-icon", [document.createTextNode("📁")]));
      const main = el("div", "item-main");
      main.appendChild(el("div", "item-title", [document.createTextNode(item.label === item.name ? item.name : `${item.label} (${item.name})`)]));
      row.appendChild(main);
      row.appendChild(el("span", "item-extra", [document.createTextNode(`${item.count} items`)]));
      row.addEventListener("click", () => navigate(hashForFiles([...path, item.name])));
      return row;
    }
    const row = el("button", "item-row");
    row.type = "button";
    row.appendChild(el("span", "item-icon", [document.createTextNode("📄")]));
    const main = el("div", "item-main");
    main.appendChild(el("div", "item-title", [document.createTextNode(item.meta ? item.meta.t : item.name)]));
    const sub = item.meta ? `${item.meta.a || "Unknown author"} • ${item.name}` : item.name;
    main.appendChild(el("div", "item-sub", [document.createTextNode(sub)]));
    row.appendChild(main);
    row.appendChild(el("span", "item-extra", [document.createTextNode(formatSize(item.size, "bytes"))]));
    row.addEventListener("click", () => navigate(hashForBook(item.path, from)));
    return row;
  }, "This folder is empty.", items.every((it) => it.type === "dir") ? "cols" : "");
}

// ---------- Search view ----------
function renderSearchView(initialQuery) {
  renderBreadcrumb(breadcrumbEl, [{ label: "Search" }]);
  viewRootEl.innerHTML = "";

  const box = el("div", "search-box");
  const input = document.createElement("input");
  input.type = "search";
  input.id = "search-input";
  input.placeholder = "Search title, author… try author:tolstoy or category:detect";
  input.value = initialQuery || "";
  input.autocomplete = "off";
  box.appendChild(input);
  box.appendChild(el("div", "search-help", [document.createTextNode(
    "Plain words search title + author. Field filters: "
  )]));
  const codeWrap = box.querySelector(".search-help");
  ["author:", "title:", "category:", "collection:", "file:"].forEach((f, i) => {
    if (i > 0) codeWrap.appendChild(document.createTextNode(" "));
    const code = document.createElement("code");
    code.textContent = f;
    codeWrap.appendChild(code);
  });
  viewRootEl.appendChild(box);

  const resultsEl = el("div", "");
  viewRootEl.appendChild(resultsEl);

  const catalog = getAllCatalog();

  function runAndRender(value) {
    if (!value.trim()) {
      resultsEl.innerHTML = "";
      resultsEl.appendChild(el("div", "empty-state", [document.createTextNode(`Type to search across ${catalog.length} books.`)]));
      return;
    }
    const { results } = runSearch(catalog, value);
    renderIncrementalList(resultsEl, results, (entry) => bookRow(entry, (e) => navigate(hashForBook(e.p, currentHash())), { showCategory: true, summary: getBookSummary }),
      "No matches. Try fewer or different words.");
  }

  const debouncedRun = debounce((value) => {
    history.replaceState(null, "", hashForSearch(value));
    runAndRender(value);
  }, 150);

  input.addEventListener("input", () => debouncedRun(input.value));
  runAndRender(input.value);
  if (!initialQuery) input.focus();
}

// ---------- Book / reader view ----------
async function renderBookView(bookPath, fromHash) {
  breadcrumbEl.innerHTML = "";
  const meta = getBookByPath(bookPath);
  const parts = bookPath.split("/");
  const title = meta ? meta.t : parts[parts.length - 1].replace(/\.zip$/i, "");

  viewRootEl.innerHTML = "";
  const toolbar = el("div", "reader-toolbar");
  const backBtn = el("button", "reader-back", [document.createTextNode("← Back")]);
  backBtn.type = "button";
  backBtn.addEventListener("click", () => {
    // Prefer the recorded origin view; falling back to history.back() here
    // would risk leaving the app entirely for a bookmarked/direct book link
    // that has no in-app "from" state.
    navigate(fromHash || hashForLibraries([]));
  });
  toolbar.appendChild(backBtn);
  toolbar.appendChild(el("div", "reader-title", [document.createTextNode(title)]));
  viewRootEl.appendChild(toolbar);

  const loading = el("div", "loading-state", [document.createTextNode("Loading book…")]);
  viewRootEl.appendChild(loading);
  showStatus(`Opening ${bookPath}…`, true);

  try {
    const book = await fetchBook(bookPath);
    loading.remove();

    const filename = parts[parts.length - 1];
    const metaEl = el("div", "reader-meta");
    if (meta) {
      metaEl.innerHTML =
        `<div><b>${escapeHtml(meta.t)}</b></div>` +
        `<div>${escapeHtml(meta.a || "Unknown author")} • ${escapeHtml(getLibraryLabel(meta.l))} / ${escapeHtml(getCategoryLabel(meta.c))}${meta.s ? " • " + formatSize(meta.s) : ""}</div>` +
        `<div><code>${escapeHtml(filename)}</code></div>`;
    } else {
      metaEl.innerHTML = `<div><code>${escapeHtml(filename)}</code></div>`;
    }
    viewRootEl.appendChild(metaEl);

    const article = el("article", "reader-article");
    viewRootEl.appendChild(article);
    // The summary file may still be loading; the book does not wait for it.
    if (meta) getBookSummary(meta).then((summary) => {
      if (!summary || !article.isConnected) return;
      const box = el("aside", "reader-summary");
      box.appendChild(el("div", "reader-summary-title", [document.createTextNode("Аннотация (ИИ)")]));
      box.appendChild(el("p", null, [document.createTextNode(summary)]));
      article.before(box);
    });
    if (book.format === "fb2") {
      const { parseFb2, renderFb2 } = await loadFb2();
      renderFb2(article, parseFb2(book.text));
    } else if (book.format === "html") {
      renderHtmlArticle(article, book.text, title);
    } else {
      renderBookContent(article, book.text);
    }
    document.title = `${title} — Good Old Library`;
    setLastBook(bookPath, title);
    showStatus(`Loaded: ${title}`);
  } catch (err) {
    loading.remove();
    showError(`Could not open this book.`, err.message);
    showStatus("Error loading book");
  }
}

// ---------- HTML articles ----------
// Books in the "articles" library are self-contained HTML pages (inline CSS,
// SVG, MathML and small interactive scripts; built by scripts/articles/build.py).
// They run in a sandboxed iframe: scripts may run, but the page gets an opaque
// origin, so it cannot reach GOL's DOM, storage or cookies. The page is loaded
// from a blob: URL, not srcdoc: in a srcdoc frame "#anchor" links resolve
// against GOL's own URL and would load GOL inside the frame.
//
// GOL appends a small bridge to the page:
// - a style that drops the page's own background card, so the article fills
//   the reader box as one frame (no page-inside-a-page), and turns off the
//   frame's own scrolling: the frame is as tall as the page and the GOL view
//   scrolls as one;
// - a script that reports the page height, turns in-page links into scroll
//   requests for GOL, and applies GOL's A-/A+ size as a zoom of the page.
const ARTICLE_BASE_FONT = 18; // GOL's default reader size = the page at zoom 1
const ARTICLE_BRIDGE = `<style>
html, body { overflow: hidden !important; }
body { background: var(--paper) !important; }
main { max-width: none !important; margin: 0 !important; border: 0 !important;
  border-radius: 0 !important; box-shadow: none !important;
  padding: 28px clamp(16px, 4vw, 56px) !important; }
</style><script>(() => {
  const post = (m) => parent.postMessage(Object.assign({ gol: 1 }, m), "*");
  const zoom = () => parseFloat(document.body.style.zoom) || 1;
  const report = () => post({ height: Math.ceil(document.body.getBoundingClientRect().height) });
  new ResizeObserver(report).observe(document.body);
  addEventListener("load", report);
  addEventListener("message", (e) => {
    if (e.source !== parent || !e.data || typeof e.data.golZoom !== "number") return;
    document.body.style.zoom = e.data.golZoom;
    report();
  });
  document.addEventListener("click", (e) => {
    const a = e.target.closest("a[href]");
    if (!a) return;
    const href = a.getAttribute("href");
    if (href.startsWith("#")) {
      e.preventDefault();
      const id = decodeURIComponent(href.slice(1));
      const target = id === "top" ? document.body : document.getElementById(id);
      if (target) post({ scrollTo: target.getBoundingClientRect().top - document.body.getBoundingClientRect().top });
    } else if (/^https?:/i.test(a.href)) {
      a.target = "_blank";
      a.rel = "noopener noreferrer";
    }
  }, true);
  post({ ready: 1 });
})();<\/script>`;

let articleFrame = null;
let articleUrl = null;

function articleZoom() {
  return getFontSize() / ARTICLE_BASE_FONT;
}

function sendArticleZoom() {
  if (articleFrame && articleFrame.isConnected && articleFrame.contentWindow) {
    articleFrame.contentWindow.postMessage({ golZoom: articleZoom() }, "*");
  }
}

window.addEventListener("message", (e) => {
  if (!articleFrame || e.source !== articleFrame.contentWindow || !e.data || !e.data.gol) return;
  if (e.data.ready) sendArticleZoom();
  if (typeof e.data.height === "number" && e.data.height > 0) {
    articleFrame.style.height = e.data.height + "px";
  }
  if (typeof e.data.scrollTo === "number") {
    const toolbar = document.querySelector(".reader-toolbar");
    const offset = topbarEl.offsetHeight + (toolbar ? toolbar.offsetHeight : 0) + 8;
    const top = articleFrame.getBoundingClientRect().top + window.scrollY + e.data.scrollTo - offset;
    window.scrollTo({ top: Math.max(0, top), behavior: "auto" });
  }
});

function renderHtmlArticle(container, html, title) {
  if (articleUrl) URL.revokeObjectURL(articleUrl);
  container.classList.add("html");
  const frame = document.createElement("iframe");
  frame.className = "article-frame";
  frame.title = title;
  frame.setAttribute("sandbox", "allow-scripts allow-popups allow-popups-to-escape-sandbox");
  const end = html.lastIndexOf("</body>");
  const page = end < 0 ? html + ARTICLE_BRIDGE : html.slice(0, end) + ARTICLE_BRIDGE + html.slice(end);
  articleUrl = URL.createObjectURL(new Blob([page], { type: "text/html" }));
  frame.src = articleUrl;
  articleFrame = frame;
  container.appendChild(frame);
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = String(text || "");
  return div.innerHTML;
}

// ---------- routing ----------
function dispatch(route) {
  // Tag the body with the active view so CSS can show the atmospheric library
  // photo while browsing and remove it entirely in the reader (book view).
  document.body.dataset.view = route.view;
  if (route.view === "libraries") { setActiveTab("libraries"); renderLibrariesView(route.path); }
  else if (route.view === "files") { setActiveTab("files"); renderFilesView(route.path); }
  else if (route.view === "search") { setActiveTab("search"); renderSearchView(route.query); }
  else if (route.view === "book") { renderBookView(route.path.join("/"), route.from); }
}

// ---------- keyboard shortcuts ----------
document.addEventListener("keydown", (e) => {
  if (e.key === "/" && document.activeElement.tagName !== "INPUT") {
    e.preventDefault();
    navigate(hashForSearch(""));
  } else if (e.key === "Escape" && document.activeElement.tagName === "INPUT") {
    document.activeElement.blur();
  }
});

// ---------- boot ----------
(async function boot() {
  showStatus("Loading catalogue…", true);
  try {
    const { bookCount, libraryCount } = await loadLibraryData();
    showStatus(`${bookCount} books across ${libraryCount} libraries.`);
    initRouter(dispatch);
  } catch (err) {
    showError("Failed to load the library catalogue.", err.message);
    showStatus("Initialization error", true);
  }
})();
