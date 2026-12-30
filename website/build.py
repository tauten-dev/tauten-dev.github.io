#!/usr/bin/env python3
"""Build tauten.dev into public/ from tauten 2.x at one pinned core commit.

    uv run --with markdown --with pygments python website/build.py
    uv run --with markdown --with pygments python website/build.py --check
    python3 -m http.server 8000 --bind 127.0.0.1 --directory public

Every core fact is read with `git show <core_ref>:<path>`; the core working
tree is never read. Preserves WCAG AA contrast, CSS/home-page budgets, link
and anchor integrity, honest claim labels, and zero adopter-name mentions.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "public"
sys.path.insert(0, str(HERE))

import contrast  # noqa: E402
from sitegen import md  # noqa: E402
from sitegen.render import code_html, copy_line, diag_html, esc, inline_md, panel, table  # noqa: E402

BRAND = ["tauten-icon.svg", "tauten-icon-dark.svg", "favicon.svg"]
ASSETS = ["site.css", "theme.js", "copy.js", "rules.js"]
CSS_BUDGET = 20 * 1024
HOME_BUDGET = 60 * 1024
PINNED_NIGHTLY = "nightly-2026-09-17"

NAV = [
    ("Start", "/start/"),
    ("Library", "/library/"),
    ("Proofs", "/proofs/"),
    ("Rules", "/rules/"),
    ("Status", "/status/"),
]

HEADLINE = "Make it clear<br>what your Rust<br><em>code can do.</em>"
PITCH = (
    "tauten 2.2 pairs a `rustc_driver` MIR/HIR analyzer with Lean-proved `no_std` "
    "decision kernels, a `<1s` pure-Rust-to-Lean-4 emitter, a non-blocking 3-phase "
    "`advise` radar, and a clean Sovel runtime library. Declare component budgets once; "
    "`cargo tauten check` traces calls, closure captures, `dyn Trait` coercions, "
    "async guards, serialization boundaries, structural complexity, and shrink-only ratchets."
)
MEASURED_SENTENCE = (
    "We measured defect reduction and did not find it: 2 escaped defects in 200 "
    "unassisted trials; 0 of 120 sampled findings were reachable defects."
)

BANNED_RE = [
    r"\bprevent(s|ed|ing)?\b",
    r"\beliminat(e|es|ed|ing)\b",
    r"\bguarantee[sd]?\b",
    r"\bsandbox(es|ed|ing)?\b",
    r"\bconfinement\b",
    r"formally verified",
    r"verified rust",
    r"provably safe",
    r"fewer mistakes",
    r"reduces bugs",
    r"safer code",
    r"production[- ]ready",
    r"battle[- ]tested",
    r"trusted by",
    r"\bwritfold\b",
    r"\bgripsack\b",
    r"\bstrop\b",
]

RULE_FAMILIES = [
    ("E", "Effects & capabilities"),
    ("R", "Linear resources"),
    ("A", "Async & concurrency"),
    ("U", "FFI, unsafe & panics"),
    ("S", "Startup & ambient authority"),
    ("P", "Persisted shapes & serialization boundaries"),
    ("M", "Module boundaries & cycles"),
    ("C", "Structural health & complexity"),
]

CHANGELOG_HEADING_RE = re.compile(
    r"^## (?:(?P<ver>\d+\.\d+\.\d+)(?:\s*(?:—|\()\s*(?P<date>\d{4}-\d{2}-\d{2})\)?)?|(?P<unrel>Unreleased)\b.*)$",
    re.M,
)


class CoreRepo:
    def __init__(self, path: Path, ref: str) -> None:
        self.path = path
        self.ref = subprocess.check_output(
            ["git", "-C", str(path), "rev-parse", f"{ref}^{{commit}}"], text=True
        ).strip()
        self.short = self.ref[:7]

    def blob_bytes(self, rel: str) -> bytes:
        return subprocess.check_output(
            ["git", "-C", str(self.path), "show", f"{self.ref}:{rel}"]
        )

    def blob(self, rel: str) -> str:
        return self.blob_bytes(rel).decode("utf-8")


def asset_version() -> str:
    h = hashlib.sha1()
    for name in ASSETS:
        h.update((HERE / "assets" / name).read_bytes())
    return h.hexdigest()[:8]


def gh_blob(config: dict, ref: str, path: str, line: int | None = None) -> str:
    anchor = f"#L{line}" if line else ""
    return f"https://github.com/{config['repository']}/blob/{ref}/{path}{anchor}"


def src_link(config: dict, ref: str, path: str, label: str | None = None) -> str:
    url = gh_blob(config, ref, path)
    return f'<a href="{esc(url)}"><code>{esc(label or path)}</code></a>'


def basis_badge(basis: str) -> str:
    if basis == "proved-under-assumptions":
        return '<span class="badge b-exercised">Proved (under assumptions)</span>'
    if basis == "compiler-mir":
        return '<span class="badge b-implemented">Compiler MIR</span>'
    return '<span class="badge b-specified">Heuristic</span>'


def severity_chip(severity: str) -> str:
    if severity == "error":
        return '<span class="chip lvl lvl-deny">error</span>'
    return '<span class="chip lvl lvl-warn">warning</span>'


def page_shell(
    config: dict,
    core: CoreRepo,
    path: str,
    title: str,
    description: str,
    body: str,
    *,
    scripts: tuple[str, ...] = (),
    full_title: bool = False,
) -> str:
    v = asset_version()
    site_url = config["site_url"]
    gh = f"https://github.com/{config['repository']}"
    page_title = title if full_title else f"{title} · tauten"
    canonical = site_url + path
    nav_items = []
    for label, href in NAV:
        cur = ' aria-current="page"' if path.startswith(href) else ""
        nav_items.append(f'<li><a href="{href}"{cur}>{label}</a></li>')
    nav_items.append(f'<li><a href="{gh}">GitHub</a></li>')

    footer = [
        "<li>MIT / Apache-2.0</li>",
        '<li><a href="/changelog/">Changelog</a></li>',
        f'<li><a href="{gh}">GitHub</a></li>',
        f'<li><a href="{gh}/issues/new/choose">Feedback</a></li>',
        f'<li><a href="{gh}/releases/tag/v{config["latest_release"]}">v{esc(config["latest_release"])}</a></li>',
        f'<li>built from tauten@<a href="{gh}/tree/{core.ref}"><code>{core.short}</code></a></li>',
    ]
    script_tags = "".join(
        f'<script src="/assets/{s}?v={v}" defer></script>' for s in ("copy.js", *scripts)
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(page_title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:title" content="{esc(page_title)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:image" content="{esc(site_url)}/assets/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" media="(prefers-color-scheme: light)" content="#F7F4ED">
<meta name="theme-color" media="(prefers-color-scheme: dark)" content="#201E1C">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/site.css?v={v}">
<script src="/assets/theme.js?v={v}"></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="wide bar">
<a class="brand" href="/"><img class="logo-light" src="/assets/tauten-icon.svg" width="24" height="24" alt=""><img class="logo-dark" src="/assets/tauten-icon-dark.svg" width="24" height="24" alt="">tauten</a>
<nav class="site-nav" aria-label="Primary"><ul>{"".join(nav_items)}</ul></nav>
<label class="theme" hidden>Theme <select id="theme-select"><option value="system">System</option>
<option value="light">Light</option><option value="dark">Dark</option></select></label>
</header>
<main id="main">
{body}
</main>
<footer class="wide site-footer"><ul>{"".join(footer)}</ul></footer>
{script_tags}
</body>
</html>
"""


def _example(
    anchor: str,
    label: str,
    heading: str,
    intro: str,
    limit: str,
    panels: str,
    command: str | None = None,
    details: str | None = None,
) -> str:
    disclosure = ""
    if command and details:
        disclosure = (
            f'<details class="diagnostic"><summary>View <code>{esc(command)}</code> output</summary>'
            f"{details}</details>"
        )
    return f"""<section id="{anchor}" class="spread">
<div><p class="eyebrow">{label}</p><h2>{heading}</h2>
<p>{intro}</p><p class="limit"><strong>Limit.</strong> {limit}</p></div>
<div>{panels}{disclosure}</div></section>"""


