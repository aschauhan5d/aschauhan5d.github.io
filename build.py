#!/usr/bin/env python3
"""
build.py — regenerates the site from your source files.

  blogs/*.md        → blog/<slug>/index.html, the Writing list and News items
  publications.md   → Publications section (with automatic BibTeX)
  news.md           → News section
  research.md       → Research Projects section
  photo.jpg         → profile photo (also .jpeg / .png / .webp, in the root or assets/)
  cv.pdf            → "CV" button
  sitemap.xml       → regenerated

A GitHub Action runs this automatically on every push. To preview locally:

    python3 build.py
    python3 -m http.server     # then open http://localhost:8000

Standard library only — nothing to install.
"""
import html
import json
import math
import re
import shutil
from datetime import date, datetime
from pathlib import Path

SITE = "https://aschauhan5d.github.io"
AUTHOR = "Abhishek Singh Chauhan"
# Name variants that are shown in bold in author lists
MY_NAMES = ["Abhishek Singh Chauhan", "A. S. Chauhan", "A.S. Chauhan", "Abhishek S. Chauhan", "Abhishek Chauhan"]

ROOT = Path(__file__).resolve().parent
BLOGS = ROOT / "blogs"
OUT = ROOT / "blog"
INDEX = ROOT / "index.html"

esc = html.escape
TODAY = date.today()


# ── helpers ──────────────────────────────────────────────────────────────
def parse_date(s):
    """Returns (date, precision) where precision is 'day', 'month' or 'year'."""
    s = (s or "").strip()
    for fmt, prec in (("%B %d, %Y", "day"), ("%b %d, %Y", "day"), ("%Y-%m-%d", "day"),
                      ("%d %B %Y", "day"), ("%B %Y", "month"), ("%b %Y", "month"),
                      ("%Y-%m", "month"), ("%Y", "year")):
        try:
            return datetime.strptime(s, fmt).date(), prec
        except ValueError:
            pass
    return None, None


def short_date(d, prec):
    if not d:
        return ""
    return str(d.year) if prec == "year" else d.strftime("%b %Y")


def slugify(s):
    s = re.sub(r"[^\w\s-]", "", s.lower()).strip()
    return re.sub(r"[\s_-]+", "-", s) or "post"


def inline_md(text):
    """Escape text, then allow [links](url), **bold** and *italic*."""
    t = esc(text)
    t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
               lambda m: f'<a href="{m.group(2)}"{" target=\"_blank\" rel=\"noopener\"" if m.group(2).startswith("http") else ""}>{m.group(1)}</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"\*(.+?)\*", r"<em>\1</em>", t)
    return t


def parse_frontmatter(text):
    m = re.match(r"^---\s*\n([\s\S]*?)\n---\s*\n?", text)
    if not m:
        return None, text
    meta = {}
    for line in m.group(1).splitlines():
        lm = re.match(r'^(\w+):\s*"?(.*?)"?\s*$', line)
        if lm:
            meta[lm.group(1)] = lm.group(2)
    return meta, text[m.end():].lstrip()


def parse_entries(path):
    """Reads a simple YAML-like list ("- key: value" blocks, '#' lines ignored,
    'key: |' for multi-line values)."""
    if not path.exists():
        return []
    entries, cur, block_key, block_indent, block_lines = [], None, None, 0, []

    def close_block():
        nonlocal block_key, block_lines
        if block_key and cur is not None:
            cur[block_key] = "\n".join(block_lines).rstrip()
        block_key, block_lines = None, []

    for raw in path.read_text(encoding="utf-8").splitlines():
        if block_key:
            indent = len(raw) - len(raw.lstrip())
            if raw.strip() == "" or indent >= block_indent:
                block_lines.append(raw[block_indent:] if raw.strip() else "")
                continue
            close_block()
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = re.match(r'^(\s*)(-\s*)?(\w+):\s*(.*?)\s*$', raw)
        if not m:
            continue
        if m.group(2) is not None:
            cur = {}
            entries.append(cur)
        if cur is None:
            continue
        key, val = m.group(3), m.group(4)
        if val == "|":
            block_key, block_lines = key, []
            block_indent = len(m.group(1)) + (len(m.group(2)) if m.group(2) else 0) + 2
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        cur[key] = val
    close_block()
    return entries


