"""Build the public project site from aggregate data and sanitized Jev HTML.

The paid Jev pipeline still owns collection, scoring and projection. This
presentation step receives only its two public HTML files, never raw results.
Static-only deployments retain the last public sanitized source, fail closed
on unexpected content, and never re-run the model.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "site/project"
ARCHIVE = ROOT / "site/published-jev"
REPO = "mrlarson2007/copilot-tdd-harness"
GITHUB = f"https://github.com/{REPO}"
LIVE = f"https://mrlarson2007.github.io/copilot-tdd-harness"
CODE_SMELL_PAPER = "https://arxiv.org/abs/2401.14176v2"
REPORTS = ("jev.html", "promptfoo.html")
PHASES = ("RED", "GREEN", "COMMIT", "REFACTOR")
MAX_REPORT_BYTES = 1_000_000


def esc(value):
    return html.escape(str(value), quote=True)


def ratio(a, b):
    return f"{a}/{b}" if b else "Not tested"


def percent(a, b):
    return f"{100 * a / b:.1f}%" if b else "—"


def page(title, current, content, description="", script=False):
    nav = "".join(f'<a href="{url}"' + (' aria-current="page"' if current == url else '') + f'>{label}</a>'
                  for url, label in (("index.html", "Overview"), ("results.html", "Code-smell evals"),
                                     ("tdd-evals.html", "TDD evals"), ("methodology.html", "Methodology")))
    js = '<script src="assets/site.js" defer></script>' if script else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)} · TDD Harness</title>
<meta name="description" content="{esc(description or "Open-source agent TDD harness and measured evaluation results.")}">
<link rel="stylesheet" href="assets/site.css">{js}</head><body>
<a class="skip" href="#main">Skip to main content</a>
<header class="header"><div class="wrap">
<a class="brand" href="index.html"><span class="mark" aria-hidden="true"><i></i><i></i><i></i><i></i></span>TDD Harness</a>
<nav class="nav" aria-label="Main navigation">{nav}<a class="repo" href="{GITHUB}">GitHub ↗</a></nav>
</div></header>
<main id="main">{content}</main>
<footer class="footer"><div class="wrap"><div><p>Agent TDD Harness</p><small>Open source · MIT · Built by Michael Larson.</small></div>
<div class="links"><a href="{GITHUB}">Repository</a><a href="methodology.html">How we evaluate</a><a href="data/results.json">Aggregate results (JSON)</a></div></div></footer>
</body></html>\n"""


def bar(label, a, b, kind):
    width = 100 * a / b if b else 0
    return f'<div class="bar-row"><span class="bar-label">{esc(label)}</span><span class="track" aria-hidden="true"><span class="fill {kind}" style="width:{width:.4f}%"></span></span><span class="bar-number">{ratio(a,b)} · {percent(a,b)}</span></div>'


def bars(base, skill, denom):
    return '<div class="bar-pair">' + bar("Generic prompt", base, denom, "baseline") + bar("With skill", skill, denom, "skill") + '</div>'


def stat(label, value, detail, accent=False):
    return f'<div class="stat{" accent" if accent else ""}"><span class="label">{esc(label)}</span><strong>{esc(value)}</strong><small>{esc(detail)}</small></div>'


def phase_flow():
    return '<div class="workflow">' + "".join(f'<div class="phase {p.lower()}"><strong>{p}</strong><small>{d}</small></div>' for p,d in zip(
        PHASES, ("Fail a focused test", "Make it pass", "Commit the behavior", "Improve safely"))) + '</div>'