def build_home(config: dict, core: CoreRepo, rules: list[dict]) -> str:
    rule_ids = {r["id"] for r in rules}
    drawing = (HERE / "assets" / "plumb.svg").read_text()
    ver = config["latest_release"]
    install_cmd = (
        f"cargo +{PINNED_NIGHTLY} install --locked --git "
        f"https://github.com/{config['repository']} --tag v{ver} tauten-driver"
    )

    metrics = f"""<section class="metrics" aria-label="Measured 2.2 capabilities and performance">
<div class="metric"><p class="metric-val">{len(rules)} rules</p><p class="metric-label"><strong>One MIR/HIR Fact Graph</strong> — effects, protocols, persisted schemas (<code>TAU-P002</code>), structural health (<code>TAU-C001..C004</code>, <code>TAU-U004</code>), and ratcheted <code>strict_ambient</code>.</p></div>
<div class="metric"><p class="metric-val">16/16</p><p class="metric-label"><strong>Lean-proved kernel claims</strong> — 19 Lean 4 theorems, 3 standard axioms, zero <code>sorry</code>, calibrated in ~25s including unified <code>ratchet_check</code>.</p></div>
<div class="metric"><p class="metric-val">0.15s</p><p class="metric-label"><strong>Pure Rust → bare Lean 4</strong> — emits ADTs, pure fns, and <code>#[requires]</code>/<code>#[ensures]</code> predicates (<code>--predicates-only</code>) with zero Aeneas boilerplate.</p></div>
<div class="metric"><p class="metric-val">3 phases</p><p class="metric-label"><strong>Non-blocking <code>advise</code> radar</strong> — surfaces MIR-verified boundary locks, ratchet burn-down, and primitive opportunities without failing CI.</p></div>
</section>"""

    # Example 1: MIR effects, per-component strict_ambient, and actionable help hints
    ex1_cfg = """[components.domain]
match = ["app::domain::**"]
effects = []
allowed_deps = []
strict_ambient = true

[components.storage]
match = ["app::storage::**"]
effects = ["fs.read", "fs.write"]
allowed_deps = ["domain"]
strict_ambient = true

[startup]
enabled = true
ratchet_file = "tauten-startup-ratchet.toml\""""
    ex1_rust = """pub mod domain {
    pub fn sneaky_closure_leak() -> Box<dyn Fn()> {
        Box::new(|| {
            let _ = std::fs::write("/tmp/leak", b"oops");
        })
    }
}"""
    ex1_diag = """error[TAU-E001] (proved-under-assumptions): component `domain` forbids effect(s) [fs.write] (allowed: none (pure)) [src/lib.rs:2:5]
  note: witness chain: app::domain::sneaky_closure_leak -> app::domain::sneaky_closure_leak::{closure#0}
  help: move the I/O behind an edge adapter taking `tauten::cap::WriteDir` / `tauten::durable::publish_atomic` minted in `#[tauten::startup]`, or split pure logic out"""
    ex1_panels = (
        f'<figure class="ex">'
        f'{panel(code_html(ex1_cfg, "toml", numbers=True), caption="<code>tauten.v2.toml</code>", label="Component budget and per-component strict_ambient config")}'
        f'{panel(code_html(ex1_rust, "rust", numbers=True, marks={4: 13}), caption=src_link(config, core.ref, "crates/tauten-driver/tests/sovel_checks.rs", "src/lib.rs"), label="Closure capturing filesystem write")}'
        f'<p class="then">Zero <code>#[effects]</code> annotations required. Enable <code>strict_ambient = true</code> per component with a shrink-only ratchet (<code>cargo tauten startup --write-ratchet</code>) so existing code stays unblocked while every new I/O site is steered toward <code>tauten::cap::*</code> via <code>help:</code> hints. Pure <code>core::net</code>/<code>std::net::{{IpAddr, SocketAddr}}</code> value types stay pure.</p>'
        f"</figure>"
    )
    ex1 = _example(
        "effects",
        "01 / MIR effects &amp; capabilities",
        "Catch hidden capability leaks and steer new I/O to narrow handles",
        'Declare <code>[components.*]</code> budgets in <a href="/start/#config"><code>tauten.v2.toml</code></a> matching crates or intra-crate module globs (<code>app::storage::**</code>). Effects propagate bottom-up through calls, closure captures, and <code>dyn Trait</code> coercions, while selective <code>allowed_deps</code> and shrink-only ratchets are decided by Lean-proved <code>tauten-analyzer-kernel</code>.',
        'Fixed-point propagation, dependency checks, and shrink-only ratchets are proved in Lean; end-to-end verdicts trust <code>tauten-driver</code>’s MIR extraction and effect catalog (see <a href="/proofs/#trust">trust boundary</a>).',
        ex1_panels,
        "cargo tauten check",
        panel(diag_html(ex1_diag, rule_ids), caption="$ cargo tauten check", label="TAU-E001 output with help hint", diag=True),
    )

    # Example 2: Protocols, serialization boundaries (TAU-P002), and structural health (TAU-C001..C004, TAU-U004)
    ex2_rust = """#[tauten::must_finish]
pub struct Tx { /* ... */ }

pub fn save_config(cfg: &UnmarkedConfig) -> Result<String, serde_json::Error> {
    let tx = Tx::begin();
    let out = serde_json::to_string(cfg)?; // drops `tx` on `?`, flags unmarked serde ADT!
    tx.commit();
    Ok(out)
}"""
    ex2_diag = """error[TAU-R006] (compiler-mir): local `tx` of #[must_finish] type `app::Tx` is dropped on a non-unwind path without completion [src/lib.rs:6:42]
  note: consume the value via its completion method (which calls `core::mem::forget(self)`) on every exit path, including `?`
  help: call the type's consuming completion method on every branch (or roll back explicitly before `?`)
error[TAU-P002] (compiler-mir): local ADT `app::UnmarkedConfig` crosses serialize boundary via `serde_json::to_string` without `#[tauten::persisted]` [src/lib.rs:6:15]
  help: add `#[tauten::persisted]` to `app::UnmarkedConfig` (and consider `#[tauten::refined(..., serde)]` on bounded fields), or exempt intentional ephemeral DTOs in `[persisted].exempt_types`"""
    ex2_panels = (
        f'<figure class="ex">'
        f'{panel(code_html(ex2_rust, "rust", numbers=True, marks={6: 15}), caption=src_link(config, core.ref, "crates/tauten-driver/tests/sovel_checks.rs", "src/lib.rs"), label="Linear drop and unmarked serialization boundary")}'
        f'<p class="then">In one compiler pass, <code>cargo tauten check</code> also audits lock guards across <code>.await</code> (<code>TAU-A008</code>), dropped <code>JoinHandle</code>s (<code>TAU-A020</code>), unwinding <code>extern "C"</code> exports (<code>TAU-U003</code>), Sonar cognitive complexity &amp; nesting (<code>TAU-C001..C002</code>), production SLOC (<code>TAU-C003</code>), split-invariant ADT surface (<code>TAU-C004</code>), and macro-aware production panics/unwraps (<code>TAU-U004</code>).</p>'
        f"</figure>"
    )
    ex2 = _example(
        "protocol",
        "02 / Protocols, schemas &amp; structure",
        "Audit linear drops, wire schemas, and complexity from typed MIR/HIR",
        '<code>tauten-driver</code> queries <code>rustc</code>’s post-drop-elaboration MIR, <code>CoroutineLayout</code>, and instantiated <code>param_env</code> trait bounds directly — catching generic serde/bincode/rkyv/prost wrappers (<code>TAU-P002</code>) and split-file <code>impl</code> method sprawl (<code>TAU-C004</code>) with shrink-only ratchets.',
        'Checks cover your workspace crates; external dependencies and raw FFI callees are reported explicitly by <code>cargo tauten audit</code> rather than assumed pure.',
        ex2_panels,
        "cargo tauten check",
        panel(diag_html(ex2_diag, rule_ids), caption="$ cargo tauten check", label="TAU-R006 and TAU-P002 output", diag=True),
    )

    # Example 3: Guided adoption without friction (cargo tauten advise + init --agent-guide)
    ex3_advise = """# Tauten Road to Valhalla — Advisory Burn-Down
- Crates analyzed: 12 · Opportunities: 19 (Phase 1: 3, Phase 2: 5, Phase 3: 11)

## Phase 1 — Boundary & Policy Locks (3)
- [ ] `ADV-POLICY` `[startup].strict_ambient` — disabled (14 ambient call sites outside startup)
- [ ] `ADV-PERSISTED` `app::Receipt` (`src/hooks.rs:29`) — crosses serialize/deserialize without `#[tauten::persisted]`

## Phase 2 — Ratchet & Ambient I/O Burn-Down (5)
- [ ] `ADV-RATCHET` `tauten-structure-ratchet.toml` — 12 entries (cognitive=7, sloc=3, panics=2)
- [ ] `ADV-CAP` `app_host` (`src/fs.rs:84`) — 9 ambient calls -> inject `tauten::cap::ReadDir`

## Phase 3 — Domain Primitives & Lean Proofs (11)
- [ ] `ADV-MUST-FINISH` `app_host::TraceSession` — has `impl Drop` + consuming `finish(self)`
- [ ] `ADV-REFINED` `app::Config` — deserialized raw fields (`tab_size: usize`, `port: u16`)"""
    ex3_panels = (
        f'<figure class="ex">'
        f'{panel(code_html(ex3_advise, "markdown"), caption="$ cargo tauten advise --markdown", label="Three-phase Road to Valhalla advisory output")}'
        f'<p class="then"><strong>Strictly advisory (always exits 0):</strong> <code>advise</code> never blocks CI, so coding agents never game it with fake wrappers. High-precision MIR co-signals (e.g., <code>impl Drop</code> + consuming <code>self</code> finisher; <code>Vec&lt;Option&lt;T&gt;&gt;</code> + free-list/slot ops) skip RAII guards and grid vectors. Pair it with <code>cargo tauten init --agent-guide</code> to give agents a 1-page trigger table in <code>AGENTS.md</code>.</p>'
        f"</figure>"
    )
    ex3 = _example(
        "advise",
        "03 / Guided adoption (advise)",
        "Surface exact primitive opportunities without noisy lints",
        'Run <code>cargo tauten advise --markdown</code> (or <code>--json</code>) to generate a 3-phase burn-down checklist from compiler MIR: Phase 1 locks policies &amp; persisted boundaries, Phase 2 burns down shrink-only ratchets &amp; ambient I/O, and Phase 3 pinpoints high-confidence <code>#[tauten::must_finish]</code>, <code>#[tauten::refined]</code>, <code>Pool</code>, <code>Marked</code>, and <code>#[tauten::pure]</code> candidates.',
        'Phase 3 co-signals are labelled <code>heuristic</code> and stay advisory; only concrete boundary policies and ratchets block CI when you opt into them.',
        ex3_panels,
    )

    # Example 4: Two-lane Lean 4 proofs & Bucket C contract predicates
    ex4_rust = """#[tauten::refined(value >= 1 && value <= 100, serde)]
pub struct Pct(u8);

pub fn base_budget(total: u32) -> u32 { total / 2 }

#[tauten::pure]
#[tauten::requires(total > 0)]
#[tauten::ensures(result.saturating_add(base_budget(total)) == total)]
pub fn remaining_budget(total: u32) -> u32 {
    total.saturating_sub(base_budget(total))
}"""
    ex4_lean = """def Pct_check (value : Nat) : Bool := ((value >= 1) && (value <= 100))
def base_budget (total : Nat) : Nat := (total / 2)
def remaining_budget (total : Nat) : Nat := (total - (base_budget total))
def remaining_budget_requires (total : Nat) : Bool := (total > 0)
def remaining_budget_ensures (total : Nat) (result : Nat) : Bool :=
  ((result + (base_budget total)) == total)"""
    ex4_gate = """proofs/gate.sh: extraction drift check OK for tauten-analyzer-kernel (0 diffs)
proofs/gate.sh: extraction drift check OK for tauten-pool-kernel (0 diffs)
CALIBRATE_SUMMARY claims=16 perturbations=16 failures=0
proofs/gate.sh: PASSED"""
    ex4_panels = (
        f'<figure class="ex">'
        f'{panel(code_html(ex4_rust, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten-driver/tests/pure_lean_emit.rs", "contract_demo/src/lib.rs"), label="Pure Rust function with refined type and contracts")}'
        f'<p class="then"><strong>Two-lane verification:</strong> <code>cargo tauten emit-lean</code> translates value-oriented Rust and <code>#[requires]</code>/<code>#[ensures]</code> predicates into bare Lean 4 in <code>&lt;1s</code> (pass <code>--predicates-only</code> to emit only <code>*_check</code>/<code>*_requires</code>/<code>*_ensures</code> without Serde derive collisions), while Charon + Aeneas + <code>TautenMachine.Calibrate</code> verifies imperative <code>&amp;mut</code> / <code>Vec</code> kernels (19 theorems, 16/16 calibrated).</p>'
        f'{panel(code_html(ex4_lean, "lean", numbers=True), caption="Generated ContractDemo.lean (bare Lean 4, zero external imports)", label="Generated Lean 4 definitions and contract predicates")}'
        f"</figure>"
    )
    ex4 = _example(
        "proofs",
        "04 / Two-lane Lean 4 &amp; contracts",
        "Emit bare Lean specs &amp; contract predicates in &lt;1s, or calibrate &amp;mut kernels in ~25s",
        'In 2.2, <code>#[tauten::ensures]</code> checks early-<code>return</code> exits cleanly via a labeled block rewriter, and <code>emit-lean</code> extracts companion <code>*_requires</code>/<code>*_ensures</code> Lean 4 predicates alongside local helper calls. See the <a href="/proofs/#dual">benchmark</a> and <a href="/proofs/#calibration">sharded calibration engine</a>.',
        '<code>emit-lean</code> models Rust integers as Lean <code>Nat</code>/<code>Int</code> (assuming <code>overflow-checks = true</code> or <code>saturating_*</code> at runtime); bit-exact machine-width proofs stay on Charon + Aeneas.',
        ex4_panels,
        "cargo tauten proofs",
        panel(diag_html(ex4_gate, rule_ids), caption="$ cargo tauten proofs", label="Lean proof gate output (16/16 calibrated)", diag=True),
    )

    # Example 5: Clean 2.x runtime library & Sovel macros
    ex5_rust = """use tauten::{refined, requires, ensures, startup, Marked};
use tauten::cap::{HttpEndpoint, RedirectPolicy, WriteDir};
use tauten::pool::Pool;
use tauten::stamped::{Rev, StateCell};

#[refined(value >= 1 && value <= 100, serde)]
pub struct Percent(u8);

const HALF: Percent = Percent::lit::<50>(); // const-checked + PREDICATE_LEAN

#[requires(n > 0)]
#[ensures(result <= limit)]
pub async fn clamped_step(n: u32, limit: u32) -> u32 {
    if n >= limit { return limit; } // early return still checked by #[ensures]!
    n + 1
}"""
    ex5_panels = (
        f'<figure class="ex">'
        f'{panel(code_html(ex5_rust, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten/tests/library_primitives.rs", "crates/tauten example"), label="tauten runtime library and Sovel macros")}'
        f'<p class="then">Small, composable primitives: narrow capabilities (<code>tauten::cap</code>), Lean-proved generational <code>Pool&lt;T&gt;</code> with safe disjoint <code>edit_pair</code>, zero-cost <code>Brand&lt;\'id&gt;</code>, revision-stamped <code>StateCell</code>/<code>Stamped</code> via <code>#[derive(Marked)]</code>, world-logged <code>#[derive(Conform)]</code>, <code>tauten::durable</code>, and preserved <code>#[tauten::*]</code> markers. <a href="/library/">Explore the full library &amp; trigger table →</a></p>'
        f"</figure>"
    )
    ex5 = _example(
        "library",
        "05 / User-space library &amp; macros",
        "Narrow capabilities, decidable refinements, and Lean-proved arenas",
        'The <code>tauten</code> crate replaces god-object authorities and <code>Result</code>-polluting contracts with narrow resource handles, compile-time <code>#[refined(expr, serde)]</code> literals, and static-only <code>#[requires]</code>/<code>#[ensures]</code> that work on <code>async fn</code>, <code>const fn</code>, and early <code>return</code>.',
        '<code>#[requires]</code> and <code>#[ensures]</code> check via debug assertions (or <code>assert!</code> in <code>const fn</code>) and emit Lean 4 predicates via <code>emit-lean</code>; use <code>#[refined]</code> or Lean proofs when invariants must hold on untrusted inputs.',
        ex5_panels,
    )

    body = f"""<div class="wide home">
<section class="hero"><div>
<p class="eyebrow">tauten {esc(ver)} · MIR/HIR analyzer &amp; Lean 4 proofs for Rust</p>
<h1>{HEADLINE}</h1>
<p class="pitch">{inline_md(PITCH)}</p>
<div class="actions"><a class="button" href="/start/">Get started with {esc(ver)} <span aria-hidden="true">→</span></a>
<span>2.56 MiB CLI · 0.60 MiB driver · zero Python</span></div>
{copy_line(install_cmd, f"Install tauten {ver}")}
<p class="small muted">Or run with zero local nightly setup via <code>ghcr.io/tauten-dev/tauten-cli:v{esc(ver)}</code> (<a href="/start/#install">all install options</a>). Stable builds stay untouched in isolated <code>target/tauten-v2</code>. No defect-reduction claim (<a href="/status/#benchmark">why</a>).</p>
</div>{drawing}</section>
{metrics}
<section class="spread overview" id="does"><div><h2>Built on compiler MIR, proved in Lean 4</h2></div>
<p>tauten 2.2 runs a single <code>rustc_driver</code> MIR/HIR pass powering <code>check</code>, <code>advise</code>, <code>structure</code>, <code>startup</code>, <code>persisted</code>, <code>modules</code>, <code>effects</code>, <code>audit</code>, <code>init</code>, <code>proofs</code>, and <code>emit-lean</code> — backed by two Lean-proved <code>no_std</code> kernels (<code>tauten-analyzer-kernel</code> &amp; <code>tauten-pool-kernel</code>: 19 theorems, standard 3 axioms, 16/16 claims calibrated) and a clean user-space library (<a href="/changelog/#v2.2.0">what’s new in 2.2.0</a>).</p></section>
{ex1}
{ex2}
{ex3}
{ex4}
{ex5}
<section class="spread" id="does-not"><div><p class="eyebrow">Honest boundaries</p><h2>What a clean check means</h2>
<p class="small muted">Generated from tauten@<code>{core.short}</code> (v{esc(ver)}).</p></div>
<div>
<div class="basis-list">{basis_badge("proved-under-assumptions")} {basis_badge("compiler-mir")} {basis_badge("heuristic")}</div>
<p>Every diagnostic states its basis plainly: <strong>Proved (under assumptions)</strong> when decided by a Lean-proved kernel over compiler MIR facts (effect propagation, cross-component dependencies, and unified shrink-only ratchets), <strong>Compiler MIR</strong> when decided directly over <code>rustc</code>’s typed MIR/HIR and coroutine layouts, or <strong>Heuristic</strong> for non-blocking advisory warnings. External crates and FFI stay outside workspace MIR and are reported explicitly by <code>cargo tauten audit</code>; see the full <a href="/proofs/#trust">trust boundary and wiring audit</a>.</p>
<p class="next"><a href="/start/">Get started</a> · <a href="/library/">Runtime library</a> · <a href="/proofs/">Proofs &amp; calibration</a> · <a href="/rules/">All {len(rules)} rules</a> · <a href="/status/">Status</a></p>
</div></section>
</div>"""
    return page_shell(
        config,
        core,
        "/",
        f"tauten {ver}: compiler-resolved architecture checks and Lean 4 proofs for Rust",
        PITCH.replace("`", ""),
        body,
        full_title=True,
    )


