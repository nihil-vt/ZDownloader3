#!/usr/bin/env python3
"""Render roadmap and changelog pages from Markdown sources."""
import html
import pathlib
import re

ROOT = pathlib.Path(__file__).parent.parent
DST = pathlib.Path(__file__).parent

NAV = """  <a class="skip-link" href="#content">Skip to content</a>
  <nav class="site-nav" aria-label="Primary">
    <div class="shell nav-inner">
      <a class="brand" href="index.html" aria-label="zDownloader³ home">
        <img src="assets/icon.png" alt="" width="34" height="34">
        <span>zDownloader<sup>3</sup></span>
      </a>
      <ul class="nav-links">
        <li><a href="why.html"{why}>Why</a></li>
        <li><a href="docs.html"{docs}>Docs</a></li>
        <li><a href="roadmap.html"{roadmap}>Roadmap</a></li>
        <li><a href="changelog.html"{changelog}>Changelog</a></li>
        <li><a class="nav-cta" href="https://github.com/nihil-vt/ZDownloader3/releases">Download</a></li>
      </ul>
    </div>
  </nav>"""

HEADER = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{description}">
<link rel="icon" href="assets/icon.png" type="image/png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;650;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<title>{title} — zDownloader³</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
{nav}
  <main id="content">
    <section class="page-hero">
      <div class="shell">
        <p class="section-kicker">{kicker}</p>
        <h1>{title}</h1>
        <p>{blurb}</p>
      </div>
    </section>
    <section class="section-block" style="padding-top:0">
      <div class="shell">
        <article class="glass prose prose-card">
"""

FOOTER = """        </article>
      </div>
    </section>
  </main>
  <footer class="site-footer">
    <div class="shell footer-inner">
      <div class="footer-brand"><img src="assets/icon.png" alt="" width="22" height="22"><span>zDownloader³</span></div>
      <ul class="footer-links">
        <li><a href="index.html">Home</a></li>
        <li><a href="why.html">Why</a></li>
        <li><a href="docs.html">Docs</a></li>
        <li><a href="roadmap.html">Roadmap</a></li>
        <li><a href="changelog.html">Changelog</a></li>
        <li><a href="https://github.com/nihil-vt/ZDownloader3">GitHub</a></li>
      </ul>
    </div>
  </footer>
</body>
</html>
"""


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "section"


def md_to_html(md: str, *, skip_intro: bool = False) -> str:
    out = []
    in_code = False
    code_lines = []
    skipping_intro = skip_intro
    for raw in md.split("\n"):
        line = raw.rstrip("\n")
        if line.strip().startswith("```"):
            if in_code:
                out.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
                code_lines = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_lines.append(line)
            continue
        if skipping_intro:
            if re.match(r"^#{2,}\s+", line):
                skipping_intro = False
            else:
                continue
        if not line.strip():
            out.append("")
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            level = min(len(m.group(1)) + 1, 6)
            text = m.group(2).strip()
            attrs = ""
            if level == 3 and (re.match(r"^\[.+\]", text) or text.lower() == "unreleased"):
                ident = slugify(text)
                attrs = f' class="release-version" id="{html.escape(ident)}"'
                label = html.escape(text)
                mdate = re.match(r"^(\[.+\]|Unreleased)\s+-\s+(.+)$", text)
                if mdate:
                    label = f'{render_inline(mdate.group(1))} <span class="release-date">{html.escape(mdate.group(2))}</span>'
                else:
                    label = render_inline(text)
                out.append(f"<h{level}{attrs}>{label}</h{level}>")
                continue
            out.append(f"<h{level}{attrs}>{render_inline(text)}</h{level}>")
            continue
        if line.startswith("> "):
            out.append(f"<blockquote><p>{render_inline(line[2:])}</p></blockquote>")
            continue
        if re.match(r"^- ", line):
            out.append(f"<li>{render_inline(line[2:])}</li>")
            continue
        if re.match(r"^\d+\.\s+", line):
            item = re.sub(r"^\d+\.\s+", "", line)
            out.append(f"<oli>{render_inline(item)}</oli>")
            continue
        out.append(f"<p>{render_inline(line)}</p>")
    if in_code:
        out.append("<pre><code>" + html.escape("\n".join(code_lines)) + "</code></pre>")
    text = "\n".join(out)
    text = re.sub(r"(?:<li>.*?</li>\n?)+", lambda m: "<ul>\n" + m.group(0) + "</ul>\n", text, flags=re.DOTALL)
    text = re.sub(r"(?:<oli>.*?</oli>\n?)+", lambda m: "<ol>\n" + m.group(0).replace("<oli>", "<li>").replace("</oli>", "</li>") + "</ol>\n", text, flags=re.DOTALL)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def render_inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    return text


pages = [
    ("roadmap.html", "Roadmap", "Fork roadmap", "What the fork owns, what it inherits, what ships when.", ROOT / "docs" / "fork-roadmap.md", "roadmap"),
    ("changelog.html", "Changelog", "Release notes", "What changed in each release.", ROOT / "CHANGELOG.md", "changelog"),
]
for name, title, kicker, blurb, src, current in pages:
    nav = NAV.format(
        why=' aria-current="page"' if current == "why" else "",
        docs=' aria-current="page"' if current == "docs" else "",
        roadmap=' aria-current="page"' if current == "roadmap" else "",
        changelog=' aria-current="page"' if current == "changelog" else "",
    )
    body = md_to_html(src.read_text(encoding="utf-8"), skip_intro=(current == "changelog"))
    page = HEADER.format(title=title, kicker=kicker, blurb=blurb, nav=nav, description=blurb) + body + FOOTER
    (DST / name).write_text(page, encoding="utf-8")
    print("wrote", name)