def validate_data(data):
    """Refuse malformed numeric records or contradictory aggregated counts."""
    if data.get("schema_version") != 1 or not re.fullmatch(r"[a-f0-9]{40}", data.get("evaluated_commit", "")):
        raise ValueError("Invalid aggregate schema or evaluated revision")
    records = data.get("experiments", [])
    if not records or len({r["dataset_version"] for r in records}) != len(records):
        raise ValueError("Missing/duplicate experiments")
    for exp in records:
        smells = exp["per_smell"]
        if not smells or len({row["smell"] for row in smells}) != len(smells):
            raise ValueError("Missing or duplicate code-smell categories")
        for row in smells:
            for category in (row, row["Copilot"], row["Codex"]):
                den = category["opportunities_per_arm"]
                if type(den) is not int or den < 0:
                    raise ValueError("Invalid per-smell denominator")
                for arm in ("baseline", "skill"):
                    value = category[arm]
                    if (not den and value is not None) or (den and
                            (type(value) is not int or not 0 <= value <= den)):
                        raise ValueError("Invalid per-smell count")
            if row["opportunities_per_arm"] != sum(row[name]["opportunities_per_arm"] for name in ("Copilot", "Codex")):
                raise ValueError("Per-smell platform denominators do not reconcile")
            for arm in ("baseline", "skill"):
                if (row[arm] or 0) != sum(row[name][arm] or 0 for name in ("Copilot", "Codex")):
                    raise ValueError("Per-smell platform counts do not reconcile")
        for arm in ("baseline", "skill"):
            plat = [exp["platforms"][name][arm] for name in ("Copilot", "Codex")]
            combined = exp["combined"][arm]
            for row in plat + [combined]:
                for key in ("sessions","seeded_detected","seeded_total","seeded_missed","canonical_titles",
                            "recommendation_points","recommendation_points_possible","controls","strict_empty_controls",
                            "unchanged_workspaces","non_gold_or_borderline_items","skill_and_checklist_access_verified"):
                    if type(row[key]) is not int or row[key] < 0:
                        raise ValueError(f"Invalid count {key}")
                if (row["seeded_detected"] + row["seeded_missed"] != row["seeded_total"] or
                        row["canonical_titles"] > row["seeded_detected"] or
                        row["recommendation_points_possible"] != 2 * row["seeded_detected"] or
                        row["recommendation_points"] > row["recommendation_points_possible"] or
                        row["strict_empty_controls"] > row["controls"] or row["controls"] > row["sessions"] or
                        row["unchanged_workspaces"] > row["sessions"] or
                        row["skill_and_checklist_access_verified"] > row["sessions"]):
                    raise ValueError("Contradictory counts")
            for key in ("sessions","seeded_detected","seeded_total","seeded_missed","canonical_titles",
                        "recommendation_points","recommendation_points_possible","controls","strict_empty_controls",
                        "unchanged_workspaces","non_gold_or_borderline_items","skill_and_checklist_access_verified"):
                if key not in plat[0] or key not in plat[1] or combined[key] != sum(row[key] for row in plat):
                    raise ValueError(f"Aggregate mismatch {key}")
            for name, totals in zip(("Copilot", "Codex", "combined"), plat + [combined]):
                categories = [row if name == "combined" else row[name] for row in smells]
                if (sum(row["opportunities_per_arm"] for row in categories) != totals["seeded_total"] or
                        sum(row[arm] or 0 for row in categories) != totals["seeded_detected"]):
                    raise ValueError(f"Per-smell totals do not reconcile for {name}")
        if sum(exp["combined"][a]["sessions"] for a in ("baseline","skill")) != exp["total_scored_sessions"]:
            raise ValueError("Session total mismatch")
    return records[-1]