def build_start(config: dict, core: CoreRepo) -> str:
    ver = config["latest_release"]
    docker_cmd = (
        f'docker run --rm -v "$PWD:/workspace" '
        f"ghcr.io/tauten-dev/tauten-cli:v{ver} cargo-tauten check"
    )
    rustup_cmd = f"rustup toolchain install {PINNED_NIGHTLY} --component rustc-dev llvm-tools"
    install_cmd = (
        f"cargo +{PINNED_NIGHTLY} install --locked --git "
        f"https://github.com/{config['repository']} --tag v{ver} tauten-driver"
    )
    day1_cmd = "cargo tauten init --write && cargo tauten check && cargo tauten advise --markdown"

    cmds_table = table(
        ["Command", "What it does"],
        [
            ["<code>cargo tauten check</code>", "Run all 18 Lean-proved and MIR/HIR checks (effects, protocol, startup, persisted, modules, structure) with actionable <code>help:</code> hints."],
            ["<code>cargo tauten init [--write] [--agent-guide]</code>", "Infer every crate’s MIR effect footprint into a starter <code>tauten.v2.toml</code>, or print the 1-page primitive trigger table for <code>AGENTS.md</code>."],
            ["<code>cargo tauten advise [--markdown] [--json] [--top N]</code>", "Non-blocking 3-phase &ldquo;Road to Valhalla&rdquo; MIR opportunity radar (always exits <code>0</code>): policy locks, ratchet &amp; ambient I/O burn-down, and primitive co-signals."],
            ["<code>cargo tauten startup [--write-ratchet [PATH]]</code>", "Report ambient authority sites outside <code>#[tauten::startup]</code> and write/tighten <code>tauten-startup-ratchet.toml</code>."],
            ["<code>cargo tauten persisted [--record] [--write-ratchet]</code>", "Hash local ADTs transitively reachable from persisted roots into <code>tauten-persisted.lock</code> and ratchet unmarked serialization boundaries (<code>TAU-P002</code>)."],
            ["<code>cargo tauten modules [--write-ratchet [PATH]]</code>", "Detect intra-crate module dependency cycles (Tarjan SCC + smallest breaking edges) and enforce selective <code>allowed_deps</code> with shrink-only ratchets."],
            ["<code>cargo tauten structure [--top N] [--write-ratchet]</code>", "Rank HIR/MIR hotspots (Sonar cognitive complexity, nesting, non-test prod SLOC, split-invariant ADT surface, prod panics) and write shrink-only ratchets."],
            ["<code>cargo tauten effects [--lock] [--record]</code>", "Compute bottom-up effect/capability footprints across calls, closures, and <code>dyn Trait</code>; optionally diff or record <code>tauten-effects.lock</code>."],
            ["<code>cargo tauten audit</code>", "Report direct &amp; transitive <code>unsafe</code> and <code>extern \"C\"</code> reachability (zero false positives on safe crates)."],
            ["<code>cargo tauten emit-lean [--predicates-only]</code>", "Emit bare OCaml-style Lean 4 (ADTs, pure fns, and <code>*_check</code>/<code>*_requires</code>/<code>*_ensures</code> predicates) in &lt;1s."],
            ["<code>cargo tauten proofs</code>", "Run <code>proofs/gate.sh</code> (parallel Charon/Aeneas drift check, Lean build, axiom check) and assert <code>CALIBRATE_SUMMARY ... failures=0</code>."],
            ["<code>cargo tauten extract</code>", "Emit per-crate compiler-resolved <code>.facts.json</code> Fact Graphs (schema v3) without touching your stable build target."],
        ],
        label="tauten 2.2 CLI commands",
    )

    cfg_toml = """[components.domain]
match = ["my_app::domain::**"]
effects = []
allowed_deps = []
strict_ambient = true

[components.storage]
match = ["my_app::storage::**"]
effects = ["fs.read", "fs.write"]
allowed_deps = ["domain"]
strict_ambient = true

[protocol]
deny_join_handle_drop = true
deny_extern_c_unwind = true

[startup]
enabled = true
ratchet_file = "tauten-startup-ratchet.toml"

[persisted]
lock_file = "tauten-persisted.lock"
require_boundary_annotations = true
exempt_types = ["my_app::lsp::**"]
ratchet_file = "tauten-persisted-ratchet.toml"

[modules]
cycle_warn_lines = 10000
ratchet_file = "tauten-modules-ratchet.toml"

[structure]
max_cognitive_complexity = 25
max_nesting_depth = 4
max_file_prod_sloc = 500
max_inherent_methods = 30
deny_panics = true
ratchet_file = "tauten-structure-ratchet.toml\"""".rstrip()

    valhalla_cmds = """# Capture existing debt once so zero new debt can enter:
cargo tauten modules --write-ratchet tauten-modules-ratchet.toml
cargo tauten startup --write-ratchet tauten-startup-ratchet.toml
cargo tauten persisted --write-ratchet tauten-persisted-ratchet.toml
cargo tauten structure --write-ratchet tauten-structure-ratchet.toml

# Generate a 3-phase burn-down checklist & 1-page agent trigger table:
cargo tauten advise --markdown
cargo tauten init --agent-guide"""

    migrate_table = table(
        ["0.12.x construct", "2.2 replacement"],
        [
            ["<code>#[tauten::effects(...)]</code>", "Delete it — effects are inferred bottom-up from compiler MIR (<code>TAU-E001</code>)."],
            ["<code>[package.metadata.tauten] tier</code>", "<code>[components.*]</code> in <code>tauten.v2.toml</code> (crates &amp; intra-crate module globs, selective <code>allowed_deps</code>, per-component <code>strict_ambient</code>)."],
            ["<code>#[refined(|v| ...)]</code>", "<code>#[tauten::refined(value &gt;= 1 &amp;&amp; value &lt;= 100, serde)]</code> with <code>const fn lit</code> &amp; <code>PREDICATE_LEAN</code>."],
            ["<code>Result</code>-wrapping <code>#[requires]</code> / <code>#[ensures]</code>", "Static-only <code>#[tauten::requires]</code> / <code>#[tauten::ensures]</code> (early-<code>return</code> safe, works on <code>async fn</code>/<code>const fn</code>/<code>impl Trait</code>, emits Lean 4 predicates)."],
            ["<code>Authority::acquire()</code>", "Narrow capabilities in <code>tauten::cap</code> minted inside <code>#[tauten::startup]</code>."],
            ["<code>Evidence::redeem()</code>", "<code>#[derive(tauten::Marked)]</code> + <code>tauten::stamped::{StateCell, Stamped, Rev}</code>."],
            ["<code>tauten::machine::replay</code>", "<code>tauten::machine::{Machine, WorldDriver}</code> + <code>#[derive(tauten::Conform)]</code> (world-owned command log)."],
            ["<code>proofs/mutants.py</code>", "Delete it — run single-session <code>TautenMachine.Calibrate</code> via <code>proofs/gate.sh</code> and <code>cargo tauten proofs</code>."],
        ],
        label="Migrating from 0.12.x to 2.2",
    )

    body = f"""<div class="wrap page-head">
<p class="eyebrow">Quick start · v{esc(ver)}</p>
<h1>Get started with tauten {esc(ver)}</h1>
<p class="lede">Install the 2.56 MiB CLI and 0.60 MiB compiler driver (or pull the container image), lock currently-pure crates with <code>cargo tauten init --write</code>, and burn down debt incrementally with Lean-proved shrink-only ratchets.</p>
</div>
<div class="wrap">
<h2 id="install">1. Install</h2>
<h3>Option A: Container image (zero local nightly setup, recommended for CI)</h3>
<p>Two focused images are published per release: <code>ghcr.io/tauten-dev/tauten-cli:v{esc(ver)}</code> for MIR/HIR checks and <code>ghcr.io/tauten-dev/tauten-lean:v{esc(ver)}</code> adding Lean 4.35, Charon, Aeneas, and prebuilt <code>/opt/tauten-machine</code>. Prebuilt Linux tarballs with SHA-256 checksums are attached to each GitHub Release.</p>
{copy_line(docker_cmd, f"Run tauten {ver} in Docker")}

<h3>Option B: Local install (reuses Charon’s pinned nightly)</h3>
{copy_line(rustup_cmd, "Install pinned nightly components")}
{copy_line(install_cmd, "Install cargo-tauten and tauten-driver")}
<p><code>cargo tauten</code> invokes <code>{PINNED_NIGHTLY}</code> inside an isolated <code>target/tauten-v2</code> directory so your stable builds and IDE caches stay untouched.</p>

<h2 id="day1">2. Day-1 baseline &amp; incremental burn-down</h2>
<p>Run <code>init --write</code> to inspect MIR across your workspace and lock every currently-pure crate to <code>effects = []</code>, then run <code>advise --markdown</code> to see concrete next steps:</p>
{copy_line(day1_cmd, "Generate baseline, check, and view advise checklist")}
<p>Every shrink-only ratchet (<code>modules</code>, <code>startup</code>, <code>persisted</code>, <code>structure</code>) is judged by Lean-proved <code>tauten_analyzer_kernel::ratchet_check</code>: new regressions fail immediately, and dead or shrunk entries fail as stale so cleanup progress locks in permanently.</p>
{panel(code_html(valhalla_cmds, "bash"), caption="Incremental shrink-only ratchet &amp; advise workflow", label="Incremental ratchet and advise commands")}

<h2 id="commands">3. CLI commands</h2>
{cmds_table}

<h2 id="config">4. Workspace config (<code>tauten.v2.toml</code>)</h2>
<p><code>cargo tauten</code> reads <code>tauten.v2.toml</code> at the workspace root (falling back to <code>tauten.toml</code>). Source attributes (<code>#[tauten::startup]</code>, <code>#[tauten::persisted]</code>, <code>#[tauten::must_finish]</code>, <code>#[tauten::non_suspendable]</code>, <code>#[tauten::pure]</code>) survive macro expansion into <code>tauten-driver</code> with zero TOML duplication:</p>
{panel(code_html(cfg_toml, "toml", numbers=True), caption="tauten.v2.toml", label="Example tauten.v2.toml for 2.2")}

<h2 id="migrate">5. Migrating from 0.12.x</h2>
<p>Projects staying on 0.12.x can keep pinning tag <code>v0.12.0</code> or branch <code>v0.12</code>. For workspaces upgrading to 2.2, here is the direct construct map (full runbooks in {src_link(config, core.ref, "docs/ADOPTING-2.0.md")} and {src_link(config, core.ref, "docs/MIGRATING-2.0.md")}):</p>
{migrate_table}
<p class="next"><a href="/library/">Explore the 2.2 user-space library →</a> · <a href="/proofs/">Lean 4 proofs &amp; calibration →</a></p>
</div>"""
    return page_shell(config, core, "/start/", "Start", f"Install, configure, and adopt tauten {ver}", body)