def cache_bust(page):
    """Adds ?v=<hash> to style.css / theme.js so phones load the new version right after an update."""
    import hashlib
    def ver(name):
        f = ROOT / "assets" / name
        return hashlib.md5(f.read_bytes()).hexdigest()[:8] if f.exists() else "1"
    return re.sub(r'(assets/(style\.css|home\.css|theme\.js))(\?v=\w+)?',
                  lambda m: f"{m.group(1)}?v={ver(m.group(2))}", page)


def replace_block(doc, name, content):
    pattern = re.compile(rf"(<!-- {name}:START -->)[\s\S]*?(<!-- {name}:END -->)")
    if not pattern.search(doc):
        raise SystemExit(f"✗ index.html is missing the <!-- {name}:START/END --> markers")
    return pattern.sub(lambda m: f"{m.group(1)}{content}{m.group(2)}", doc)


def find_file(*names):
    for n in names:
        for folder in (ROOT, ROOT / "assets"):
            p = folder / n
            if p.exists():
                return p.relative_to(ROOT).as_posix()
    return None


# ── posts ────────────────────────────────────────────────────────────────
posts = []
for path in sorted(BLOGS.glob("*.md")):
    if path.name.lower() == "readme.md":
        continue
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    if meta is None:
        print(f"  ⚠ {path.name}: no frontmatter (--- title/date/excerpt ---), skipped")
        continue
    if meta.get("draft", "").lower() in ("true", "yes"):
        print(f"  · {path.name}: draft, skipped")
        continue
    d, _ = parse_date(meta.get("date", ""))
    if not d:
        print(f"  ⚠ {path.name}: couldn't read date {meta.get('date')!r} — use e.g. \"March 22, 2026\"")
    words = len(re.findall(r"\w+", re.sub(r"```[\s\S]*?```", "", body)))
    posts.append({
        "title": meta.get("title", path.stem),
        "excerpt": meta.get("excerpt", ""),
        "date": d,
        "date_label": d.strftime("%B %-d, %Y") if d else meta.get("date", ""),
        "slug": slugify(meta.get("slug") or meta.get("title") or path.stem),
        "minutes": max(1, math.ceil(words / 220)),
        "tags": [x.strip() for x in meta.get("tags", "").split(",") if x.strip()],
        "featured": meta.get("featured", "").lower() in ("true", "yes"),
        "cover": meta.get("cover", ""),
        "body": body.strip(),
    })
    print(f"  ✓ post: {meta.get('title', path.stem)}")
posts.sort(key=lambda p: p["date"] or date.min, reverse=True)


