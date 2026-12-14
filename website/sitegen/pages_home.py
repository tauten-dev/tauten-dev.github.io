"""The home page: what the checker does, three examples and their limits."""

from __future__ import annotations

import json
import re

from . import md
from .common import HEADLINE, install_block
from .errors import BuildError
from .render import esc, inline_md
from .site import Site

PITCH = ("tauten is a Rust linter with different rules for each crate’s role. If a core crate reads the "
         "system clock directly, `cargo tauten check` flags the call and suggests passing in a clock instead.")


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


def _example(anchor: str, label: str, heading: str, intro: str, limit: str, panels: str,
             command: str, details: str) -> str:
    return f"""<section id="{anchor}" class="spread">
<div><p class="eyebrow">{label}</p><h2>{heading}</h2>
<p>{intro}</p><p class="limit"><strong>Limit.</strong> {limit}</p></div>
<div>{panels}
<details class="diagnostic"><summary>View <code>{esc(command)}</code> output</summary>
{details}</details></div></section>"""


def _authority(site: Site) -> str:
    cap = site.captures["check-fixtures"]
    block = cap.block("TAU-A001", "rej-ambient-clock")
    direct = site.snippet_panel("ambient-clock", title="rej-ambient-clock/src/lib.rs", tier="core",
                                marks={block["line"]: block["column"]}, label="A core crate that reads the clock")
    passed = site.snippet_panel("effects-age", title="acc-effects/src/lib.rs", tier="core",
                                label="A core crate that takes the clock as a parameter")
    out = site.capture_panel(cap.name, block["text"], label="Clock diagnostic for rej-ambient-clock")
    return _example(
        "authority", "01 / Crate roles", "Pass in a clock",
        'In <a href="/start/#tiers">Cargo.toml</a>, mark your startup crate as <code>edge</code> and '
        'your library as <code>core</code>. The startup code can pass in the system clock. Your tests '
        'can pass in a clock set to a fixed time instead. The library code stays the same.',
        'These rules check your code. Dependencies can still read the clock directly.',
        f'<figure class="ex">{direct}<p class="then">tauten flags the direct call to <code>now()</code>. '
        f'This next function passes the check because its caller supplies the clock.</p>{passed}</figure>',
        cap.cmd, f'{out}<p class="small muted">{site.src("docs/MAPPING.md")}: {mapping_limit(site)}</p>',
    )


def _effects(site: Site) -> str:
    cap = site.captures["check-fixtures"]
    block = cap.block("TAU-F001", "rej-effects")
    src = site.snippet_panel("effects-load", title="rej-effects/src/lib.rs", tier="core",
                             marks={block["line"]: block["column"]}, label="A function that declares more than it is given")
    return _example(
        "effects", "02 / Effects", "Match the declaration to the inputs",
        'The <code>#[effects(clock)]</code> line tells readers that the function uses a clock. You can do the same for '
        'files. Here, <code>load</code> declares that it can write files, but the caller gives it '
        'a read-only directory.',
        'tauten checks type names in the signature. It doesn’t follow calls into other functions.',
        f'<figure class="ex">{src}<p class="then">Remove <code>fs_write</code> from the declaration. '
        'This crate sets <code>effects = "required"</code>, so tauten treats the mismatch as an error.</p></figure>',
        cap.cmd, site.capture_panel(cap.name, block["text"], label="Effects diagnostic for load"),
    )


def _proof(site: Site) -> str:
    cap = site.captures["check-proofs-subsume"]
    chunks = cap.body.rstrip("\n").split("\n\n")
    first = next((c for c in chunks if c.startswith("subsumed[TAU-N001]") and "lib.rs:8:" in c), None)
    kept = next((c for c in chunks if c.startswith("error[TAU-N001]") and "lib.rs:21:" in c), None)
    if not first or not kept:
        raise BuildError("capture check-proofs-subsume no longer has the blocks the home page shows")
    out = site.capture_panel(cap.name, f"{first}\n\n{kept}", title=f"$ {esc(cap.cmd)} (two excerpts)",
                             label="One arithmetic finding for each function")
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
        "proofs", "03 / Optional proofs", "Show why the arithmetic is safe",
        'What about code that needs no clock or files? Put pure calculations in a <code>kernel</code> crate. '
        'tauten flags unchecked arithmetic there. You can use <a href="/proofs/">a Lean proof</a> to '
        'show that a function never fails.',
        'The check reads a separate proof record. It doesn’t run Lean or prove the whole crate.',
        f'<figure class="ex">{src}<p class="then">The proof for <code>add_capped</code> covers every input, '
        'so tauten accepts the arithmetic. The proof for <code>double</code> failed its audit, '
        'so the error stays.</p></figure>',
        cap.cmd, f'{out}<p class="then">The result for <code>add_capped</code> is called '
        f'<em>subsumed</em>. This is the theorem that covers it:</p>{thm}'
        f'<p>Audit result for <code>double</code>: <code>{esc(double["outcome"])}</code>. '
        f'“{esc(double["detail"])}.”</p><p class="small muted">{site.src("docs/STATUS.md")}: '
        + inline_md(gap(site, "tauten trusts the project's gate output")) + '</p>',
    )


def build(site: Site) -> None:
    gh = f"https://github.com/{site.config['repository']}/tree/{site.ref}/fixtures"
    prov = (f'<a href="{gh}">Fixtures</a>' if site.repo_public else "Fixtures") + \
        f" and output from tauten@<code>{site.short}</code>."
    drawing = (site.root / "website/assets/plumb.svg").read_text()
    rv = site.data.workspace["workspace"]["package"]["rust-version"]
    body = f"""<div class="wide home">
<section class="hero"><div>
<p class="eyebrow">Cargo checks for you and your coding agent</p>
<h1>{HEADLINE}</h1>
<p class="pitch">{inline_md(PITCH)}</p>
<div class="actions"><a class="button" href="/start/#trial">Try it read-only <span aria-hidden="true">→</span></a>
<span>Rust {rv}+ with Clippy</span></div>
{install_block(site, compact=True)}
</div>{drawing}</section>
<section class="spread overview" id="does"><div><h2>What the full check reports</h2></div>
<p>The <a href="/start/#trial">read-only trial</a> checks your workspace structure without editing manifests.
The <a href="/start/#check">full check</a> also runs the Rust compiler and Clippy. You can use it without Lean.</p></section>
{_authority(site)}
{_effects(site)}
{_proof(site)}
<section class="spread" id="does-not"><div><p class="eyebrow">Limits</p><h2>What a clean check means</h2>
<p class="small muted">{prov}</p></div>
<div><p>The code passed the rules that ran, apart from any errors you accepted in a <a href="/start/#adopt">baseline</a>. Dependencies, <code>unsafe</code>
code and FFI can still access the system directly. Only the listed theorems are proved, and those proofs rely
on Charon, Aeneas and Lean.</p>
<p><a href="/status/">Known gaps and benchmark results</a></p>
<p class="next"><a href="/start/">Get started</a> · <a href="/proofs/">Proofs</a> · <a href="/rules/">All {len(site.data.rules)} rules</a></p>
</div></section>
</div>"""
    site.add("/", "tauten: a Cargo tool for checking Rust code by crate", PITCH.replace("`", ""), body, full_title=True)