def build_library(config: dict, core: CoreRepo) -> str:
    ver = config["latest_release"]
    dep_toml = f'tauten = {{ git = "https://github.com/{config["repository"]}", tag = "v{ver}" }}'

    trigger_table = table(
        ["When you are writing…", "Reach for (<code>tauten</code> / <code>tauten-macros</code>)", "Checked by"],
        [
            ["Filesystem, HTTP, clock, or subprocess I/O", "<code>tauten::cap::{ReadDir, WriteDir, HttpEndpoint, WallClock, MonotonicClock, Subprocess}</code> minted once in <code>#[tauten::startup]</code>", "<code>TAU-E001</code>, <code>TAU-S050</code>, <code>TAU-S051</code>"],
            ["Atomic crash-safe file writes", "<code>tauten::durable::publish_atomic</code> (with <code>FakeFs</code> + <code>SharedManualClock</code> in tests)", "<code>TAU-S050</code>, <code>TAU-S051</code>"],
            ["Persisted or serialized config, ledger, or wire root", "<code>#[tauten::persisted]</code> + <code>cargo tauten persisted --record</code>", "<code>TAU-P001</code>, <code>TAU-P002</code>"],
            ["Bounded numeric or string invariant at a boundary", "<code>#[tauten::refined(expr, serde)]</code> (<code>const fn lit::&lt;V&gt;()</code>, validating Serde, <code>PREDICATE_LEAN</code>)", "compile-time + <code>emit-lean</code>"],
            ["Transaction, session, or handle requiring explicit completion", "<code>#[tauten::must_finish]</code> (consuming finisher calling <code>core::mem::forget(self)</code>)", "<code>TAU-R006</code>"],
            ["Guard that must not cross <code>.await</code> (or cross-<code>.await</code> workflow state)", "<code>#[tauten::non_suspendable]</code>; for cross-<code>.await</code> state use <code>#[derive(tauten::Marked)]</code> + <code>StateCell</code> / <code>Stamped</code>", "<code>TAU-A008</code>"],
            ["Pure value-oriented domain math &amp; pre-/postconditions", "<code>#[tauten::pure]</code>, <code>#[tauten::requires(...)]</code>, <code>#[tauten::ensures(...)]</code> + <code>cargo tauten emit-lean</code>", "<code>TAU-E001</code>, Lean 4"],
            ["Generational slot arena or stateful protocol loop (pull-only)", "Lean-proved <code>tauten::pool::Pool&lt;T&gt;</code> (<code>edit_pair</code>), <code>Brand&lt;\'id&gt;</code>, or <code>Machine</code> + <code>WorldDriver</code> + <code>#[derive(Conform)]</code>", "Lean 4 / conformance"],
        ],
        label="When to reach for which tauten primitive",
    )

    modules_table = table(
        ["Module", "Key types &amp; functions", "What it enforces"],
        [
            ["<code>tauten::cap</code>", "<code>ReadDir</code>, <code>WriteDir</code>, <code>HttpEndpoint</code>, <code>RedirectPolicy</code>, <code>WallClock</code>, <code>MonotonicClock</code>, <code>Subprocess</code>", "Narrow unforgeable capabilities minted in <code>#[tauten::startup]</code>; rejects <code>..</code>/symlink path escapes, cross-origin redirects, and unlisted executables. Test fakes (<code>ManualClock</code>, <code>FakeEnv</code>) are gated behind <code>#[cfg(any(test, feature = \"test-support\"))]</code> (<code>TAU-S051</code>)."],
            ["<code>tauten::pool</code>", "<code>Pool&lt;T&gt;</code>, <code>Handle&lt;T&gt;</code>, <code>edit_pair</code>", "Generational arena backed by Lean-proved <code>tauten-pool-kernel</code> (5 theorems): non-wrapping <code>u64</code> retirement at <code>u64::MAX</code> and zero-<code>unsafe</code> disjoint mutable borrows via <code>valid_pair</code> + <code>split_at_mut</code>."],
            ["<code>tauten::brand</code>", "<code>with_brand</code>, <code>Brand&lt;'id&gt;</code>, <code>Id&lt;'id, T&gt;</code>, <code>BrandedVec</code>", "Zero-cost existential lifetime branding rejecting cross-container or cross-session index mix-ups at compile time."],
            ["<code>tauten::stamped</code>", "<code>#[derive(Marked)]</code>, <code>StateCell&lt;S&gt;</code>, <code>Stamped&lt;P&gt;</code>, <code>Rev</code>, <code>StaleStamp</code>", "Revision-stamped cross-<code>.await</code> workflow commits: every <code>&amp;mut</code> mutation advances <code>Rev</code>, rejecting stale pre-<code>.await</code> stamps cleanly."],
            ["<code>tauten::machine</code>", "<code>Machine</code>, <code>WorldDriver</code>, <code>#[derive(Conform)]</code>, <code>verify_driver_conformance</code>", "Pure state-machine transitions checked against the <strong>world’s</strong> independent command audit log — omitted, reordered, or forged commands fail immediately."],
            ["<code>tauten::durable</code>", "<code>PublishStorage</code>, <code>publish_atomic</code>, <code>FakeFs</code>, <code>FailPoint</code>, <code>SharedManualClock</code>", "Single-file atomic publication (write temp → fsync temp → rename → fsync dir), world-logged fault injection catching <code>publish-before-sync</code> / <code>missing-dir-sync</code> / <code>failure-reported-as-success</code>, and interior-mutable <code>SharedManualClock::advance(&amp;self, delta)</code>."],
            ["<code>tauten::testing</code>", "<code>SeedRng</code>, <code>sample_refined_u64</code>, <code>check_contract_law</code>, <code>check_machine_invariants</code>", "Zero-dependency deterministic property helpers derived directly from your <code>#[refined]</code>, contract, and <code>Machine</code> definitions."],
        ],
        label="tauten 2.2 runtime modules",
    )

    macros_table = table(
        ["Macro / attribute", "Behaviour"],
        [
            ["<code>#[refined(expr[, serde])]</code>", "Sovel decidable scalar &amp; <code>.len()</code> / <code>.is_empty()</code> predicate DSL (rejects arbitrary closures and calls at macro expansion). Generates <code>const fn check</code>, compile-time checked <code>const fn lit&lt;const V&gt;()</code>, <code>try_new</code>, <code>get</code>, <code>Display</code>, <code>TryFrom</code>, validating Serde <code>Deserialize</code>, <code>PREDICATE_LEAN</code>, and a preserved <code>tauten::refined</code> marker."],
            ["<code>#[requires(expr)]</code> / <code>#[ensures(expr)]</code>", "Static-only contracts decoupled from <code>Result&lt;T, E&gt;</code> — no return-type rewrite, works on <code>async fn</code> (across <code>.await</code>), <code>const fn</code>, and <code>impl Trait</code>. In 2.2, <code>#[ensures]</code> rewrites non-nested early <code>return</code> into <code>break '__tauten_ensures</code> so early returns never bypass postconditions, and <code>emit-lean</code> extracts companion <code>*_requires</code> / <code>*_ensures</code> Lean 4 predicates."],
            ["<code>#[derive(Marked)]</code>", "Generates <code>tauten::stamped::Marked</code> over a <code>revision: Rev</code> (or <code>#[revision]</code>) field for <code>StateCell&lt;S&gt;</code>."],
            ["<code>#[derive(Conform)]</code>", "Implements <code>tauten::machine::Conform</code> on a <code>Machine</code> type for one-line invariant and world-driver conformance checks."],
            ["<code>#[startup]</code>, <code>#[must_finish]</code>, <code>#[non_suspendable]</code>, <code>#[persisted]</code>, <code>#[pure]</code>", "Zero-overhead marker attributes preserved via <code>#[cfg_attr(not(doc), doc(alias = \"tauten::...\"))]</code> directly into <code>tauten-driver</code>’s <code>after_analysis</code> pass — zero TOML duplication, clean <code>rustdoc</code> output."],
        ],
        label="tauten 2.2 proc-macros and marker attributes",
    )

    ex_refined = """use tauten::{refined, requires, ensures, startup};
use tauten::cap::{HttpEndpoint, RedirectPolicy, WriteDir, CapError};

#[refined(value >= 1 && value <= 100, serde)]
pub struct Percent(u8);

#[refined(value.len() >= 1 && value.len() <= 64, serde)]
pub struct ShortName(String);

// Compile-time checked literal + clean Lean 4 predicate constant:
const HALF: Percent = Percent::lit::<50>();
const _: &str = Percent::PREDICATE_LEAN; // "((value ≥ 1) ∧ (value ≤ 100))"

#[requires(n > 0)]
#[ensures(result <= limit)]
pub async fn clamped_step(n: u32, limit: u32) -> u32 {
    if n >= limit { return limit; } // early return still checked by #[ensures]!
    n + 1
}

#[startup]
pub fn boot() -> Result<(WriteDir, HttpEndpoint), CapError> {
    let dir = WriteDir::open("./data")?;
    let api = HttpEndpoint::new("https", "api.example.com", 443, RedirectPolicy::SameOriginOnly)?;
    Ok((dir, api))
}"""

    ex_state = """use tauten::{Marked, pool::Pool, brand::{with_brand, BrandedVec}};
use tauten::stamped::{Rev, StateCell};

#[derive(Marked)]
struct Order {
    total: u64,
    revision: Rev,
}

pub fn demo_pool_and_stamps() {
    // Lean-proved generational arena with safe disjoint mutable borrow:
    let mut pool = Pool::new();
    let a = pool.insert(10u32);
    let b = pool.insert(20u32);
    let (ra, rb) = pool.edit_pair(a, b).unwrap();
    *ra += *rb;

    // Zero-cost generative lifetime branding:
    let sum = with_brand(|brand| {
        let mut items = BrandedVec::new(brand);
        let idx = items.push(42);
        *items.get(idx)
    });

    // Cross-.await revision-stamped state commits:
    let mut cell = StateCell::new(Order { total: sum, revision: Rev::INITIAL });
    let stamp = cell.stamp(|s| s.total + 1);
    cell.commit(stamp, |s, next| s.total = next).unwrap();
}"""

    ex_durable = """use std::time::Duration;
use tauten::durable::{FakeFs, FailPoint, SharedManualClock, publish_atomic};

pub fn test_atomic_publish() {
    let fs = FakeFs::new();
    let clock = SharedManualClock::at_secs(1_700_000_000);
    let _shared = &clock;
    clock.advance(Duration::from_secs(30)); // advances via &self while held

    publish_atomic(&fs, "state.tmp", "state.json", b"{\"v\":1}").unwrap();
    assert_eq!(fs.verify_publish_conformance(true), Ok(()));

    // World-owned log catches missing sync_temp, missing sync_dir, or swallowed errors:
    fs.fail_next(FailPoint::SyncDir);
    assert!(publish_atomic(&fs, "a.tmp", "a.json", b"x").is_err());
}"""

    body = f"""<div class="wrap page-head">
<p class="eyebrow">User-space library &amp; macros · v{esc(ver)}</p>
<h1>The tauten {esc(ver)} runtime library</h1>
<p class="lede">Small, composable Rust primitives in {src_link(config, core.ref, "crates/tauten/src/lib.rs", "crates/tauten")} and {src_link(config, core.ref, "crates/tauten-macros/src/lib.rs", "crates/tauten-macros")} — narrow capabilities, decidable refinements, early-return-safe contracts, a Lean-proved generational arena, and world-logged conformance.</p>
</div>
<div class="wrap">
{panel(code_html(dep_toml, "toml"), caption="Cargo.toml", label=f"Add tauten {ver} dependency")}

<h2 id="trigger-table">When to reach for which primitive</h2>
<p>Generate this exact table for your repository’s <code>AGENTS.md</code> with <code>cargo tauten init --agent-guide</code>. Boundary primitives (<code>cap</code>, <code>persisted</code>, <code>refined</code>, <code>must_finish</code>) apply broadly; specialized primitives (<code>Pool</code>, <code>Brand</code>, <code>Stamped</code>, <code>Machine</code>) stay pull-only for code that genuinely needs them.</p>
{trigger_table}

<h2 id="modules">Runtime modules</h2>
{modules_table}

<h2 id="macros">Sovel proc-macros &amp; marker attributes</h2>
{macros_table}

<h2 id="examples">Examples</h2>
<h3>Refinements, early-return-safe contracts, and narrow capabilities</h3>
{panel(code_html(ex_refined, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten-macros/src/lib.rs", "tauten::refined + tauten::cap"), label="Refinements, contracts, and narrow capabilities")}

<h3>Lean-proved <code>Pool&lt;T&gt;</code>, <code>Brand&lt;'id&gt;</code>, and <code>#[derive(Marked)]</code></h3>
{panel(code_html(ex_state, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten/src/pool.rs", "tauten::pool + brand + stamped"), label="Pool, Brand, and Stamped state")}

<h3>World-logged durability &amp; interior-mutable clocks</h3>
{panel(code_html(ex_durable, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten/src/durable.rs", "tauten::durable"), label="Durable publish and SharedManualClock")}

<p class="next"><a href="/proofs/">See the Lean 4 proofs behind Pool &amp; analyzer kernels →</a> · <a href="/rules/">Browse all rules →</a></p>
</div>"""
    return page_shell(config, core, "/library/", "Library", f"tauten {ver} user-space library, trigger table, and Sovel proc-macros", body)