# ── post pages ───────────────────────────────────────────────────────────
POST_TEMPLATE = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title} — {author}</title>
  <meta name="description" content="{excerpt}" />
  <meta name="author" content="{author}" />
  <link rel="canonical" href="{url}" />
  <meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)" />
  <meta name="theme-color" content="#121416" media="(prefers-color-scheme: dark)" />
  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="{author}" />
  <meta property="og:title" content="{title}" />
  <meta property="og:description" content="{excerpt}" />
  <meta property="og:url" content="{url}" />
  <meta property="article:published_time" content="{iso}" />
  <meta name="twitter:card" content="summary" />
  <link rel="icon" href="../../assets/favicon.svg" type="image/svg+xml" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Nunito+Sans:ital,opsz,wght@0,6..12,300..800;1,6..12,400&family=JetBrains+Mono:wght@400&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="../../assets/style.css" />
  <script src="../../assets/theme.js"></script>
  <script type="application/ld+json">{jsonld}</script>
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>
  <nav class="nav" aria-label="Site">
    <div class="nav-inner">
      <a class="nav-name" href="../../">{author}</a>
      <div class="nav-links">
        <a href="../../#about">About</a>
        <a href="../../#news">News</a>
        <a href="../../#publications">Publications</a>
        <a href="../../#research">Research</a>
        <a href="../../#writing" class="on">Writing</a>
      </div>
      <button class="theme-toggle" id="theme-toggle" type="button" aria-label="Switch theme">
        <svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>
        <svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4.2"/><path d="M12 2v2.2M12 19.8V22M4.2 4.2l1.6 1.6M18.2 18.2l1.6 1.6M2 12h2.2M19.8 12H22M4.2 19.8l1.6-1.6M18.2 5.8l1.6-1.6"/></svg>
      </button>
    </div>
  </nav>
  <main class="wrap post-wrap" id="main">
    <a class="back" href="../../#writing">← All writing</a>
    <article>
      <header class="post-header">
        <h1>{title}</h1>
        <p class="post-meta">{author} · <time datetime="{iso}">{date_label}</time> · {minutes} min read</p>
      </header>
      <div class="post-body" id="post-body">
        <noscript><pre style="white-space:pre-wrap">{body_escaped}</pre></noscript>
      </div>
    </article>
    <nav class="post-nav" aria-label="More posts">{neighbours}</nav>
    <footer class="footer">
      <span>© {year} {author}</span>
      <a href="../../">aschauhan5d.github.io</a>
    </footer>
  </main>

  <script id="post-md" type="application/json">{body_json}</script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/marked/12.0.2/marked.min.js"></script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/highlight.min.js"></script>
  <script>
    const md = JSON.parse(document.getElementById('post-md').textContent);
    const el = document.getElementById('post-body');
    el.innerHTML = marked.parse(md);
    el.querySelectorAll('a[href^="http"]').forEach(a => {{ a.target = '_blank'; a.rel = 'noopener'; }});
    el.querySelectorAll('pre code').forEach(code => {{
      if (window.hljs) hljs.highlightElement(code);
      const btn = document.createElement('button');
      btn.className = 'copy-btn'; btn.type = 'button'; btn.textContent = 'Copy';
      btn.onclick = () => navigator.clipboard.writeText(code.innerText).then(() => {{
        btn.textContent = 'Copied'; setTimeout(() => btn.textContent = 'Copy', 1500);
      }});
      code.parentElement.appendChild(btn);
    }});
  </script>
  <!-- Visitor counter (GoatCounter: free, no cookies). Stats: https://aschauhan5d.goatcounter.com -->
  <script data-goatcounter="https://aschauhan5d.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body>
