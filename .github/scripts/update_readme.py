"""Refresh the bottom part of README.md: projects, orgs, languages and what I am building.

Reads public data only (GitHub REST API) and rewrites everything between the
<!--LAYOUT--> and <!--/LAYOUT--> markers. The picture and the neofetch box above
the markers stay as they are. Repos are grouped by topic: "ai-assisted"; any
other repo is "own". Archived repos are left out. Language bars are split:
repos written by me vs. "ai-assisted" ones.

Settings live in .github/profile.json:
  layout    "grid"   = boxes in two columns (projects | languages)
            "column" = one box under the top, with sections that open on click,
                       a short preview on each and a "last updated" footer
  orgs      organizations listed under the projects
  building  the "currently building" line
Usage: python update_readme.py <github-user> [README.md]
"""
import html
import json
import os
import re
import sys
import textwrap
import urllib.request
from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo

USER = sys.argv[1]
PATH = sys.argv[2] if len(sys.argv) > 2 else "README.md"
CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "profile.json")
BAR_WIDTH = 24
AI_TOPIC = "ai-assisted"
GROUPS = ["own", AI_TOPIC]
DESC_WIDTH = 30
DESC_LINES = 1  # description lines under each repo; 0 hides them
SHORT = {  # short line under a repo; repos not listed use their GitHub description
    "Faculdade": "ads coursework at ucsal",
    "kernwood-cores": "language cores for kernwood",
    "OpenStudyHub": "self-hosted academic hub",
}
MAX_REPOS = 5  # newest repos shown per topic group
TOP_LANGS = 5
COLUMN_WIDTH = 104  # characters in each section line of the column layout
PREVIEW_LANGS = 3  # languages named in the closed "languages" section
TIMEZONE = "America/Sao_Paulo"  # for the "last updated" date


def repos():
    data = json.loads(get(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner"))
    return [r for r in data if not r["fork"] and not r["archived"] and r["name"].lower() != USER.lower()]


@lru_cache(maxsize=None)
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "readme-updater"})
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com"):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()


def ranked_langs(selected):
    totals = {}
    for repo in selected:
        for lang, n in json.loads(get(repo["languages_url"])).items():
            totals[lang] = totals.get(lang, 0) + n
    return sorted(totals.items(), key=lambda x: -x[1])


def bars(selected, top):
    ranked = ranked_langs(selected)
    total = sum(n for _, n in ranked)
    if not total:
        return ["(none yet)"]
    rows = ranked[:top]
    rest = sum(n for _, n in ranked[top:])
    if rest:
        rows.append(("other", rest))
    lines = []
    for name, n in rows:
        pct = n * 100 / total
        filled = round(pct / 100 * BAR_WIDTH)
        lines.append(f"{name:<11}<b>{'█' * filled}</b>{'░' * (BAR_WIDTH - filled)} {pct:5.1f}%")
    return lines


def split_repos():
    all_repos = repos()
    mine = [r for r in all_repos if AI_TOPIC not in r["topics"]]
    ai = [r for r in all_repos if AI_TOPIC in r["topics"]]
    return mine, ai


def languages():
    mine, ai = split_repos()
    lines = ["(written by me)"] + bars(mine, TOP_LANGS) + [f"({AI_TOPIC})"] + bars(ai, TOP_LANGS)
    return "\n" + "\n".join(lines)


def grouped():
    groups = {g: [] for g in GROUPS}
    for repo in sorted(repos(), key=lambda r: r["created_at"], reverse=True):
        group = next((g for g in GROUPS[1:] if g in repo["topics"]), "own")
        if len(groups[group]) < MAX_REPOS:
            groups[group].append(repo)
    return {g: rs for g, rs in groups.items() if rs}


def projects():
    groups = grouped()
    lines = []
    for gi, (group, rs) in enumerate(groups.items()):
        last_group = gi == len(groups) - 1
        lines.append(("└── " if last_group else "├── ") + f"{group}/")
        pad = "    " if last_group else "│   "
        for ri, repo in enumerate(rs):
            last = ri == len(rs) - 1
            url = f"https://github.com/{USER}/{repo['name']}"
            lines.append(f'{pad}{"└── " if last else "├── "}<a href="{url}">{repo["name"]}</a>')
            desc = textwrap.wrap(SHORT.get(repo["name"]) or repo["description"] or "", DESC_WIDTH) if DESC_LINES else []
            if len(desc) > DESC_LINES:
                desc = desc[:DESC_LINES]
                desc[-1] = desc[-1][:DESC_WIDTH - 1].rstrip(" ,.") + "…"
            lines += [pad + ("    " if last else "│   ") + html.escape(d) for d in desc]
    return "\n" + "\n".join(lines)


def bar(title, width):
    title = f"▸ {title} " if title else ""
    return f"<b>{title}{'─' * (width - len(title))}</b>"