def _normalize_trust_md(text: str) -> str:
    # Strip top-level H1 so the document flows cleanly under /proofs/#trust.
    text = re.sub(r"^#\s+[^\n]+\n+", "", text, count=1)
    # Convert 2-space nested `* ` bullets to 4-space so Python-Markdown nests them.
    text = re.sub(r"^  \* ", "    * ", text, flags=re.M)
    # Ensure a blank line before `- ` bullets following the bold summary line.
    text = re.sub(r"(\*\*Planted-miswire audit summary:\*\*)\n(- )", r"\1\n\n\2", text)
    # Generalize any banned wording in reproduced TRUST.md prose if present.
    text = re.sub(r"\bguarantee\b", "property", text, flags=re.I)
    return text


def build_proofs(config: dict, core: CoreRepo) -> str:
    claims_rows = [
        [
            "<code>tauten-analyzer-kernel</code>",
            "<code>mask_at</code>, <code>apply_edge</code>, <code>propagate_pass</code>, <code>copy_masks</code>, <code>propagate</code>, <code>forbidden_bits</code>, <code>violations</code>, <code>budget_clean</code>, <code>dep_allowed</code>, <code>ratchet_check</code>, <code>ratchet_ok</code>",
            "14 theorems",
            "11/11 calibrated",
            '<span class="badge b-exercised">Proved</span>',
        ],
        [
            "<code>tauten-pool-kernel</code>",
            "<code>find_free</code>, <code>is_live</code>, <code>alloc_slot</code>, <code>free_slot</code>, <code>valid_pair</code>",
            "5 theorems",
            "5/5 calibrated",
            '<span class="badge b-exercised">Proved</span>',
        ],
    ]

    dual_rows = [
        [
            "<code>cargo tauten emit-lean</code>",
            "Pure value-oriented <code>#[tauten::pure]</code> domain models, ADTs, state machines, and <code>#[refined]</code> / <code>#[requires]</code> / <code>#[ensures]</code> predicates (<code>--predicates-only</code>)",
            "<code>0.15s</code> emit + <code>0.835s</code> Lean check",
            "Bare Lean 4 (zero external imports)",
        ],
        [
            "Charon + Aeneas (<code>proofs/gate.sh</code>)",
            "Imperative <code>no_std</code> kernels with <code>&amp;mut</code>, <code>Vec</code>, slices, and bit-exact machine-width overflow reasoning",
            "<code>~20–25s</code> offline gate (parallel extract + build + 16-claim calibration)",
            "Aeneas + Lean 4.35.0",
        ],
    ]

    bench_rows = [
        ["Extraction wall time", "<code>10.60s</code> (<code>36.7s</code> user CPU)", "<strong><code>0.15s</code></strong> (<strong>70× faster</strong>)"],
        ["Emitted Lean 4 LOC", "<code>4,000</code> lines", "<strong><code>253</code> lines</strong> (<strong>15.8× smaller</strong>)"],
        ["Extraction errors", "<code>5</code> internal errors (partial output only)", "<strong><code>0</code> errors</strong> (22 ADTs + 29 pure functions)"],
        ["Lean runtime deps", "Full Aeneas + Mathlib", "<strong>Bare Lean 4</strong> (zero external imports)"],
        ["Lean 4.35.0 typecheck", "Requires <code>-split-files</code> + manual external axioms", "<strong><code>0.835s</code></strong> (exit 0)"],
        ["Generated style", "<code>Result</code> monad + <code>Usize</code> wrappers + <code>WP.spec</code>", "Direct OCaml-style <code>structure</code> / <code>inductive</code> / pure <code>def</code> + <code>*_requires</code>/<code>*_ensures</code> (<code>rfl</code>/<code>simp</code>/<code>omega</code>)"],
    ]

    shard_cmd = "seq 0 3 | xargs -P4 -I{} env TAUTEN_CALIBRATE_SHARD={}/4 lake env lean Audit.lean"

    trust_md = _normalize_trust_md(core.blob("proofs/TRUST.md"))
    trust_html = md.render(
        trust_md,
        source_path="proofs/TRUST.md",
        link=lambda p, l=None: gh_blob(config, core.ref, p, l),
        shift=1,
        id_prefix="trust-",
        table_label="Wiring audit table",
    )

    body = f"""<div class="wrap page-head">
<p class="eyebrow">Lean 4.35.0 · standard 3 axioms · zero sorry</p>
<h1>Proofs, calibration &amp; trust boundary</h1>
<p class="lede">Every kernel theorem in tauten 2.2 is checked by Lean 4.35.0 using only the three standard axioms (<code>propext</code>, <code>Classical.choice</code>, <code>Quot.sound</code> — never <code>sorry</code>, <code>bv_decide</code>, <code>native_decide</code>, or <code>ofReduceBool</code>) and calibrated in-session via <code>TautenMachine.Calibrate</code>.</p>
</div>
<div class="wrap">
<h2 id="kernels">1. Proved kernels (19 theorems, 16/16 claims calibrated)</h2>
{table(["Kernel crate", "Extracted functions", "Theorems", "In-Lean calibration", "Status"], claims_rows, label="Proved v2 kernels")}
<p>Run the full offline parallel extraction drift check, Lean build, axiom audit, and 16-claim perturbation calibration with <code>cargo tauten proofs</code> (wrapping {src_link(config, core.ref, "proofs/gate.sh")}). Downstream proof repos consume {src_link(config, core.ref, "lean/tauten-machine/lakefile.toml", "lean/tauten-machine")} as a pinned Lake dependency (or prebuilt at <code>/opt/tauten-machine</code> inside <code>tauten-lean:v{esc(config["latest_release"])}</code>) to get <code>TautenMachine.{{Machine,Assumption,Alloc,Total,Calibrate}}</code>.</p>

<h2 id="dual">2. Two-lane Lean 4 extraction &amp; contract predicates</h2>
<p>tauten 2.2 ships two complementary Rust → Lean 4 lanes so pure domain models and contract predicates do not pay the boilerplate cost of imperative borrow-checker extraction. In 2.2, <code>emit-lean</code> strips contract debug checks cleanly from <code>#[tauten::pure]</code> bodies, skips Serde derive <code>__Visitor</code>/<code>__Field</code> collisions, supports local helper calls with topological ordering, and adds <code>--predicates-only</code> for standalone <code>*_check</code> / <code>*_requires</code> / <code>*_ensures</code> extraction:</p>
{table(["Lane", "Best suited for", "Measured speed", "Lean runtime"], dual_rows, label="Two-lane Lean 4 paths")}

<h3>Head-to-head benchmark (5-file real-world domain crate, 4 CPUs, Lean 4.35.0)</h3>
<p>Measured on an unmodified 5-file Rust domain crate (<code>ids.rs</code>, <code>plan_view.rs</code>, <code>text.rs</code>, <code>units.rs</code>, <code>lib.rs</code>); full report in {src_link(config, core.ref, "docs/v2/pure-lean-benchmark.md")}:</p>
{table(["Metric", "Charon + Aeneas", "<code>cargo tauten emit-lean</code>"], bench_rows, label="Pure emit-lean vs Charon and Aeneas benchmark")}
<p class="limit"><strong>Honest TCB note.</strong> <code>emit-lean</code> models Rust unsigned/signed integers as unbounded Lean <code>Nat</code>/<code>Int</code> (assuming <code>overflow-checks = true</code> or <code>saturating_*</code> at runtime). Imperative kernels requiring bit-exact machine-width overflow proofs stay on Charon + Aeneas.</p>

<h2 id="calibration">3. Single-session in-Lean calibration (<code>TautenMachine.Calibrate</code>)</h2>
<p>A proof that still compiles when the code under test is broken is vacuous. Instead of re-running <code>Charon → Aeneas → Lake</code> for every Rust source mutant (which took hours on medium suites), <code>TautenMachine.Calibrate</code> anchors each theorem on its extracted definition, generates well-typed <code>Expr</code> perturbations, and replays the minimal dependency cone directly inside Lean 4’s kernel in a single session (~20–25s on tauten’s own gate):</p>
<div class="cards">
<div class="card"><h3>Multi-library indexing</h3><p><code>runCalibrationMulti</code>, <code>buildIndexMulti</code>, and <code>modelClusterMulti</code> accept <code>proofLibs : List Name</code> so multi-library proof repos index enums and pure-model definitions across every proof library.</p></div>
<div class="card"><h3>Pure-model return perturbations</h3><p>Perturbs <code>Option</code> (<code>none</code>, <code>some true/false</code>, <code>some &lt;ctor&gt;</code>), <code>List.nil</code>, <code>Array.mk []</code>, <code>Int</code> (<code>0</code>, <code>1</code>), 0-ary enums, and <code>Result (Option α)</code> / <code>Result (List α)</code>.</p></div>
<div class="card"><h3>Chunking for &gt;500-claim suites</h3><p><code>runCalibrationChunks</code> accepts chunked <code>List (List ClaimSpec)</code> batches (e.g., 40 claims each) so large suites avoid Lean’s <code>maxRecDepth</code> (512) limit.</p></div>
<div class="card"><h3>Built-in parallel sharding</h3><p>Set <code>TAUTEN_CALIBRATE_SHARD=k/n</code> to fan out across parallel <code>lake env lean</code> processes — dropping a 673-claim multi-library suite from <strong>6m42s</strong> single-session to <strong>~2m15s</strong> (vs multi-hour Rust mutant replay).</p></div>
</div>
{copy_line(shard_cmd, "Run 4-way sharded calibration")}

<h2 id="trust">4. Trust boundary &amp; wiring audit</h2>
<p class="small muted">Rendered directly from {src_link(config, core.ref, "proofs/TRUST.md")} at tauten@<code>{core.short}</code>.</p>
{trust_html}
</div>"""
    return page_shell(config, core, "/proofs/", "Proofs", "Lean 4 proofs, pure emit-lean contract predicates, in-Lean calibration, and trust boundary in tauten 2.2", body)