</html>
"""

if OUT.exists():
    shutil.rmtree(OUT)

for i, p in enumerate(posts):
    url = f"{SITE}/blog/{p['slug']}/"
    iso = p["date"].isoformat() if p["date"] else ""
    newer = posts[i - 1] if i > 0 else None
    older = posts[i + 1] if i + 1 < len(posts) else None
    nb = ""
    if older:
        nb += f'<a href="../{older["slug"]}/"><small>← Previous</small>{esc(older["title"])}</a>'
    if newer:
        nb += f'<a class="next" href="../{newer["slug"]}/"><small>Next →</small>{esc(newer["title"])}</a>'
    jsonld = json.dumps({
        "@context": "https://schema.org", "@type": "BlogPosting",
        "headline": p["title"], "description": p["excerpt"], "datePublished": iso,
        "url": url, "author": {"@type": "Person", "name": AUTHOR, "url": SITE + "/"},
    }, ensure_ascii=False).replace("</", "<\\/")
    page = POST_TEMPLATE.format(
        title=esc(p["title"]), excerpt=esc(p["excerpt"]), author=AUTHOR, url=url, iso=iso,
        date_label=esc(p["date_label"]), minutes=p["minutes"], year=TODAY.year,
        jsonld=jsonld, neighbours=nb, body_escaped=esc(p["body"]),
        body_json=json.dumps(p["body"], ensure_ascii=False).replace("</", "<\\/"),
    )
    dest = OUT / p["slug"] / "index.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(cache_bust(page), encoding="utf-8")


# ── publications ─────────────────────────────────────────────────────────
pubs = [p for p in parse_entries(ROOT / "publications.md") if p.get("title")]

# ── publications from ORCID (automatic) ──────────────────────────────────
# Every build also pulls the works marked "Everyone" on your ORCID record.
# Papers already in publications.md (same DOI or title) are not repeated,
# so you can still add extras there (thumbnail, code link, award, tldr).
ORCID_ID = "0009-0005-3507-6499"
ORCID_TYPES = {"journal-article": "journal", "conference-paper": "conference",
               "conference-abstract": "conference", "conference-poster": "conference",
               "preprint": "preprint", "working-paper": "preprint", "book-chapter": "chapter"}


def _orcid_get(path):
    import urllib.request
    req = urllib.request.Request(f"https://pub.orcid.org/v3.0/{ORCID_ID}/{path}",
                                 headers={"Accept": "application/json", "User-Agent": "aschauhan5d-site-build"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def _val(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return ""
        d = d.get(k)
    return d if isinstance(d, str) else ""


def tidy_name(n):
    """'Chauhan, A.S.' -> 'A.S. Chauhan'; my own name always written in full."""
    m = re.match(r"^\s*([^,]+),\s*(.+?)\s*$", n)
    if m:
        n = f"{m.group(2)} {m.group(1)}"
    if re.match(r"^A\.?\s*S?\.?\s*Chauhan$", n.strip()) or n.strip() in MY_NAMES:
        return AUTHOR
    return FULL_NAMES.get(n.strip(), n.strip())


# co-authors whose full names should be shown instead of initials
FULL_NAMES = {"V. Mittal": "Varsha Mittal"}


def orcid_pubs():
    out = []
    try:
        groups = _orcid_get("works").get("group") or []
    except Exception as e:
        print(f"! ORCID not reachable ({e}); using publications.md only")
        return out
    for g in groups:
        summary = (g.get("work-summary") or [{}])[0]
        try:
            w = _orcid_get(f"work/{summary['put-code']}")
        except Exception:
            w = summary
        title = _val(w, "title", "title", "value")
        if not title:
            continue
        p = {"title": title, "type": ORCID_TYPES.get(w.get("type") or "", "")}
        venue = _val(w, "journal-title", "value")
        if venue:
            p["venue"] = venue
        year = _val(w, "publication-date", "year", "value")
        if year:
            p["year"] = year
        names = [_val(c, "credit-name", "value") for c in (w.get("contributors") or {}).get("contributor") or []]
        p["authors"] = ", ".join(tidy_name(n) for n in names if n) or AUTHOR
        for x in (w.get("external-ids") or {}).get("external-id") or []:
            kind, value = x.get("external-id-type"), x.get("external-id-value") or ""
            if kind == "doi" and value and "doi" not in p:
                p["doi"] = value if value.startswith("http") else "https://doi.org/" + value
            elif kind == "arxiv" and value and "arxiv" not in p:
                p["arxiv"] = value if value.startswith("http") else "https://arxiv.org/abs/" + value.split(":")[-1]
        link = _val(w, "url", "value")
        if link and not any(k in p for k in ("doi", "arxiv")):
            p["pdf"] = link
        out.append(p)
    return out


def _key(p):
    return re.sub(r"[^a-z0-9]", "", p.get("title", "").lower())


_doi = lambda p: re.sub(r"^https?://(dx\.)?doi\.org/", "", p.get("doi", "")).lower()
_seen_titles = {_key(p) for p in pubs}
_seen_dois = {_doi(p) for p in pubs if p.get("doi")}
_from_orcid = [p for p in orcid_pubs() if _key(p) not in _seen_titles and (not p.get("doi") or _doi(p) not in _seen_dois)]
pubs += _from_orcid
print(f"  {len(_from_orcid)} publication(s) added from ORCID")
pubs.sort(key=lambda p: str(p.get("year", "")), reverse=True)


def bold_me(authors):
    t = esc(authors)
    for n in sorted(MY_NAMES, key=len, reverse=True):
        t = re.sub(rf"(?<![\w>]){re.escape(esc(n))}(?![\w<])", f'<span class="me">{esc(n)}</span>', t)
        if 'class="me"' in t:
            break
    for name, url in AUTHOR_LINKS.items():   # co-authors get a link to their profile
        t = re.sub(rf"(?<![\w>]){re.escape(esc(name))}(?![\w<])",
                   f'<a href="{esc(url)}" target="_blank" rel="noopener">{esc(name)}</a>', t, count=1)
    return t


# co-authors' profile links, shown in the author lists of papers
AUTHOR_LINKS = {"Varsha Mittal": "https://scholar.google.com/citations?user=Ny9wUiIAAAAJ&hl=en"}


def make_bibtex(p):
    kind = {"journal": "article", "preprint": "misc"}.get(p.get("type", "").lower(), "inproceedings")
    authors = [a.strip() for a in p.get("authors", AUTHOR).split(",") if a.strip()]
    first_last = re.sub(r"\W", "", authors[0].split()[-1].lower()) if authors else "author"
    first_word = next((w for w in re.findall(r"[a-z0-9]+", p["title"].lower())
                       if w not in {"a", "an", "the", "on", "of", "for", "in", "to", "with", "and"}), "paper")
    key = f"{first_last}{p.get('year', '')}{first_word}"
    venue_field = {"article": "journal", "misc": "howpublished"}.get(kind, "booktitle")
    fields = [("title", "{" + p["title"] + "}"), ("author", " and ".join(authors))]
    if p.get("venue"):
        fields.append((venue_field, p["venue"]))
    if p.get("year"):
        fields.append(("year", str(p["year"])))
    if p.get("doi"):
        fields.append(("doi", re.sub(r"^https?://(dx\.)?doi\.org/", "", p["doi"])))
    if p.get("arxiv") and kind == "misc":
        fields.append(("eprint", p["arxiv"].rstrip("/").split("/")[-1]))
    body = ",\n".join(f"  {k:<9}= {{{v}}}" for k, v in fields)
    return f"@{kind}{{{key},\n{body}\n}}"


def pub_abbr(p):
    """Short venue name for the coloured badge, e.g. CVPR, CHANDICON."""
    if p.get("abbr"):
        return p["abbr"]
    v = p.get("venue", "")
    m = re.search(r"\(([A-Za-z][A-Za-z0-9&\- ]{1,15})\)", v)
    if m:
        return m.group(1).upper()
    for w in re.findall(r"[A-Za-z][A-Za-z0-9]+", v):
        if w.upper() in ("IEEE", "ACM", "IEEE/CVF", "INTERNATIONAL"):
            continue
        if (w.isupper() and len(w) >= 3) or re.search(r"con$", w, re.I):
            return w.upper()
    return {"journal": "Journal", "conference": "Conference", "preprint": "Preprint",
            "chapter": "Chapter"}.get(p.get("type", "").lower(), "Paper")


def pub_html(p):
    link = p.get("pdf") or p.get("arxiv") or p.get("doi") or p.get("project")
    title = (f'<a class="pub-title" href="{esc(link)}" target="_blank" rel="noopener">{esc(p["title"])}</a>'
             if link else f'<span class="pub-title">{esc(p["title"])}</span>')
    venue = f'<em>{esc(p.get("venue", ""))}</em>' if p.get("venue") else ""
    if p.get("year"):
        venue = f"{venue}, {esc(str(p['year']))}" if venue else esc(str(p["year"]))
    award = f'<div class="pub-award">{esc(p["award"])}</div>' if p.get("award") else ""
    abstract = p.get("abstract") or p.get("tldr") or ""
    uid = re.sub(r"[^a-z0-9]", "", p["title"].lower())[:24]
    buttons = []
    if abstract:
        buttons.append(f'<button type="button" data-toggle="abstract" aria-expanded="false" aria-controls="abs-{uid}">Abs</button>')
    buttons.append(f'<button type="button" data-toggle="bib" aria-expanded="false" aria-controls="bib-{uid}">Bib</button>')
    buttons += [f'<a href="{esc(p[k])}" target="_blank" rel="noopener">{label}</a>'
                for k, label in (("pdf", "PDF"), ("arxiv", "arXiv"), ("doi", "DOI"), ("code", "Code"),
                                 ("project", "Website"), ("slides", "Slides"), ("poster", "Poster"))
                if p.get(k) and p[k] != "#"]
    bib = esc(p.get("bibtex") or make_bibtex(p))
    preview = (f'<img class="pub-preview" src="{esc(p["image"])}" alt="" loading="lazy" />' if p.get("image") else "")
    return f"""
      <article class="pub" data-type="{pub_type_of(p)}">
        <div class="pub-abbr"><abbr class="badge" title="{esc(p.get('venue', ''))}">{esc(pub_abbr(p))}</abbr>{preview}</div>
        <div class="pub-body">
          {title}
          <div class="pub-authors">{bold_me(p.get("authors", ""))}</div>
          <div class="pub-venue">{venue}</div>{award}
          <div class="pub-links">{"".join(buttons)}</div>
          {f'<div class="pub-box abstract" id="abs-{uid}" hidden>{inline_md(abstract)}</div>' if abstract else ""}
          <div class="pub-box bib" id="bib-{uid}" hidden><pre class="bibtex">{bib}</pre></div>
        </div>
      </article>"""


def pub_type_of(p):
    return {"journal": "journal", "conference": "conference", "workshop": "conference",
            "preprint": "preprint", "chapter": "chapter"}.get(p.get("type", "").lower(), "other")


def pub_filters(pubs):
    """All / Conference / Journal ... buttons above the list (only types that exist are shown)."""
    labels = [("conference", "Conference"), ("journal", "Journal"), ("preprint", "Preprint"),
              ("chapter", "Book chapter"), ("other", "Other")]
    counts = {}
    for p in pubs:
        counts[pub_type_of(p)] = counts.get(pub_type_of(p), 0) + 1
    btn = lambda key, label, n, on=False: (
        f'<button type="button" class="pf{" on" if on else ""}" data-filter="{key}" '
        f'aria-pressed="{"true" if on else "false"}">{label}<span class="pf-n">{n}</span></button>')
    return ('\n      <div class="pub-filters" role="group" aria-label="Filter publications">'
            + btn("all", "All", len(pubs), True)
            + "".join(btn(k, l, counts[k]) for k, l in labels if counts.get(k))
            + "</div>")


if pubs:
    pubs_html = "".join(pub_html(p) for p in pubs)
else:
    pubs_html = """
      <div class="empty-card">Papers will appear here as they are published — see also my <a href="https://orcid.org/0009-0005-3507-6499" target="_blank" rel="noopener">ORCID</a> record.</div>"""


# ── news (news.md + blog posts) ──────────────────────────────────────────
news = []
for n in parse_entries(ROOT / "news.md"):
    if not n.get("text"):
        continue
    d, prec = parse_date(n.get("date", ""))
    news.append((d or date.min, short_date(d, prec) or esc(n.get("date", "")), inline_md(n["text"])))
for p in posts:
    if p["date"]:
        news.append((p["date"], short_date(p["date"], "day"),
                     f'New blog post: <a href="blog/{p["slug"]}/">{esc(p["title"])}</a>'))
news.sort(key=lambda x: x[0], reverse=True)
news = news[:10]  # keep the list short; oldest items drop off
news_html = "".join(f'\n        <li><time>{label}</time><span>{text}</span></li>' for _, label, text in news) \
    or '\n        <li><time></time><span>No news yet.</span></li>'


# ── research projects ────────────────────────────────────────────────────
research = [r for r in parse_entries(ROOT / "research.md") if r.get("title")]
research_html = "".join(f"""
      <div class="entry">
        <div class="entry-title">{esc(r['title'])}</div>
        {f'<div class="entry-when">{esc(r["when"])}</div>' if r.get("when") else ""}
        {f'<div class="entry-sub">{inline_md(r["text"])}</div>' if r.get("text") else ""}
        {('<div class="entry-tags">' + "".join(f'<span class="tag">{esc(t.strip())}</span>' for t in r["tags"].split(",") if t.strip()) + "</div>") if r.get("tags") else ""}
      </div>""" for r in research)


def show_section(doc, sid, visible):
    """Hides a section (and its menu link) while it has nothing to show."""
    flag = "" if visible else " hidden"
    doc = re.sub(rf'<section id="{sid}"( hidden)?', f'<section id="{sid}"{flag}', doc)
    doc = re.sub(rf'<a href="#{sid}"( hidden)?>', f'<a href="#{sid}"{flag}>', doc)
    return doc


# ── writing list ─────────────────────────────────────────────────────────
def post_card(p):
    cover = (f'<img class="post-cover" src="{esc(p["cover"])}" alt="" loading="lazy" />' if p["cover"] else "")
    badge = '<span class="post-badge">Featured</span>' if p["featured"] else ""
    tags = "".join(f'<span class="post-tag">{esc(x)}</span>' for x in p["tags"])
    iso = p['date'].isoformat() if p['date'] else ''
    return f"""
        <li class="post-card{' has-cover' if cover else ''}">
          <a class="post-card-link" href="blog/{p['slug']}/">
            {cover}<span class="post-card-body">
              {badge}<span class="post-title">{esc(p['title'])}</span>
              <span class="post-excerpt">{esc(p['excerpt'])}</span>
              <span class="post-meta"><time datetime="{iso}">{esc(p['date_label'])}</time> · {p['minutes']} min read</span>{('<span class="post-tags">' + tags + '</span>') if tags else ''}
            </span>
          </a>
        </li>"""


posts_html = "".join(post_card(p) for p in posts) or "\n        <li>No posts yet.</li>"


# ── photo, CV, updated ───────────────────────────────────────────────────
photo = find_file("photo.jpg", "photo.jpeg", "photo.png", "photo.webp", "profile.jpg", "profile.png")
if photo:
    photo_html = f'<img class="photo" src="{photo}" alt="Photo of {AUTHOR}" width="200" height="200" />'
    og_html = f'<meta property="og:image" content="{SITE}/{photo}" />'
else:
    photo_html = '<div class="photo photo-initials" aria-hidden="true">AC</div>'
    og_html = ""

cv = find_file("cv.pdf", "CV.pdf")
cv_html = (f'<a href="{cv}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
           'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 '
           '2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/></svg>CV</a>') if cv else ""

doc = INDEX.read_text(encoding="utf-8")
doc = replace_block(doc, "PHOTO", photo_html)
doc = replace_block(doc, "OG_IMAGE", og_html)
doc = replace_block(doc, "CV", cv_html)
doc = replace_block(doc, "NEWS", news_html + "\n        ")
doc = replace_block(doc, "PUBLICATIONS", pubs_html + "\n      ")
doc = replace_block(doc, "POSTS", posts_html + "\n        ")


def sec_count(doc, hid, label, n, one, many):
    """Adds a small count next to a section heading, e.g. 'PUBLICATIONS · 1 PAPER'."""
    span = f'<span class="sec-count">{n} {one if n == 1 else many}</span>' if n else ""
    return re.sub(rf'(<h2 class="sec" id="{hid}">{label})(<span class="sec-count">[^<]*</span>)?(</h2>)',
                  lambda m: m.group(1) + span + m.group(3), doc)


doc = sec_count(doc, "pub-h", "Publications", len(pubs), "paper", "papers")
doc = sec_count(doc, "writing-h", "Writing", len(posts), "post", "posts")
doc = replace_block(doc, "RESEARCH", research_html + ("\n      " if research_html else ""))
doc = show_section(doc, "news", bool(news))
doc = show_section(doc, "research", bool(research))
doc = show_section(doc, "writing", bool(posts))
doc = replace_block(doc, "UPDATED", f"Last updated {TODAY.strftime('%B %Y')}")
INDEX.write_text(cache_bust(doc), encoding="utf-8")


# ── sitemap ──────────────────────────────────────────────────────────────
urls = [(f"{SITE}/", TODAY)] + [(f"{SITE}/blog/{p['slug']}/", p["date"]) for p in posts]
(ROOT / "sitemap.xml").write_text(
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    + "".join(f"  <url><loc>{u}</loc>{f'<lastmod>{d.isoformat()}</lastmod>' if d else ''}</url>\n" for u, d in urls)
    + "</urlset>\n",
    encoding="utf-8",
)

print(f"\n✓ Built {len(posts)} post(s), {len(pubs)} publication(s), {len(news)} news item(s)"
      f" · photo: {photo or 'none (add photo.jpg)'} · CV: {cv or 'none (add cv.pdf)'}")
