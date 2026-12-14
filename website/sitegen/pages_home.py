"""The home page: pitch, install, three examples, what tauten does not do."""

from __future__ import annotations

import json
import re

from . import md
from .common import install_block
from .errors import BuildError
from .render import diag_html, esc, inline_md, panel
from .site import Site

HEADLINE = "Strict Rust.<br>Explicit effects.<br><em>Proofs in Lean.</em>"
PITCH = ("If a function needs the time, pass it a clock. "
         "tauten checks rules like this across your Rust workspace and shows you how to fix violations.")


def mapping_limit(site: Site) -> str:
    """The capability gap, verbatim from the docs/MAPPING.md row."""
    m = re.search(r'Not confinement:.*?never "sandbox"\.', site.data.core.blob("docs/MAPPING.md"))
    if not m:
        raise BuildError("docs/MAPPING.md no longer carries the 'Not confinement' sentence")
    return inline_md(m.group(0))


def gap(site: Site, starts: str) -> str:
    """One Known gaps bullet from docs/STATUS.md, verbatim, as Markdown source."""
    gaps = md.section(site.data.core.blob("docs/STATUS.md"), "Known gaps")
    m = re.search(rf"^- ({re.escape(starts)}.*?)(?=^- |^\n|^#|\Z)", gaps, re.M | re.S)
    if not m:
        raise BuildError(f"Known gaps bullet starting {starts!r} not found")
    return " ".join(m.group(1).split())


def _example(anchor: str, label: str, heading: str, intro: str, panels: str, limit: str) -> str:
    return f"""<section id="{anchor}" class="spread">
<div><p class="eyebrow">{label}</p><h2>{heading}</h2>
<p>{intro}</p><p class="limit"><strong>Limit.</strong> {limit}</p></div>
<div>{panels}</div></section>"""


def _diag(site: Site, text: str, label: str) -> str:
    return panel(diag_html(text, site.rule_ids), caption="$ cargo tauten check", label=label, diag=True)


def _authority(site: Site) -> str:
    block = site.captures["check-fixtures"].block("TAU-A001", "rej-ambient-clock")
    before = site.snippet_panel("ambient-clock", title="rej-ambient-clock/src/lib.rs", tier="core",
                                marks={block["line"]: block["column"]}, label="A core crate that reads the clock")
    after = site.snippet_panel("effects-age", title="acc-effects/src/lib.rs", tier="core",
                               label="A core crate that takes the clock as a parameter")
    out = _diag(site, block["text"], "cargo tauten check output for rej-ambient-clock")
    return _example(
        "authority", "01 / Authority", "Pass the clock in",
        "A core crate can’t read the clock, files or environment directly. An edge crate creates the "
        "capabilities and passes them in as arguments.",
        f'<figure class="ex">{before}{out}<p class="then">With the clock as an argument, '
        f'<code>cargo tauten check</code> reports nothing.</p>{after}</figure>',
        mapping_limit(site) + ' <span class="muted">(docs/MAPPING.md)</span>',
    )


def _effects(site: Site) -> str:
    block = site.captures["check-fixtures"].block("TAU-F001", "rej-effects")
    lines = block["text"].split("\n")
    if not lines[-1].startswith("  = fix: "):
        raise BuildError("TAU-F001 block no longer ends with its fix line")
    shown = diag_html("\n".join(lines[:-1]), site.rule_ids) + '<span class="line elide">  = fix: …</span>'
    src = site.snippet_panel("effects-load", title="rej-effects/src/lib.rs", tier="core",
                             marks={block["line"]: block["column"]}, label="A function that declares more than it is given")
    out = panel(shown, caption="$ cargo tauten check", label="cargo tauten check output for rej-effects", diag=True)
    return _example(
        "effects", "02 / Effects", "Declare what a function can do",
        '<code>#[effects(..)]</code> states what a function may do. tauten compares it with the parameters '
        'and return type. Here a read-only directory cannot grant <code>fs_write</code>. The crate sets '
        '<code>effects = "required"</code>, so the mismatch is an error.',
        f'<figure class="ex">{src}{out}</figure>',
        'Parameter types are classified by name, and the effects of called functions are not seen '
        '(<a href="/rules/tau-f001/">TAU-F001</a>).',
    )