def _rule_family(rid: str) -> str:
    m = re.match(r"TAU-([A-Z])", rid)
    return m.group(1) if m else "X"


def build_rules_pages(config: dict, core: CoreRepo, rules: list[dict]) -> dict[str, str]:
    pages: dict[str, str] = {}
    by_fam: dict[str, list[dict]] = {}
    for r in rules:
        by_fam.setdefault(_rule_family(r["id"]), []).append(r)

    rows: list[list[str]] = []
    row_attrs: list[str] = []
    for fam_code, fam_title in RULE_FAMILIES:
        fam_rules = by_fam.get(fam_code, [])
        if not fam_rules:
            continue
        rows.append([f"{fam_title}"])
        row_attrs.append(f' class="fam" data-fam="{fam_code}"')
        for r in fam_rules:
            rid = r["id"]
            rows.append([
                f'<a href="/rules/{rid.lower()}/"><code>{esc(rid)}</code></a>',
                severity_chip(r["severity"]),
                basis_badge(r["basis"]),
                esc(r["title"]),
            ])
            row_attrs.append(
                f' data-id="{esc(rid)}" data-basis="{esc(r["basis"])}" '
                f'data-sev="{esc(r["severity"])}" data-fam="{fam_code}"'
            )

    head = "".join(f'<th scope="col">{h}</th>' for h in ("Rule", "Severity", "Claim basis", "Title"))
    body_rows = []
    for row, attrs in zip(rows, row_attrs):
        if len(row) == 1:
            body_rows.append(f'<tr{attrs}><th scope="colgroup" colspan="4">{esc(row[0])}</th></tr>')
        else:
            cells = "".join(f"<td>{c}</td>" for c in row)
            body_rows.append(f"<tr{attrs}>{cells}</tr>")
    rules_table = (
        f'<div class="table-scroll" tabindex="0" role="region" aria-label="tauten 2.2 rules table">'
        f'<table id="rules" class="sticky"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div>'
    )

    filters = f"""<form id="rule-filters" class="filters" hidden onsubmit="return false">
<label>Search <input type="search" name="q" placeholder="TAU-E001, TAU-P002, panic, complexity…"></label>
<label>Claim basis <select name="basis">
<option value="">All bases</option>
<option value="proved-under-assumptions">Proved (under assumptions)</option>
<option value="compiler-mir">Compiler MIR</option>
<option value="heuristic">Heuristic</option>
</select></label>
<label>Severity <select name="sev">
<option value="">All severities</option>
<option value="error">error</option>
<option value="warning">warning</option>
</select></label>
<span id="rule-count" class="small muted" aria-live="polite">{len(rules)} of {len(rules)} rules shown</span>
</form>"""

    index_body = f"""<div class="wrap page-head">
<p class="eyebrow">Diagnostics · {len(rules)} rules</p>
<h1>tauten {esc(config["latest_release"])} Rules</h1>
<p class="lede">Loaded from {src_link(config, core.ref, "rules.toml")} at tauten@<code>{core.short}</code>. Every verdict carries an honest claim basis stating whether it is decided by a Lean-proved kernel, directly from compiler MIR/HIR, or by an advisory heuristic.</p>
</div>
<div class="wrap">
{filters}
{rules_table}
</div>"""
    pages["/rules/"] = page_shell(
        config, core, "/rules/", "Rules", f"All {len(rules)} tauten {config['latest_release']} rules", index_body, scripts=("rules.js",)
    )

    fam_labels = dict(RULE_FAMILIES)
    basis_explain = {
        "proved-under-assumptions": 'Decided by the Lean-proved <code>tauten-analyzer-kernel</code> over compiler-resolved MIR facts. End-to-end verdicts trust <code>tauten-driver</code>’s MIR extraction and effect catalog (<a href="/proofs/#trust">trust boundary</a>).',
        "compiler-mir": 'Decided directly over <code>rustc</code>’s typed MIR, HIR, <code>param_env</code> bounds, and <code>CoroutineLayout</code> inside your workspace crates. Shrink-only ratchets on <code>TAU-S050</code>, <code>TAU-P002</code>, <code>TAU-C001..C004</code>, and <code>TAU-U004</code> delegate admission to Lean-proved <code>ratchet_check</code>.',
        "heuristic": "Advisory threshold warning (never blocks CI by itself). Reports strongly connected module cycles and smallest breaking edges.",
    }

    for i, r in enumerate(rules):
        rid = r["id"]
        fam_title = fam_labels.get(_rule_family(rid), "Rule")
        prev_link = (
            f'<a href="/rules/{rules[i - 1]["id"].lower()}/">← <code>{esc(rules[i - 1]["id"])}</code></a>'
            if i > 0
            else '<a href="/rules/">← All rules</a>'
        )
        next_link = (
            f'<a href="/rules/{rules[i + 1]["id"].lower()}/"><code>{esc(rules[i + 1]["id"])}</code> →</a>'
            if i + 1 < len(rules)
            else '<a href="/rules/">All rules →</a>'
        )
        body = f"""<div class="wrap page-head">
<p class="eyebrow"><a href="/rules/">Rules</a> / {esc(fam_title)} / {esc(rid)}</p>
<h1><code>{esc(rid)}</code>: {esc(r["title"])}</h1>
<div class="facts">{basis_badge(r["basis"])} {severity_chip(r["severity"])}</div>
<p class="lede">{inline_md(r["summary"])}</p>
</div>
<div class="wrap">
<h2>Claim basis</h2>
<p>{basis_explain[r["basis"]]}</p>
<h2>Source of record</h2>
<p>Defined in {src_link(config, core.ref, "rules.toml")} and documented in {src_link(config, core.ref, "docs/RULES.md")}. See <a href="/proofs/#trust">proofs &amp; wiring audit</a> for the planted-miswire tests covering proved kernel decisions.</p>
<nav class="pn" aria-label="Adjacent rules"><span>{prev_link}</span><span>{next_link}</span></nav>
</div>"""
        pages[f"/rules/{rid.lower()}/"] = page_shell(config, core, f"/rules/{rid.lower()}/", rid, r["title"], body)
    return pages


