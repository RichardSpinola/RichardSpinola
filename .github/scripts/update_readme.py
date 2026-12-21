"""Refresh the bottom part of README.md: projects, orgs, languages and what I am building.

Reads public data only (GitHub REST API) and rewrites everything between the
<!--LAYOUT--> and <!--/LAYOUT--> markers. The picture and the neofetch box above
the markers stay as they are. Repos are grouped by topic: "ai-assisted"; any
other repo is "own". Archived repos are left out. Language bars are split:
repos written by me vs. "ai-assisted" ones.

Settings live in .github/profile.json:
  layout    "grid"   = boxes in two columns (projects | languages)
            "column" = one box under the top, with sections that open on click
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


def repos():
    data = json.loads(get(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner"))
    return [r for r in data if not r["fork"] and not r["archived"] and r["name"].lower() != USER.lower()]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "readme-updater"})
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com"):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()


def bars(selected, top):
    totals = {}
    for repo in selected:
        for lang, n in json.loads(get(repo["languages_url"])).items():
            totals[lang] = totals.get(lang, 0) + n
    total = sum(totals.values())
    if not total:
        return ["(none yet)"]
    ranked = sorted(totals.items(), key=lambda x: -x[1])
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


def languages():
    all_repos = repos()
    mine = [r for r in all_repos if AI_TOPIC not in r["topics"]]
    ai = [r for r in all_repos if AI_TOPIC in r["topics"]]
    lines = ["(written by me)"] + bars(mine, TOP_LANGS) + [f"({AI_TOPIC})"] + bars(ai, TOP_LANGS)
    return "\n" + "\n".join(lines)


def projects():
    groups = {g: [] for g in GROUPS}
    for repo in sorted(repos(), key=lambda r: r["created_at"], reverse=True):
        group = next((g for g in GROUPS[1:] if g in repo["topics"]), "own")
        if len(groups[group]) < MAX_REPOS:
            groups[group].append(repo)
    groups = {g: rs for g, rs in groups.items() if rs}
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


def section(title, lines, width):
    # a section that opens and closes on click; it starts closed
    head = f"{title} {'─' * (width - len(title) - 1)}"
    body = "\n".join(line if line else "<b></b>" for line in lines)
    return f"""<details>
<summary><b><samp>{head}</samp></b></summary>
<pre>
{body}
</pre>
</details>"""


def column(proj, langs, orgs, building):
    # one cell across the whole table, under the picture and the neofetch box
    width = 96
    project_lines = ["<b>~/projects</b>" + proj]
    if orgs:
        project_lines += [""] + orgs
    sections = [
        section("projects", project_lines, width),
        section("languages", ["<b>$ top-languages</b>" + langs], width),
    ]
    if building:
        sections.append(section("currently building", [html.escape(building)], width))
    body = "\n".join(sections)
    return f"""  <tr>
    <td colspan="2">
{body}
<pre>
{bar("", width + 2)}
</pre>
    </td>
  </tr>
</table>"""


def layout_block(config, proj, langs):
    orgs = orgs_lines(config.get("orgs", []))
    building = config.get("building", "")
    kind = config.get("layout", "grid")
    if kind == "column":
        return column(proj, langs, orgs, building)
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