def _proof(site: Site) -> str:
    cap = site.captures["check-proofs-subsume"]
    chunks = cap.body.rstrip("\n").split("\n\n")
    first = next((c for c in chunks if c.startswith("subsumed[TAU-N001]") and "lib.rs:8:" in c), None)
    kept = next((c for c in chunks if c.startswith("error[TAU-N001]") and "lib.rs:21:" in c), None)
    summary = chunks[-1]
    if not first or not kept or not summary.startswith("tauten: "):
        raise BuildError("capture check-proofs-subsume no longer has the blocks the home page shows")
    out = panel(diag_html(first, site.rule_ids) + '<span class="line elide">…</span>'
                + diag_html(kept, site.rule_ids) + '<span class="line"> </span>' + diag_html(summary, site.rule_ids),
                caption=f"$ {esc(cap.cmd)}", label="cargo tauten check output for the proof fixture", diag=True)
    claims = json.loads(site.data.core.blob("fixtures/proofs-subsume/proofs/claims.json"))["claims"]
    double = next(c for c in claims if c["function"] == "double")
    marks = {}
    for c in (first, kept):
        m = re.search(r"lib\.rs:(\d+):(\d+)", c)
        marks[int(m.group(1))] = int(m.group(2))
    src = site.snippet_panel("sub-add-capped", "sub-double", title="sub-kernel/src/lib.rs", tier="kernel",
                             marks=marks, label="Two kernel functions with arithmetic")
    thm = site.snippet_panel("sub-theorem", title="proofs/Proofs/SubKernel.lean", tail="  …",
                             label="The Lean theorem about add_capped")
    return _example(
        "proofs", "03 / Proofs", "Prove a function can’t fail",
        "In a kernel crate, you can prove in Lean that a function never fails. tauten then reports its "
        "arithmetic and indexing findings as subsumed. Without that proof they stay errors.",
        f'<figure class="ex">{src}<p class="then">The theorem about <code>add_capped</code> has no '
        f'hypotheses, so it covers every input.</p>{thm}{out}</figure>'
        f'<p><code>double</code> stays an error. Its claim’s outcome is <code>{esc(double["outcome"])}</code>: '
        f'“{esc(double["detail"])}.”</p>',
        inline_md(gap(site, "tauten trusts the project's gate output")) + ' <span class="muted">(docs/STATUS.md, Known gaps)</span>',
    )


def build(site: Site) -> None:
    gh = f"https://github.com/{site.config['repository']}/tree/{site.ref}/fixtures"
    prov = (f'<a href="{gh}">Fixtures</a>' if site.repo_public else "Fixtures") + \
        f" and output from tauten@<code>{site.short}</code>."
    drawing = (site.root / "website/assets/plumb.svg").read_text()
    rv = site.data.workspace["workspace"]["package"]["rust-version"]
    body = f"""<div class="wide home">
<section class="hero"><div>
<p class="eyebrow">Rust checks for coding agents</p>
<h1>{HEADLINE}</h1>
<p class="pitch">{PITCH}</p>
<div class="actions"><a class="button" href="/start/">Get started <span aria-hidden="true">→</span></a>
<span>Rust {rv}+ with Clippy</span></div>
{install_block(site, compact=True)}
</div>{drawing}</section>
<nav class="journey" id="does" aria-label="On this page">
<a href="#authority">Authority</a><a href="#effects">Effects</a><a href="#proofs">Proofs</a><a href="#does-not">Limits</a>
</nav>
{_authority(site)}
{_effects(site)}
{_proof(site)}
<section class="spread" id="does-not"><div><p class="eyebrow">Limits</p><h2>What tauten doesn’t do</h2>
<p class="small muted">{prov}</p></div>
<div><ul>
<li>It is a discipline for the code you write. Dependencies, <code>unsafe</code> and FFI keep ambient access.</li>
<li>Only the listed theorems are proved. Charon, Aeneas and Lean are trusted.</li>
<li>We measured defect reduction and did not find it. <a href="/status/#benchmark">Status</a>.</li>
</ul>
<p class="next"><a href="/start/">Get started</a> · <a href="/proofs/">Proofs</a> · <a href="/rules/">All {len(site.data.rules)} rules</a></p>
</div></section>
</div>"""
    site.add("/", "tauten: a strict discipline for Rust, with Lean proofs", PITCH, body, full_title=True)