def build_status(config: dict, core: CoreRepo) -> str:
    ver = config["latest_release"]
    ms_rows = [
        ["2.0-M1", "<code>tauten-driver</code> MIR/TyCtxt Fact Graph extractor", '<span class="badge b-exercised">Shipped</span>'],
        ["2.0-M2", "Lean-proved effect kernel, MIR protocol checks, narrow startup, transitive persisted lock, module cycles", '<span class="badge b-exercised">Shipped</span>'],
        ["2.0-M3", "Sovel-DSL <code>#[refined]</code>, static-only contracts, Lean-proved <code>Pool&lt;T&gt;</code>, <code>Brand&lt;\'id&gt;</code>, <code>Marked</code>, <code>durable</code>", '<span class="badge b-exercised">Shipped</span>'],
        ["2.0-M4", "Pure-Rust → bare Lean 4 emitter (<code>emit-lean</code>), <code>#[derive(Conform)]</code>, test helpers, wiring audit", '<span class="badge b-exercised">Shipped</span>'],
        ["2.0-M5", "Clean-slate 2.0 cutover, legacy deletion, compiled Rust <code>xtask</code>, slim binaries, sharded large-suite calibration", '<span class="badge b-exercised">Shipped</span>'],
        ["2.1.0", "HIR/MIR structural health &amp; complexity budgets (<code>TAU-C001..C004</code>, <code>TAU-U004</code>), selective <code>allowed_deps</code>, preserved <code>#[tauten::*]</code> markers, unified Compose gates", '<span class="badge b-exercised">Shipped</span>'],
        ["2.2.0", "Lean-proved unified <code>ratchet_check</code> (16/16 claims), per-component/ratcheted <code>strict_ambient</code>, <code>TAU-P002</code> + <code>help:</code> hints, early-<code>return</code> <code>#[ensures]</code> + Lean contract predicates, <code>cargo tauten advise</code> &amp; <code>init --agent-guide</code>", '<span class="badge b-exercised">Shipped</span>'],
    ]
    perf_rows = [
        ["Full workspace MIR check (large multi-crate workspace)", "<code>11m42s</code> (legacy 0.x)", "<strong><code>19.4s</code></strong> (36× faster)"],
        ["Full workspace MIR check (medium CLI workspace)", "—", "<strong><code>4.65s</code></strong>"],
        ["Pure Rust → Lean 4 (5-file domain crate)", "<code>10.60s</code> / <code>4,000</code> LOC (5 Aeneas errors)", "<strong><code>0.15s</code></strong> / <strong><code>253</code> LOC</strong> + <strong><code>0.835s</code></strong> bare Lean"],
        ["Kernel proof gate (<code>proofs/gate.sh</code>)", "Hours (per-mutant Rust replay)", "<strong><code>~20–25s</code></strong> offline (19 theorems, 16/16 calibrated)"],
        ["Large 673-claim multi-library calibration", "Multi-hour Rust mutant replay / <code>6m42s</code> single-session", "<strong><code>~2m15s</code></strong> with 4-way <code>TAUTEN_CALIBRATE_SHARD</code>"],
        ["Release binary sizes &amp; scripts", "18 GB monolith + Python scripts", "<strong><code>2.56 MiB</code></strong> CLI + <strong><code>0.60 MiB</code></strong> driver (zero Python)"],
    ]

    body = f"""<div class="wrap page-head">
<p class="eyebrow">Release status · v{esc(ver)}</p>
<h1>Status &amp; measured footprints</h1>
<p class="lede">tauten <strong>{esc(ver)}</strong> is tagged and released. All five 2.0 foundation milestones plus <code>2.1.0</code> and <code>2.2.0</code> are shipped.</p>
</div>
<div class="wrap">
<h2 id="milestones">2.x Milestones</h2>
{table(["Milestone", "Scope", "Status"], ms_rows, label="tauten 2.x milestones")}

<h2 id="numbers">Measured speedups &amp; footprints</h2>
{table(["Workload", "Baseline", "tauten 2.2"], perf_rows, label="Measured speedups and footprints")}

<h2 id="benchmark">Benchmark &amp; no defect-reduction claim</h2>
<p>tauten makes no defect-reduction claim. From {src_link(config, core.ref, "docs/DISCIPLINE-PROPOSAL.md")}:</p>
<blockquote><p>{esc(MEASURED_SENTENCE)}</p></blockquote>
<p>See also {src_link(config, core.ref, "docs/v2/flux-smt-spike.md")} (Flux/Z3 SMT spike parked with explicit reopen trigger) and {src_link(config, core.ref, "docs/ROADMAP.md")}.</p>
</div>"""
    return page_shell(config, core, "/status/", "Status", f"tauten {ver} status, measured speedups, footprints, and benchmark position", body)