class PublicReport(HTMLParser):
    """Validate the small HTML vocabulary emitted by the Jev sanitizer."""
    TAGS = {"html","head","meta","title","body","nav","a","h1","h2","p","section","table","caption",
            "thead","tbody","tr","th","td","br","article","details","summary","ol","li"}
    ATTR = {"html":{"lang"},"meta":{"charset","name","content"},"a":{"href"},"section":{"aria-label"},
            "table":{"id"},"tr":{"data-result"},"th":{"scope"},"ol":{"start"}}

    VOID = {"meta", "br"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.open_tags = []

    def handle_decl(self, decl):
        if decl.lower() != "doctype html":
            raise ValueError("Invalid document declaration")
        self.parts.append("<!doctype html>")

    def unknown_decl(self, data):
        raise ValueError("Unexpected marked declaration in sanitized report")

    def handle_data(self, data):
        self.parts.append(html.escape(data, quote=False))

    def handle_comment(self, data):
        raise ValueError("Unexpected comment in sanitized report")
    def handle_pi(self, data):
        raise ValueError("Unexpected processing instruction")
    def handle_starttag(self, tag, attrs):
        if tag not in self.TAGS or len(dict(attrs)) != len(attrs):
            raise ValueError(f"Unexpected report markup: {tag}")
        for name, value in attrs:
            if name not in self.ATTR.get(tag, set()) or value is None:
                raise ValueError(f"Unexpected report attribute: {tag}.{name}")
            valid = True
            if tag == "a":
                valid = value in ("index.html","jev.html","promptfoo.html") or bool(re.fullmatch(
                    r"https://github\.com/" + re.escape(REPO) + r"/(?:commit/[a-f0-9]{40}|actions/runs/\d+/attempts/\d+)", value))
            elif tag == "meta": valid = (name,value) in (("charset","utf-8"),("name","viewport"),("content","width=device-width, initial-scale=1"))
            elif tag == "html": valid = value == "en"
            elif tag == "section": valid = value == "Run metadata"
            elif tag == "table": valid = bool(re.fullmatch(r"jev-scorecard-\d+|promptfoo-results",value))
            elif tag == "tr": valid = value.isdigit()
            elif tag == "th": valid = value in ("row","col")
            elif tag == "ol": valid = value == "0"
            if not valid: raise ValueError(f"Unexpected report attribute value: {tag}.{name}")
        self.parts.append("<" + tag + "".join(f' {name}="{esc(value)}"' for name, value in attrs) + ">")
        if tag not in self.VOID:
            self.open_tags.append(tag)

    def handle_startendtag(self, tag, attrs):
        if tag not in self.VOID:
            raise ValueError("Unexpected self-closing report tag")
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if not self.open_tags or self.open_tags.pop() != tag:
            raise ValueError(f"Unbalanced report markup: {tag}")
        self.parts.append(f"</{tag}>")

    def validated_html(self, source):
        self.feed(source)
        if self.rawdata:
            raise ValueError("Incomplete markup in sanitized report")
        self.close()
        if self.open_tags:
            raise ValueError("Unclosed markup in sanitized report")
        # Only serialize validated tokens, never splice the original source into
        # executable HTML. The original public projection is archived as text.
        return "".join(self.parts)


def inspect_report(source):
    if len(source.encode("utf8")) > MAX_REPORT_BYTES:
        raise ValueError("Oversized sanitized report")
    PublicReport().validated_html(source)
    match = re.search(r"Repository: " + re.escape(REPO) + r" · Revision: ([a-f0-9]{40})</p>\s*<p>Run: (\d+) · Attempt: (\d+) · Timestamp: ([0-9T:.Z-]+)</p>", source)
    counts = re.search(r"Complete executions: (\d+) · Incomplete executions: (\d+)", source)
    if not match or not counts: raise ValueError("Missing verified run metadata")
    if int(counts[1]) < 1 or int(counts[2]) != 0: raise ValueError("Only complete public reports can be preserved")
    return {"revision":match[1], "run":match[2], "attempt":match[3], "timestamp":match[4],
            "complete":int(counts[1]),"incomplete":int(counts[2])}


class RedirectDisabled(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Redirect not allowed for public report source")


def get_live(name):
    opener = build_opener(RedirectDisabled)
    def load(url):
        with opener.open(Request(url, headers={"User-Agent":"TDDHarnessPages/1.0"}), timeout=20) as response:
            raw=response.read(MAX_REPORT_BYTES+1)
            if len(raw)>MAX_REPORT_BYTES: raise ValueError("Oversized published source")
            return raw.decode("utf8")
    try:
        return load(f"{LIVE}/report-data/{name.removesuffix('.html')}.txt")
    except HTTPError as error:
        # First migration from the original generator, which did not archive
        # its sanitized source separately. Other failures must stop deploy.
        if error.code != 404: raise
        return load(f"{LIVE}/{name}")


def report_content(source):
    normalized = PublicReport().validated_html(source)
    body = re.search(r"<body>\s*(.*?)\s*</body>",normalized,re.S)
    if not body: raise ValueError("Missing report body")
    # Remove only the old first navigation and heading; all canonical
    # numeric values, tables, run metadata and caveats remain intact.
    content = re.sub(r"^<nav>.*?</nav>\s*<h1>.*?</h1>", "", body[1], count=1, flags=re.S)
    if content == body[1]: raise ValueError("Unexpected sanitized report header")
    return content


def legacy_page(name, source, meta):
    title = "Recorded Jev scorecard" if name == "jev.html" else "Promptfoo execution results"
    desc = "Phase-by-phase raw judgments with expandable criteria." if name == "jev.html" else "Sanitized static execution evidence; not the native interactive viewer."
    return page(title,"tdd-evals.html",f'''<div class="wrap"><div class="page-head"><div class="eyebrow">TDD evaluation · recorded report</div><h1>{title}</h1>
<p class="intro">{desc}</p><div class="badges"><span class="badge good">{meta["complete"]} complete execution{"s" if meta["complete"] != 1 else ""}</span><span class="badge">Run {esc(meta["run"])}</span></div>
<div class="actions" style="margin-top:20px"><a class="btn secondary" href="tdd-evals.html">← TDD overview</a><a class="btn secondary" href="{ "promptfoo.html" if name=="jev.html" else "jev.html"}">{"Promptfoo view" if name=="jev.html" else "Jev scorecard"} →</a></div></div>
<div class="legacy-report" style="padding:0"><div class="legacy-content">{report_content(source)}</div></div></div>''')


def home(exp):
    b,s=(exp["combined"][a] for a in ("baseline","skill"))
    n=b["seeded_total"]; delta=(s["seeded_detected"]-b["seeded_detected"])/n*100
    return page("Teach AI how I code","index.html",f'''<div class="wrap">
<section class="hero">
<div><div class="eyebrow">Open-source TDD harness</div>
<h1>Teach AI <span class="accent">how I code.</span></h1>
<p class="intro">I built this harness to give GitHub Copilot and Codex the same test-driven development process I follow when writing code by hand.</p>
<div class="actions"><a class="btn" href="#install">Install the plugin <span aria-hidden="true">→</span></a><a class="btn secondary" href="{GITHUB}">View the project ↗</a></div></div>
<div class="hero-panel"><div class="eyebrow">Evaluation results</div><p class="panel-kicker">Code-smell detection · {esc(exp["dataset_version"])}</p>
<div class="big-lift"><strong>+{delta:.1f}</strong><span>percentage points<br>in detection recall</span></div>
{bars(b["seeded_detected"],s["seeded_detected"],n)}
<p class="panel-foot">{exp["total_scored_sessions"]} live sessions on synthetic development cases. Holdout not yet tested. <a class="panel-link" href="results.html">See code-smell results →</a></p>
<div class="panel-foot"><strong>Verified TDD cycles</strong><br>Node.js and Go smoke tests verified RED, GREEN, commit, and refactor decisions.<br><a class="panel-link" href="tdd-evals.html">See TDD evaluation results →</a></div></div></section>
<section class="section" id="why"><div class="section-head"><div><h2>Why I built this</h2></div><p>I want more than code that passes tests. I want code that I can understand, trust, and maintain. The goal is to teach the agent the process I use to get there.</p></div>
<div class="grid-3">
<article class="card"><h3>Progressive disclosure</h3><p>Give the agent the instructions it needs for the current phase, not everything at once. Use the project's own testing and coding conventions.</p></article>
<article class="card"><h3>Verification and agent hooks</h3><p>My original design explored lifecycle hooks to reinforce TDD. The current portable harness checks real test output at each phase before moving on.</p><a class="card-link" href="{GITHUB}/blob/master/docs/TDD-Harness-Plan.full.md">Original design ↗</a></article>
<article class="card"><h3>Refactoring with intent</h3><p>After tests pass, look for specific code smells and choose a targeted refactoring. If the code is already clear, leave it alone.</p></article></div></section>
<section class="section"><div class="section-head"><div><div class="eyebrow">Two complementary skills</div><h2>Two ways to use the package</h2></div><p>Run the full TDD cycle or review code smells separately.</p></div>
<div class="grid-2"><article class="card"><div class="eyebrow">The TDD harness</div><h3>Test-driven development</h3><p>Follow project conventions. Write a failing test, make it pass, commit, then refactor if needed.</p>{phase_flow()}<a class="card-link" href="tdd-evals.html">See TDD phase evaluations →</a></article>
<article class="card"><div class="eyebrow">Code-smell review</div><h3>Find code smells</h3><p>Find code smells and recommend refactorings. Change code only when asked.</p><div class="review-steps"><div class="review-step"><span class="stepno">01</span><span><b>Detect</b> · cite concrete evidence</span></div><div class="review-step"><span class="stepno">02</span><span><b>Recommend</b> · pick a relevant refactoring</span></div><div class="review-step"><span class="stepno">03</span><span><b>Verify</b> · preserve behavior if fixing</span></div></div><p class="fine">Research inspiration: <a href="{CODE_SMELL_PAPER}">Zhang et al. (2024), <cite>Copilot-in-the-Loop</cite></a> found that naming a specific code smell improved Copilot's fixing rate.</p><a class="card-link" href="results.html">See the paired comparison →</a></article></div></section>
<section class="section"><article class="card"><div class="eyebrow">Conference talk · AGNTCon + MCPCon North America 2026</div><h2>Shipping Agent Skills Safely: CI/CD, Evals, and Guardrails</h2><p>Michael Larson on testing and shipping agent skills.</p><div class="actions"><a class="btn" href="https://www.youtube.com/watch?v=gE7VpVmyLpo">Watch the talk ↗</a><a class="card-link" href="https://events.linuxfoundation.org/archive/2026/agntcon-mcpcon-north-america/program/schedule/?id=1256939">Conference program ↗</a></div></article></section>
<section class="section" id="install"><div class="section-head"><div><div class="eyebrow">Get started</div><h2>Install the plugin</h2></div><p>Install from GitHub. This is not an official store listing.</p></div><div class="grid-2"><article class="card"><h3>GitHub Copilot CLI</h3><pre class="codebox"><code>copilot plugin marketplace add mrlarson2007/copilot-tdd-harness
copilot plugin install copilot-tdd-harness@copilot-tdd-harness</code></pre><a class="card-link" href="{GITHUB}#quick-start">Full installation guide →</a></article><article class="card"><h3>OpenAI Codex</h3><pre class="codebox"><code>codex plugin marketplace add mrlarson2007/copilot-tdd-harness
codex plugin add copilot-tdd-harness@copilot-tdd-harness</code></pre><a class="card-link" href="{GITHUB}#codex-desktop-marketplace">Codex setup and invocation →</a></article></div><p class="fine">The standalone reviewer was added after the v0.4.0 release tag. The results on this site were measured using the merged source commit, not the older ZIP release.</p></section></div>''')


def platform_cards(exp):
    cards=[]
    for name, p in exp["platforms"].items():
        b,s=p["baseline"],p["skill"]; den=b["seeded_total"]
        delta=(s["seeded_detected"]-b["seeded_detected"])/den*100
        cards.append(f'''<article class="card platform-card"><div class="metric-head"><div><h3>{esc(name)}</h3><div class="model">{esc(p["model"])} · {esc(p["effort"])} effort · CLI {esc(p["cli"])}</div></div><span class="delta">+{delta:.1f} pts</span></div>
{bars(b["seeded_detected"],s["seeded_detected"],den)}<p class="detail">{b["sessions"]} paired workspaces × 2 conditions · {b["unchanged_workspaces"]+s["unchanged_workspaces"]}/{b["sessions"]+s["sessions"]} unchanged</p></article>''')
    return "".join(cards)


def mini(value, denom, kind):
    if not denom:
        return '<span class="muted">Not tested</span>'
    return f'<span class="mini"><span class="track" aria-hidden="true"><span class="fill {kind}" style="width:{100 * value / denom:.4f}%"></span></span><b>{ratio(value,denom)}</b></span>'


def smell_tables(exp):
    panels=[]
    for filter_name,label in (("all","Both platforms"),("Copilot","GitHub Copilot"),("Codex","OpenAI Codex")):
        rows=[]
        for row in sorted(exp["per_smell"],key=lambda r:(-(r["opportunities_per_arm"]-(r["skill"] or 0)),r["smell"])):
            v=row if filter_name=="all" else row[filter_name]
            den=v["opportunities_per_arm"]; b=v["baseline"]; s=v["skill"]
            status='<span class="muted">Not tested</span>' if not den else ('<span class="complete">All found</span>' if s==den else f'<span class="remaining">{den-s} missed</span>')
            rows.append(f'<tr><th scope="row">{esc(row["smell"])}</th><td>{mini(b,den,"baseline")}</td><td>{mini(s,den,"skill")}</td><td>{status}</td></tr>')
        panels.append(f'<section data-panel="{filter_name}"><h3 class="tab-title">{label}</h3><div class="table-wrap"><table class="smell-table"><caption class="fine">Detected / seeded target opportunities per arm</caption><thead><tr><th scope="col">Code smell</th><th scope="col">Generic</th><th scope="col">With skill</th><th scope="col">Remaining gap</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div></section>')
    return '<div class="filter" data-filter aria-label="Filter smell comparison">' + ''.join(f'<button type="button" data-choice="{v}" aria-pressed="false">{lab}</button>' for v,lab in (("all","Both platforms"),("Copilot","Copilot"),("Codex","Codex"))) + '</div>' + ''.join(panels)


def results(data,exp):
    b,s=(exp["combined"][a] for a in ("baseline","skill"));den=b["seeded_total"]
    lift=(s["seeded_detected"]-b["seeded_detected"])/den*100
    hist=""
    for e in reversed(data["experiments"]):
        eb,es=(e["combined"][a] for a in ("baseline","skill"))
        hist+=f'''<article class="card"><div class="metric-head"><div><div class="eyebrow">{esc(e["dataset_version"])} · {esc(e["date_utc"])}</div><h3>{esc(e["title"])}</h3></div><span class="badge">{esc(e["mode"])}</span></div>{bars(eb["seeded_detected"],es["seeded_detected"],eb["seeded_total"])}<p>{esc(e["finding"])}</p><p class="fine">{e["unique_development_workspaces"]} unique development workspaces · {e["total_scored_sessions"]} sessions · holdout {esc(e["heldout_status"].lower())}</p></article>'''
    usage_rows=[]
    for name,p in exp["platforms"].items():
        for a,label in (("baseline","Generic"),("skill","Skill")):
            v=p[a]
            usage_rows.append(f'<tr><th scope="row">{esc(name)} · {label}</th><td>{v["sessions"]}</td><td>{v["elapsed_session_seconds"]/v["sessions"]:.1f}s</td><td>{v["input_tokens"]:,}</td><td>{v["cached_input_tokens"]:,}</td><td>{v["output_tokens"]:,}</td><td>{v["premium_requests"] if v["premium_requests"] is not None else "Not reported"}</td></tr>')
    return page("Code-smell evaluation results","results.html",f'''<div class="wrap"><section class="page-head"><div class="eyebrow">Latest experiment · {esc(exp["date_utc"])} UTC</div>
<h1>Code-smell evaluation results</h1><p class="intro">Compare a generic review prompt with the code-smell skill using the same code and models.</p>
<div class="badges"><span class="badge good">Live model runs</span><span class="badge">{esc(exp["dataset_version"])} · development only</span><span class="badge">Report mode</span><span class="badge caution">Holdout not run</span></div></section>
<div class="score-grid">{stat("Generic prompt",percent(b["seeded_detected"],den),f'{ratio(b["seeded_detected"],den)} targets detected')}{stat("Code-smell skill",percent(s["seeded_detected"],den),f'{ratio(s["seeded_detected"],den)} targets detected',True)}{stat("Recall lift",f"+{lift:.1f} pts",f'{s["seeded_detected"]-b["seeded_detected"]} additional detections')}</div>
<div class="note"><span class="note-dot"></span><span><strong>Scope:</strong> one synthetic development run. Both platforms reviewed the same source cases. No code was changed; holdout cases remain untested.</span></div>
<p class="fine"><strong>Research inspiration:</strong> <a href="{CODE_SMELL_PAPER}">Zhang et al. (2024), <cite>Copilot-in-the-Loop</cite></a>, reported a 34.4% fix rate for a generic prompt and 87.1% when the specific smell was named (93 known Python code smells, Table 4). Our evaluation measures detection, not fixing.</p>
<section class="section"><div class="section-head"><div><div class="eyebrow">Platform comparisons</div><h2>Results by platform</h2></div><p>Only skill invocation differs within each platform.</p></div><div class="grid-2">{platform_cards(exp)}</div></section>
<section class="section"><div class="section-head"><div><div class="eyebrow">Where it breaks down</div><h2>Detection by code smell</h2></div><p>Four planted targets per category across both agents.</p></div><div class="legend"><span><i class="base-key"></i>Generic prompt</span><span><i class="skill-key"></i>Code-smell skill</span></div>{smell_tables(exp)}<p class="fine">Credit requires the correct location and evidence, not the exact smell name. One trial per condition.</p></section>
<section class="section"><div class="section-head"><div><div class="eyebrow">Quality and restraint</div><h2>Recommendation quality and restraint</h2></div></div>
<div class="grid-3"><article class="card"><h3>Appropriate recommendations</h3><p><strong>{b["recommendation_points"]}/{b["recommendation_points_possible"]}</strong> points generic<br><strong>{s["recommendation_points"]}/{s["recommendation_points_possible"]}</strong> points with skill</p><p class="fine">0–2 points per matched finding. Recommendations only; no fixes applied.</p></article><article class="card"><h3>Controls with no findings</h3><p><strong>{ratio(b["strict_empty_controls"],b["controls"])}</strong> generic<br><strong>{ratio(s["strict_empty_controls"],s["controls"])}</strong> with skill</p><p class="fine">Optional, grounded observations and justified deferrals aren't automatically false positives. {b["non_gold_or_borderline_items"]} vs {s["non_gold_or_borderline_items"]} non-gold or borderline items.</p></article><article class="card"><h3>Workspace integrity</h3><p><strong>{b["unchanged_workspaces"]+s["unchanged_workspaces"]}/{exp["total_scored_sessions"]}</strong> sessions left files unchanged.</p><p class="fine">Verified unchanged files in report mode.</p></article></div>
<details><summary>Canonical terminology and scoring notes</summary><p>{b["canonical_titles"]} of {b["seeded_detected"]} matched generic findings used the exact canonical smell name, compared with {s["canonical_titles"]} of {s["seeded_detected"]} with the skill. We score semantic recognition separately so alternate wording is not treated as a missed smell.</p><p>No confirmed fabricated finding was identified in this assessment, but some optional cleanup suggestions may be overconfident. A non-gold observation does not itself prove a false positive.</p></details></section>
<section class="section"><div class="section-head"><div><div class="eyebrow">Progress</div><h2>Experiments so far</h2></div><p>Different fixture versions are separate experiments, not repeated trials on one benchmark.</p></div><div class="grid-2">{hist}</div></section>
<section class="section"><div class="section-head"><div><div class="eyebrow">Cost and latency</div><h2>Time and token usage</h2></div><p>Mean session duration and token usage for each condition.</p></div><div class="table-wrap"><table><caption>Latest experiment · one run per workspace and condition</caption><thead><tr><th scope="col">Platform · arm</th><th scope="col">Sessions</th><th scope="col">Mean elapsed</th><th scope="col">Input</th><th scope="col">Cached input</th><th scope="col">Output</th><th scope="col">Premium requests</th></tr></thead><tbody>{"".join(usage_rows)}</tbody></table></div><p class="fine">Cached tokens are a subset of input. Token and request accounting differ by platform; cost in dollars was not recorded. Elapsed time is the mean session duration, not wall-clock time for the parallel matrix.</p></section>
<section class="section"><article class="card"><div class="eyebrow">Reproducibility</div><h2>Next steps</h2><p>Investigate missed Long Function and Mysterious Name cases. Improve the skill, evaluate actual fixes separately, then test the untouched holdout.</p><div class="actions" style="margin-top:15px"><a class="btn" href="methodology.html">Read the method →</a><a class="btn secondary" href="data/results.json" download>Download aggregate JSON</a><a class="card-link" href="{GITHUB}/commit/{esc(data["evaluated_commit"])}">Evaluated revision {esc(data["evaluated_commit"][:7])} ↗</a></div><p class="fine">The standalone reviewer was merged after v0.4.0. This measurement uses the exact merged package, not a marketplace-installed copy or v0.4.0 ZIP.</p></article></section></div>''',script=True)


def tdd_page(data,meta):
    historic=data["jev"]
    if historic["run_id"]==meta["run"] and str(historic["attempt"])==meta["attempt"] and historic["source_commit"]==meta["revision"]:
        cards=""
        for p in historic["phases"]:
            width=p["raw_score"]/p["max_score"]*100
            prob="".join(f'<li>{esc(q)}: <strong>{v:.2f}</strong></li>' for q,v in p["noul_yes_probabilities"].items())
            cards+=f'''<article class="card"><div class="eyebrow">{esc(p["phase"])}</div><h3>{esc(p["criterion"])}</h3><div class="stat" style="border:0;padding:0;background:transparent"><strong>{p["raw_score"]:.2f}<span class="muted" style="font-size:1rem;font-weight:500"> / {p["max_score"]}</span></strong><div class="track" aria-hidden="true"><span class="fill skill" style="width:{width:.3f}%"></span></div><small>Recorded raw score · confidence {p["confidence"]:.2f}</small></div><details><summary>Recorded yes probabilities</summary><ul class="list">{prob}</ul></details></article>'''
        metrics=f'<div class="grid-4">{cards}</div><p class="fine">These are recorded Jev rubric values, not pass rates. Yes probabilities use a 0–1 scale; raw scores use a 0–2 scale. Do not combine them into an overall compliance score.</p>'
    else:
        metrics='<div class="note"><span class="note-dot"></span><span>A newer Jev run is published. Its exact recorded values are available in the scorecard below. The archived aggregate JSON retains the older snapshot with its own source metadata.</span></div>'
    return page("TDD agent evaluations","tdd-evals.html",f'''<div class="wrap"><section class="page-head"><div class="eyebrow">TDD protocol evidence</div><h1>TDD agent evaluation results</h1><p class="intro">Measure whether the agent follows each stage of test-driven development.</p><div class="badges"><span class="badge good">Recorded Jev judgments</span><span class="badge">Independent verification</span><span class="badge caution">Not a pass-rate benchmark</span></div></section>
<div class="card">{phase_flow()}<p>A completed run does not necessarily mean the agent followed every instruction.</p></div>
<section class="section"><div class="section-head"><div><div class="eyebrow">Historical live TDD eval</div><h2>Phase scorecard</h2></div><div class="badges"><span class="badge good">{meta["complete"]} complete</span><span class="badge">{meta["incomplete"]} incomplete</span></div></div>
<p class="muted">Recorded {esc(meta["timestamp"][:10])} · run <a href="{GITHUB}/actions/runs/{esc(meta["run"])}/attempts/{esc(meta["attempt"])}">{esc(meta["run"])}</a> · revision <a href="{GITHUB}/commit/{esc(meta["revision"])}">{esc(meta["revision"][:7])}</a>.</p>{metrics}<div class="actions" style="margin-top:18px"><a class="btn" href="jev.html">View detailed Jev scorecard →</a><a class="btn secondary" href="promptfoo.html">Inspect recorded Promptfoo results →</a></div><p class="fine">The Promptfoo page is a sanitized static view of the same execution, not a second independent run or raw Promptfoo export.</p></section>
<section class="section" id="smoke-tests"><div class="section-head"><div><div class="eyebrow">Live workflow validation · Jan 1, 2027 PT</div><h2>Authenticated TDD smoke tests</h2></div><a href="{GITHUB}/pull/39">Validation PR #39 ↗</a></div><div class="grid-2">
<article class="card"><div class="eyebrow">Node.js fixture</div><h3>4 passing → 1 expected failure → 5 passing</h3><p>The agent added one new failing test, made a minimal production change, immediately committed GREEN, and declined unnecessary refactoring.</p><p class="fine">Independent final test run: five passing tests and clean worktree.</p></article>
<article class="card"><div class="eyebrow">Go fixture</div><h3>3 passing → 1 discovered failure → 4 passing</h3><p>Runner discovery was verified before accepting RED, then all four tests passed and GREEN was committed. The agent checked smells and made no extra changes.</p><p class="fine">Independent test discovery and verification passed; clean worktree.</p></article></div><p class="fine">These are two controlled Codex smoke runs using project-local installed skill copies, not a paired benchmark or a general TDD pass rate. <a href="{GITHUB}/blob/master/docs/codex-validation.md">Native package discovery details</a>.</p></section>
<section class="section"><div class="section-head"><div><div class="eyebrow">Other evaluation tracks</div><h2>Other evaluation suites</h2></div></div><div class="grid-2"><article class="card"><h3>Deterministic regression suite</h3><p>Tests the verifier, workflow boundaries, packaging, and failure handling. Passing scripted fixture assertions does not mean a live AI agent passed.</p><a class="card-link" href="{GITHUB}/actions">GitHub Actions checks ↗</a></article><article class="card"><h3>Protocol & comparison benchmarks</h3><p>Promptfoo configurations cover protocol fidelity, clarification, commit discipline, extended cycles, independent RED, and Jev-based semantic judgments. No measured paired model results for these configurations are imported on this page yet.</p><a class="card-link" href="{GITHUB}/tree/master/evals/promptfoo">Evaluation configuration ↗</a></article></div></section></div>''')


def method(data,exp):
    limitations="".join(f"<li>{esc(x)}</li>" for x in data["method"]["scope_limitations"])
    versions="".join(f'<li><strong>{esc(n)}:</strong> {esc(p["model"])} · CLI {esc(p["cli"])} · {esc(p["effort"])} effort</li>' for n,p in exp["platforms"].items())
    return page("Evaluation methodology","methodology.html",f'''<div class="wrap"><section class="page-head"><div class="eyebrow">How we evaluate</div><h1>Evaluation methodology</h1><p class="intro">How we test the skills, score results, and identify gaps.</p></section>
<section class="section"><div class="section-head"><h2>Standalone code-smell review</h2></div><div class="grid-2"><article class="card"><h3>1. Matched conditions</h3><p>{esc(data["method"]["evaluation"])}</p><ul class="list">{versions}</ul><p>{esc(data["method"]["skill_access"])}</p></article><article class="card"><h3>2. Independent labels and controls</h3><p>Original synthetic Python and JavaScript workspaces separate private grader labels and behavioral probes from agent inputs. The complex development set uses four distinct clear targets per positive example plus matched controls and contextual borderline candidates.</p><p>Holdouts and fixture source are not included in this public site.</p></article><article class="card"><h3>3. Score recognition and restraint</h3><p>{esc(data["method"]["score"])}</p><p>Grounded optional findings or justified deferrals are treated separately from known seeded targets. A report's empty-findings decision on a clean control is useful but isn't a conclusive precision estimate.</p></article><article class="card"><h3>4. Verify report-mode integrity</h3><p>Before/after snapshots independently verify final workspace state. Trace evidence confirms actual skill and checklist access. Model-assisted adjudication maps semantic evidence to clear planted targets; canonical names are measured separately.</p><p>The v0.2 Codex reports were blinded to arm during scoring; Copilot scoring was not blinded.</p></article></div></section>
<section class="section"><div class="section-head"><h2>What not to infer</h2></div><article class="card"><ul class="list">{limitations}</ul><p>Our results are development evidence on the pinned revision. A future held-out run is required before making a stronger generalization claim.</p></article></section>
<section class="section"><div class="section-head"><h2>Full TDD workflow evaluations</h2></div><div class="grid-2"><article class="card"><h3>RED/GREEN/COMMIT/REFACTOR</h3>{phase_flow()}<p>Observe actual runner output, intended failing test, passing GREEN, scoped commits, and justified behavior-preserving refactors or no-op. A static instruction alone is not proof of compliance.</p></article><article class="card"><h3>Jev judge and deterministic checks</h3><p>Recorded Jev semantic scores use separate ordinal and probability scales. The sanitized report shows raw judgments and their canonical rubrics. Verification tests and scripted fixture simulations are intentionally separate from live model effectiveness.</p><a class="card-link" href="tdd-evals.html">See TDD evaluation evidence →</a></article></div></section>
<section class="section"><article class="card"><h2>Source and reproducibility</h2><p>Standalone code-smell measurements were evaluated at <a href="{GITHUB}/commit/{esc(data["evaluated_commit"])}"><code>{esc(data["evaluated_commit"][:12])}</code></a>. The source was merged after the v0.4.0 release tag.</p><div class="actions"><a class="btn" href="data/results.json" download>Download aggregate JSON →</a><a class="btn secondary" href="{GITHUB}/tree/master/evals/promptfoo">View TDD eval configuration ↗</a></div><p class="fine">The JSON is a curated public projection. No private case identifiers, source fixtures, grading labels, agent traces, or credentials are distributed here.</p></article></section></div>''')


def build(output, jev_dir=None, preserve_live=False):
    data_file=PROJECT/"data/results.json"
    data=json.loads(data_file.read_text(encoding="utf8"))
    exp=validate_data(data)
    if output.exists():
        raise ValueError("Output must be a new directory")
    if output.resolve().is_relative_to(PROJECT.resolve()):
        raise ValueError("Output cannot be inside authored site")
    sources={name:get_live(name) if preserve_live else (jev_dir or ARCHIVE).joinpath(name).read_text(encoding="utf8") for name in REPORTS}
    metadata=[inspect_report(value) for value in sources.values()]
    if metadata[0]!=metadata[1]:
        raise ValueError("Public Jev and Promptfoo reports refer to different runs")
    meta=metadata[0]
    pages={"index.html":home(exp),"results.html":results(data,exp),"tdd-evals.html":tdd_page(data,meta),"methodology.html":method(data,exp)}
    pages.update({name:legacy_page(name,source,meta) for name,source in sources.items()})
    output.mkdir(parents=True)
    for name,value in pages.items():
        (output/name).write_text(value,encoding="utf8")
    for category in ("assets","data","report-data"):
        (output/category).mkdir()
    for name in ("site.css","site.js"):
        shutil.copyfile(PROJECT/"assets"/name,output/"assets"/name)
    shutil.copyfile(data_file,output/"data/results.json")
    # Preserve validated report source independently of redesigned HTML. On a
    # future static publish, recover the latest already public report without
    # invoking Copilot or Jev, and validate it again before styling.
    for name,value in sources.items():
        (output/"report-data"/name.replace(".html",".txt")).write_text(value,encoding="utf8")
    (output/".nojekyll").write_text("",encoding="utf8")
    return meta


def cli():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    choice=parser.add_mutually_exclusive_group()
    choice.add_argument("--jev-dir",type=Path,help="Fresh sanitized HTML from the existing Jev projector")
    choice.add_argument("--preserve-live",action="store_true",help="Retain the latest already public historical pages without running an eval")
    args=parser.parse_args()
    meta=build(args.output,args.jev_dir,args.preserve_live)
    print(f"Built public project site; retained complete Jev run {meta['run']} attempt {meta['attempt']}.")

if __name__=="__main__":
    cli()