def orgs_lines(orgs):
    if not orgs:
        return []
    lines = ["<b>~/orgs</b>"]
    for i, org in enumerate(orgs):
        last = i == len(orgs) - 1
        lines.append(("└── " if last else "├── ") + f'<a href="{org["url"]}">{html.escape(org["name"])}</a>')
        if org.get("desc"):
            lines.append(("    " if last else "│   ") + html.escape(org["desc"]))
    return lines


def grid(proj, langs, orgs, building):
    projects_cell = "<b>~/projects</b>" + proj
    if orgs:
        # an empty <b></b> instead of a blank line: a blank line would end the table
        projects_cell += "\n<b></b>\n" + "\n".join(orgs)
    rows = f"""  <tr>
    <td>
<pre>
{bar("projects", 37)}
</pre>
    </td>
    <td>
<pre>
{bar("languages", 56)}
</pre>
    </td>
  </tr>
  <tr>
    <td valign="top">
<pre>
{projects_cell}
</pre>
    </td>
    <td valign="top">
<pre>
<b>$ top-languages</b>{langs}
</pre>
    </td>
  </tr>
"""
    if building:
        rows += f"""  <tr>
    <td colspan="2">
<pre>
{bar("currently building", 98)}
</pre>
    </td>
  </tr>
  <tr>
    <td colspan="2">
<pre>
{html.escape(building)}
</pre>
    </td>
  </tr>
"""
    rows += f"""  <tr>
    <td colspan="2">
<pre>
{bar("", 98)}
</pre>
    </td>
  </tr>
</table>"""
    return rows


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def previews(config):
    # short text after each section title, taken from the same data the sections show
    repo_count = sum(len(rs) for rs in grouped().values())
    parts = [plural(repo_count, "repo")]
    if config.get("orgs"):
        parts.append(plural(len(config["orgs"]), "org"))
    mine, _ = split_repos()
    langs = [name.lower() for name, _ in ranked_langs(mine)[:PREVIEW_LANGS]]
    building = config.get("building", "").split(" - ")[0].strip()
    return {
        "projects": ", ".join(parts),
        "languages": ", ".join(langs),
        "currently building": building,
    }


def rule(text, width, fill_left=False):
    # a line of exactly `width` characters: the text, then dashes (or dashes, then the text)
    dashes = "─" * max(width - len(text) - 1, 3)
    return f"{dashes} {text}" if fill_left else f"{text} {dashes}"


def section(title, preview, lines, width):
    # a section that opens and closes on click; it starts closed
    head = html.escape(rule(f"{title} · {preview}" if preview else title, width))
    body = "\n".join(line if line else "<b></b>" for line in lines)
    return f"""<details>
<summary><b><samp>{head}</samp></b></summary>
<pre>
{body}
</pre>
</details>"""


def column(proj, langs, orgs, building, preview):
    # one cell across the whole table, under the picture and the neofetch box
    width = COLUMN_WIDTH
    project_lines = ["<b>~/projects</b>" + proj]
    if orgs:
        project_lines += [""] + orgs
    sections = [
        section("projects", preview.get("projects"), project_lines, width),
        section("languages", preview.get("languages"), ["<b>$ top-languages</b>" + langs], width),
    ]
    if building:
        sections.append(section("currently building", preview.get("currently building"), [html.escape(building)], width))
    body = "\n".join(sections)
    # two spaces stand in for the arrow of the sections, so the footer lines up with them
    updated = datetime.now(ZoneInfo(TIMEZONE)).strftime("%d/%m/%Y")
    footer = "&nbsp;&nbsp;" + rule(f"last updated: {updated}", width, fill_left=True)
    return f"""  <tr>
    <td colspan="2">
{body}
<samp>{footer}</samp>
    </td>
  </tr>
</table>"""


def layout_block(config, proj, langs):
    orgs = orgs_lines(config.get("orgs", []))
    building = config.get("building", "")
    kind = config.get("layout", "grid")
    if kind == "column":
        return column(proj, langs, orgs, building, previews(config))
    if kind != "grid":
        sys.exit(f'unknown layout "{kind}": use "grid" or "column"')
    return grid(proj, langs, orgs, building)


def replace(text, tag, body):
    pattern = re.compile(rf"(<!--{tag}-->).*?(<!--/{tag}-->)", re.S)
    if not pattern.search(text):
        sys.exit(f"marker {tag} not found")
    return pattern.sub(lambda m: f"{m.group(1)}{body}{m.group(2)}", text)


if __name__ == "__main__":
    config = json.load(open(CONFIG, encoding="utf-8"))
    text = open(PATH, encoding="utf-8").read()
    body = layout_block(config, projects(), languages())
    text = replace(text, "LAYOUT", "\n" + body + "\n")
    open(PATH, "w", encoding="utf-8").write(text)