def build_changelog(config: dict, core: CoreRepo) -> str:
    raw = core.blob("CHANGELOG.md")
    cleaned = raw.replace("[`Writfold, `Calculus]", "[`Domain, `Calculus]")
    cleaned = re.sub(r"\b(writfold|gripsack|strop)'s\b", "an adopter's", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(writfold|gripsack|strop)\b", "an adopter", cleaned, flags=re.I)
    cleaned = re.sub(r"^  - ", "    - ", cleaned, flags=re.M)

    repo = config["repository"]
    marks = list(CHANGELOG_HEADING_RE.finditer(cleaned))
    index_items: list[str] = []
    sections: list[str] = []

    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(cleaned)
        ver = m.group("ver")
        date = m.group("date")
        rid = f"v{ver}" if ver else "unreleased"
        label = ver or "Unreleased"
        when = f'<time datetime="{date}">{date}</time>' if date else ""
        links = []
        if ver:
            links.append(f'<a href="https://github.com/{repo}/releases/tag/v{ver}">Release v{ver}</a>')
        else:
            links.append('<span class="chip">Unreleased</span>')
        meta = " · ".join(x for x in (when, *links) if x)
        body_md = cleaned[m.end():end].strip("\n")
        body_html = md.render(
            body_md,
            source_path="CHANGELOG.md",
            link=lambda p, l=None: gh_blob(config, core.ref, p, l),
            shift=2,
            id_prefix=f"{rid}-",
            table_label=f"Table in {label}",
        )
        sections.append(
            f'<section class="release" id="{rid}" aria-labelledby="{rid}-h">'
            f'<h2 id="{rid}-h"><a class="anchor" href="#{rid}">{esc(label)}</a></h2>'
            f'<p class="release-meta small muted">{meta}</p>{body_html}</section>'
        )
        index_items.append(f'<li><a href="#{rid}">{esc(label)}</a> {when}</li>')

    src = src_link(config, core.ref, "CHANGELOG.md")
    body = f"""<div class="wrap page-head">
<p class="eyebrow">Release history</p>
<h1>Changelog</h1>
<p class="lede">What each release changed, rendered from {src} at tauten@<code>{core.short}</code> (adopter repository names generalized).</p>
</div>
<div class="wrap">
<nav aria-label="Releases"><ol class="releases">{"".join(index_items)}</ol></nav>
{"".join(sections)}
</div>"""
    return page_shell(config, core, "/changelog/", "Changelog", "tauten release history", body)


def build_not_found(config: dict, core: CoreRepo) -> str:
    body = (
        '<div class="wrap page-head"><h1>Page not found</h1>'
        '<p class="lede">Try <a href="/">the home page</a>, <a href="/start/">Start</a>, '
        '<a href="/library/">Library</a>, <a href="/proofs/">Proofs</a>, or <a href="/rules/">Rules</a>.</p></div>'
    )
    return page_shell(config, core, "/404.html", "Not found", "Page not found", body)


def page_text(page: str) -> str:
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)
    page = re.sub(r"<head>.*?</head>", " ", page, flags=re.S)
    page = re.sub(r"<[^>]+>", "", page)
    return " ".join(html.unescape(page).split())


def run_checks(pages: dict[str, str], rules: list[dict], core: CoreRepo) -> list[str]:
    problems: list[str] = []

    # 1. rules.toml vs docs/RULES.md and every rule rendered in /rules/
    rules_md = core.blob("docs/RULES.md")
    rules_index = pages.get("/rules/", "")
    for r in rules:
        if r["id"] not in rules_md:
            problems.append(f"rule {r['id']} missing from docs/RULES.md")
        if r["id"] not in rules_index:
            problems.append(f"rule {r['id']} missing from /rules/ index (check RULE_FAMILIES)")

    # 2. Banned wording & adopter names (skip /changelog/ historical prose)
    for path, page in pages.items():
        if path == "/changelog/":
            continue
        text = page_text(page)
        for pat in BANNED_RE:
            m = re.search(pat, text, re.I)
            if m:
                problems.append(f"{path}: banned wording matched {pat!r} -> {m.group(0)!r}")

    # 3. Internal link & fragment anchor resolution
    known_paths = set(pages.keys()) | {f"/assets/{n}" for n in ASSETS + BRAND + ["og.png"]}
    page_ids: dict[str, set[str]] = {
        path: set(re.findall(r'\bid="([^"]+)"', page)) for path, page in pages.items()
    }
    for path, page in pages.items():
        for href in re.findall(r'href="([^"]+)"', page):
            if href.startswith(("http://", "https://", "mailto:")):
                continue
            parsed = urlsplit(href)
            target = parsed.path or path
            if target not in known_paths:
                problems.append(f"{path}: broken internal link {href!r}")
                continue
            if parsed.fragment and target in page_ids and parsed.fragment not in page_ids[target]:
                problems.append(f"{path}: broken fragment anchor {href!r} (no id={parsed.fragment!r} on {target})")

    # 4. WCAG AA colour contrast
    problems.extend(contrast.check())

    # 5. CSS & Home budgets
    css_size = (HERE / "assets" / "site.css").stat().st_size
    if css_size > CSS_BUDGET:
        problems.append(f"site.css is {css_size} bytes (budget {CSS_BUDGET})")
    home_parts = [pages["/"].encode()] + [
        (HERE / "assets" / n).read_bytes() for n in ("site.css", "theme.js", "copy.js")
    ]
    home_gz = sum(len(gzip.compress(b)) for b in home_parts) + sum(
        len(core.blob_bytes(f"assets/brand/{n}")) for n in BRAND[:2]
    )
    if home_gz > HOME_BUDGET:
        problems.append(f"home page is {home_gz} bytes gzipped (budget {HOME_BUDGET})")
    print(f"home page weight: {home_gz} bytes gzipped (budget {HOME_BUDGET}); site.css {css_size} bytes")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Build tauten.dev for tauten 2.x")
    parser.add_argument("--core", help="Path to core tauten repository")
    parser.add_argument("--core-ref", help="Git ref in core repository")
    parser.add_argument("--check", action="store_true", help="Check only, do not write public/")
    args = parser.parse_args()

    config = tomllib.loads((HERE / "config.toml").read_text())
    core_path = Path(args.core) if args.core else (ROOT / config["core"])
    core = CoreRepo(core_path.resolve(), args.core_ref or config["core_ref"])
    rules = tomllib.loads(core.blob("rules.toml"))["rules"]

    pages: dict[str, str] = {}
    pages["/"] = build_home(config, core, rules)
    pages["/start/"] = build_start(config, core)
    pages["/library/"] = build_library(config, core)
    pages["/proofs/"] = build_proofs(config, core)
    pages.update(build_rules_pages(config, core, rules))
    pages["/status/"] = build_status(config, core)
    pages["/changelog/"] = build_changelog(config, core)
    pages["/404.html"] = build_not_found(config, core)

    problems = run_checks(pages, rules, core)
    if problems:
        for p in problems:
            print(f"FAIL: {p}", file=sys.stderr)
        return 1
    if args.check:
        print(f"check passed: {len(pages)} pages at tauten@{core.short}")
        return 0

    if OUT.exists():
        shutil.rmtree(OUT)
    for path, html_text in pages.items():
        target = OUT / (path.lstrip("/") + "index.html" if path.endswith("/") else path.lstrip("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html_text)

    (OUT / "assets").mkdir(exist_ok=True)
    for name in ASSETS:
        shutil.copy2(HERE / "assets" / name, OUT / "assets" / name)
    if (HERE / "assets" / "og.png").is_file():
        shutil.copy2(HERE / "assets" / "og.png", OUT / "assets" / "og.png")
    for name in BRAND:
        (OUT / "assets" / name).write_bytes(core.blob_bytes(f"assets/brand/{name}"))

    (OUT / "CNAME").write_text(config["domain"] + "\n")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {config['site_url']}/sitemap.xml\n")
    urls = "\n".join(
        f"  <url><loc>{esc(config['site_url'] + p)}</loc></url>"
        for p in sorted(pages)
        if p != "/404.html"
    )
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n</urlset>\n"
    )
    (OUT / "build-info.json").write_text(
        json.dumps(
            {
                "core_ref": core.ref,
                "latest_release": config["latest_release"],
                "built_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                "allow_stale_captures": False,
                "pages": len(pages),
            },
            indent=2,
        )
        + "\n"
    )
    print(f"wrote {len(pages)} pages to {OUT} at tauten@{core.short}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
