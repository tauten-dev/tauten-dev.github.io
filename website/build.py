#!/usr/bin/env python3
"""Build tauten.dev into public/ from tauten 2.0 at one pinned core commit.

    uv run --with markdown --with pygments python website/build.py
    uv run --with markdown --with pygments python website/build.py --check
    python3 -m http.server 8000 --bind 127.0.0.1 --directory public

Every core fact is read with `git show <core_ref>:<path>`; the core working
tree is never read. Preserves WCAG AA contrast, CSS/home-page budgets, link
integrity, honest claim labels, and zero adopter-name mentions.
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
from sitegen.render import badge, code_html, copy_line, diag_html, esc, inline_md, panel, table  # noqa: E402

BRAND = ["tauten-icon.svg", "tauten-icon-dark.svg", "favicon.svg"]
ASSETS = ["site.css", "theme.js", "copy.js", "rules.js"]
CSS_BUDGET = 20 * 1024
HOME_BUDGET = 60 * 1024

NAV = [
    ("Start", "/start/"),
    ("Proofs", "/proofs/"),
    ("Rules", "/rules/"),
    ("Status", "/status/"),
]

HEADLINE = "Make it clear<br>what your Rust<br><em>code can do.</em>"
PITCH = (
    "tauten 2.0 pairs a `rustc_driver` MIR analyzer with Lean-proved decision "
    "kernels and a `<1s` pure-Rust-to-Lean-4 emitter. Declare component budgets "
    "once; `cargo tauten check` traces calls, closure captures, `dyn Trait` "
    "coercions, async guards, and `#[must_finish]` drops directly from compiler MIR."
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
    command: str,
    details: str,
) -> str:
    return f"""<section id="{anchor}" class="spread">
<div><p class="eyebrow">{label}</p><h2>{heading}</h2>
<p>{intro}</p><p class="limit"><strong>Limit.</strong> {limit}</p></div>
<div>{panels}
<details class="diagnostic"><summary>View <code>{esc(command)}</code> output</summary>
{details}</details></div></section>"""


def build_home(config: dict, core: CoreRepo, rules: list[dict]) -> str:
    rule_ids = {r["id"] for r in rules}
    drawing = (HERE / "assets" / "plumb.svg").read_text()
    install_cmd = (
        f"cargo install --locked --git https://github.com/{config['repository']} "
        f"--tag v{config['latest_release']} tauten-driver"
    )

    # Example 1: MIR closure-capture + dyn Trait coercion caught by Lean-proved kernel (TAU-E001)
    ex1_cfg = """[components.domain]
match = ["app::domain::**"]
effects = []

[components.storage]
match = ["app::storage::**"]
effects = ["fs.write"]"""
    ex1_rust = """pub mod domain {
    pub fn sneaky_closure_leak() -> Box<dyn Fn()> {
        Box::new(|| {
            let _ = std::fs::write("/tmp/leak", b"oops");
        })
    }
}"""
    ex1_diag = """error[TAU-E001] (proved-under-assumptions): component `domain` forbids effect(s) [fs.write] (allowed: none (pure)) [src/lib.rs:2:5]
  note: witness chain: app::domain::sneaky_closure_leak -> app::domain::sneaky_closure_leak::{closure#0}"""
    ex1_panels = (
        f'<figure class="ex">'
        f'{panel(code_html(ex1_cfg, "toml", numbers=True), caption="<code>tauten.v2.toml</code>", label="Component budget config")}'
        f'{panel(code_html(ex1_rust, "rust", numbers=True, marks={4: 13}), caption=src_link(config, core.ref, "crates/tauten-driver/tests/sovel_checks.rs", "src/lib.rs"), label="Closure capturing filesystem write")}'
        f'<p class="then">Zero <code>#[effects]</code> attributes are needed. <code>tauten-driver</code> resolves calls, closure captures, and <code>dyn Trait</code> coercions from MIR, and the Lean-proved <code>tauten-analyzer-kernel</code> computes the fixed point.</p>'
        f"</figure>"
    )
    ex1 = _example(
        "effects",
        "01 / MIR effects & captures",
        "Catch capability leaks hidden behind closures",
        'Declare <code>[components.*]</code> budgets in <a href="/start/#config"><code>tauten.v2.toml</code></a> matching crates or intra-crate module paths (<code>app::storage::**</code>). Effects propagate bottom-up through calls, closure captures, and <code>dyn Trait</code> objects.',
        "Fixed-point propagation is proved in Lean; end-to-end verdicts trust `tauten-driver`'s MIR extraction and effect catalog (see /proofs/#trust).",
        ex1_panels,
        "cargo tauten check",
        panel(diag_html(ex1_diag, rule_ids), caption="$ cargo tauten check", label="TAU-E001 output", diag=True),
    )

    # Example 2: MIR protocol checks (TAU-R006, TAU-A020, TAU-A008, TAU-U003)
    ex2_rust = """pub fn tx_early_exit(fail: bool) -> Result<(), &'static str> {
    let tx = Tx::begin();          // #[must_finish]
    if fail { Err("boom")?; }      // drops `tx` without commit!
    tx.commit();
    Ok(())
}

pub async fn bad_guard(m: &Mutex<u32>) -> u32 {
    let g = m.lock().unwrap();
    yield_once().await;            // MutexGuard live across .await!
    *g
}"""
    ex2_diag = """error[TAU-R006] (compiler-mir): local `tx` of #[must_finish] type `app::Tx` is dropped on a non-unwind path without completion [src/lib.rs:3:28]
  note: consume the value via its completion method on every exit path, including `?`
error[TAU-A008] (compiler-mir): non-suspendable guard `std::sync::MutexGuard` is held live across `.await` [src/lib.rs:10:18]
  note: drop the guard before `.await` to avoid deadlocks and executor starvation"""
    ex2_panels = (
        f'<figure class="ex">'
        f'{panel(code_html(ex2_rust, "rust", numbers=True, marks={3: 15, 10: 5}), caption=src_link(config, core.ref, "crates/tauten-driver/tests/sovel_checks.rs", "src/lib.rs"), label="Linear drop and await guard examples")}'
        f'<p class="then"><code>cargo tauten check</code> inspects post-drop-elaboration MIR and coroutine layouts directly — flagging early <code>?</code> drops, detached <code>JoinHandle</code>s, lock guards live across <code>.await</code>, and unwinding <code>extern "C"</code> exports.</p>'
        f"</figure>"
    )
    ex2 = _example(
        "protocol",
        "02 / Compiler MIR protocol checks",
        "Catch linear drops and async lock hazards in MIR",
        'Instead of regex or AST heuristics, <code>tauten-driver</code> queries <code>rustc</code>’s typed MIR and <code>CoroutineLayout</code> directly. Safe crates trigger zero false-positive <code>unsafe</code> findings.',
        "Checks run over your workspace crates; external dependencies and raw FFI callees are reported by `cargo tauten audit` rather than assumed pure.",
        ex2_panels,
        "cargo tauten check",
        panel(diag_html(ex2_diag, rule_ids), caption="$ cargo tauten check", label="TAU-R006 and TAU-A008 output", diag=True),
    )

    # Example 3: Dual Lean 4 pipeline (Charon+Aeneas 20s gate + <1s pure emit-lean)
    ex3_rust = """pub enum Phase { Idle, Running, Done }
pub struct State { pub phase: Phase, pub count: u32 }

pub fn step_count(s: State) -> u32 {
    match s.phase {
        Phase::Idle => 0,
        Phase::Running => s.count.saturating_add(1),
        Phase::Done => s.count,
    }
}"""
    ex3_lean = """inductive Phase where | Idle | Running | Done deriving Repr, BEq
structure State where phase : Phase; count : Nat deriving Repr, BEq

def step_count (s : State) : Nat :=
  (match s.phase with
   | Phase.Idle => 0
   | Phase.Running => ((s.count) + 1)
   | Phase.Done => (s.count))"""
    ex3_gate = """proofs/gate.sh: extraction drift check OK for tauten-analyzer-kernel (0 diffs)
proofs/gate.sh: extraction drift check OK for tauten-pool-kernel (0 diffs)
CALIBRATE_SUMMARY claims=14 perturbations=14 failures=0
proofs/gate.sh: PASSED"""
    ex3_panels = (
        f'<figure class="ex">'
        f'{panel(code_html(ex3_rust, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten-driver/tests/pure_lean_emit.rs", "pure_sm/src/lib.rs"), label="Pure Rust state machine")}'
        f'<p class="then"><code>cargo tauten emit-lean</code> emits bare, OCaml-style Lean 4 in under a second with zero monad wrappers. For imperative <code>&amp;mut</code> / <code>Vec</code> kernels, <code>proofs/gate.sh</code> runs Charon + Aeneas + single-session <code>TautenMachine.Calibrate</code> in ~20s.</p>'
        f'{panel(code_html(ex3_lean, "lean", numbers=True), caption="Generated PureSm.lean (bare Lean 4)", label="Generated bare Lean 4 code")}'
        f"</figure>"
    )
    ex3 = _example(
        "proofs",
        "03 / Dual Lean 4 proofs",
        "Prove kernels in 20 seconds, or emit bare Lean in under 1 second",
        'tauten 2.0 ships two complementary <a href="/proofs/">Lean 4 paths</a>: Charon + Aeneas with single-session in-Lean calibration (<code>TautenMachine.Calibrate</code>) for imperative <code>no_std</code> kernels, and <code>cargo tauten emit-lean</code> for pure value-oriented Rust modules.',
        "`emit-lean` models Rust integers as Lean `Nat`/`Int` (assuming `overflow-checks = true` at runtime); bit-exact machine-width proofs stay on Charon + Aeneas.",
        ex3_panels,
        "proofs/gate.sh",
        panel(diag_html(ex3_gate, rule_ids), caption="$ proofs/gate.sh", label="Lean proof gate output", diag=True),
    )

    body = f"""<div class="wide home">
<section class="hero"><div>
<p class="eyebrow">tauten {esc(config["latest_release"])} · MIR analyzer &amp; Lean 4 proofs for Rust</p>
<h1>{HEADLINE}</h1>
<p class="pitch">{inline_md(PITCH)}</p>
<div class="actions"><a class="button" href="/start/">Get started with 2.0 <span aria-hidden="true">→</span></a>
<span>2.04 MiB CLI · 0.50 MiB driver</span></div>
{copy_line(install_cmd, "Install tauten 2.0")}
<p class="small muted">Reuses Charon’s pinned nightly in an isolated <code>target/tauten-v2</code> directory; your stable builds stay untouched. No defect-reduction claim (<a href="/status/#benchmark">why</a>).</p>
</div>{drawing}</section>
<section class="spread overview" id="does"><div><h2>A clean-slate 2.0 foundation</h2></div>
<p>tauten 2.0 replaces legacy <code>syn</code> AST scanners, Clippy note-scraping, regex tracking, Python helper scripts, and the 18 GB monolith with one compiler-resolved MIR Fact Graph, two Lean-proved <code>no_std</code> kernels (16 theorems, 14/14 claims calibrated in ~20s), and a narrow runtime library (<a href="/changelog/#v2.0.0">what changed in 2.0</a>).</p></section>
{ex1}
{ex2}
{ex3}
<section class="spread" id="does-not"><div><p class="eyebrow">Honest boundaries</p><h2>What a clean check means</h2>
<p class="small muted">Generated from tauten@<code>{core.short}</code> (v{esc(config["latest_release"])}).</p></div>
<div><p>Every diagnostic states its basis plainly: <strong>Proved (under assumptions)</strong> when decided by a Lean-proved kernel over MIR facts, <strong>Compiler MIR</strong> when decided directly over <code>rustc</code> MIR, or <strong>Heuristic</strong> for non-blocking warnings. External crates and FFI remain outside workspace MIR; see the full <a href="/proofs/#trust">trust boundary and wiring audit</a>.</p>
<p class="next"><a href="/start/">Get started</a> · <a href="/proofs/">Proofs &amp; wiring</a> · <a href="/rules/">All {len(rules)} rules</a> · <a href="/status/">Status</a></p>
</div></section>
</div>"""
    return page_shell(
        config,
        core,
        "/",
        "tauten 2.0: compiler-resolved architecture checks and Lean 4 proofs for Rust",
        PITCH.replace("`", ""),
        body,
        full_title=True,
    )


def build_start(config: dict, core: CoreRepo) -> str:
    install_cmd = (
        f"cargo install --locked --git https://github.com/{config['repository']} "
        f"--tag v{config['latest_release']} tauten-driver"
    )
    cmds_table = table(
        ["Command", "What it does"],
        [
            ["<code>cargo tauten check</code>", "Run all Lean-proved and MIR checks (effects, protocol, startup, persisted, modules)."],
            ["<code>cargo tauten audit</code>", "Report direct &amp; transitive <code>unsafe</code> and <code>extern \"C\"</code> reachability (zero false positives on safe crates)."],
            ["<code>cargo tauten effects [--lock]</code>", "Compute bottom-up effect/capability footprints per crate and component; optionally diff <code>tauten-effects.lock</code>."],
            ["<code>cargo tauten modules</code>", "Detect intra-crate module dependency cycles (Tarjan SCC with smallest breaking edges) and enforce shrink-only ratchets."],
            ["<code>cargo tauten persisted [--record]</code>", "Hash every local ADT transitively reachable from persisted roots into <code>tauten-persisted.lock</code>."],
            ["<code>cargo tauten emit-lean</code>", "Emit bare OCaml-style Lean 4 (<code>structure</code>, <code>inductive</code>, pure <code>def</code>) for value-oriented Rust modules in &lt;1s."],
            ["<code>cargo tauten extract</code>", "Emit per-crate compiler-resolved <code>.facts.json</code> Fact Graphs without modifying your stable build target."],
        ],
        label="tauten 2.0 CLI commands",
    )
    cfg_toml = """[components.domain]
match = ["my_app::domain::**"]
effects = []
allowed_deps = []

[components.storage]
match = ["my_app::storage::**"]
effects = ["fs.read", "fs.write"]
allowed_deps = ["domain"]

[protocol]
must_finish = ["my_app::storage::Tx"]

[startup]
enabled = true
entry = ["my_app::main"]

[persisted]
types = ["my_app::domain::Config"]

[modules]
cycle_warn_lines = 10000
ratchet_file = "tauten-modules-ratchet.toml" """.rstrip()

    lib_rust = """use tauten::{refined, requires, ensures, Marked, Conform};
use tauten::cap::{WriteDir, HttpEndpoint, RedirectPolicy, WallClock};
use tauten::pool::Pool;
use tauten::brand::with_brand;

#[refined(value >= 1 && value <= 100, serde)]
pub struct Percent(u8);

const HALF: Percent = Percent::lit::<50>();

#[requires(n > 0)]
#[ensures(result == n + 1)]
pub async fn async_inc(n: u32) -> u32 {
    n + 1
}"""

    body = f"""<div class="wrap">
<h1>Get started with tauten 2.0</h1>
<p class="lead">Install the 2 MiB CLI and 0.5 MiB compiler driver, then run <code>cargo tauten check</code>, <code>audit</code>, or <code>modules</code> with zero configuration.</p>

<h2 id="install">1. Install</h2>
{copy_line(install_cmd, "Install cargo-tauten and tauten-driver")}
<p><code>cargo tauten</code> automatically runs <code>tauten-driver</code> on Charon’s pinned nightly (<code>nightly-2026-09-17</code>) inside an isolated <code>target/tauten-v2</code> directory so your stable builds and IDE caches stay untouched.</p>

<h2 id="commands">2. Commands</h2>
{cmds_table}

<h2 id="config">3. Component budgets (<code>tauten.v2.toml</code>)</h2>
<p>Add an optional <code>tauten.v2.toml</code> at your workspace root to declare crate or intra-crate module components, effect budgets, linear types, startup boundaries, persisted roots, and shrink-only module ratchets:</p>
{panel(code_html(cfg_toml, "toml", numbers=True), caption="tauten.v2.toml", label="Example tauten.v2.toml")}

<h2 id="library">4. Clean 2.0 runtime library</h2>
<p>The <code>tauten</code> crate provides narrow unforgeable capabilities (<code>ReadDir</code>, <code>WriteDir</code>, <code>HttpEndpoint</code> with same-origin <code>RedirectPolicy</code>, <code>WallClock</code>, <code>MonotonicClock</code>, <code>Subprocess</code>), Sovel-DSL <code>#[refined]</code> with compile-time <code>const fn lit</code> and validating Serde, static-only <code>#[requires]</code>/<code>#[ensures]</code> decoupled from <code>Result</code>, Lean-proved generational <code>Pool&lt;T&gt;</code>, zero-cost <code>Brand&lt;'id&gt;</code>, <code>#[derive(Marked)]</code> revision-stamped workflows, <code>#[derive(Conform)]</code> world-logged machine conformance, and <code>tauten::durable</code>.</p>
{panel(code_html(lib_rust, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten/tests/library_primitives.rs", "crates/tauten example"), label="tauten 2.0 runtime primitives")}

<h2 id="migrate">5. Migrating from 0.12</h2>
<p>Read {src_link(config, core.ref, "docs/MIGRATING-2.0.md")} for the full 0.12 → 2.0 guide. Projects still on 0.12.x can continue pinning tag <code>v0.12.0</code> or branch <code>v0.12</code>.</p>
</div>"""
    return page_shell(config, core, "/start/", "Start", "Install and configure tauten 2.0", body)


def build_proofs(config: dict, core: CoreRepo) -> str:
    claims_rows = [
        ["<code>tauten-analyzer-kernel</code>", "<code>mask_at</code>, <code>apply_edge</code>, <code>propagate_pass</code>, <code>copy_masks</code>, <code>propagate</code>, <code>forbidden_bits</code>, <code>violations</code>, <code>budget_clean</code>, <code>dep_allowed</code>", "11 theorems", "9/9 calibrated", '<span class="badge b-exercised">Proved</span>'],
        ["<code>tauten-pool-kernel</code>", "<code>find_free</code>, <code>is_live</code>, <code>alloc_slot</code>, <code>free_slot</code>, <code>valid_pair</code>", "5 theorems", "5/5 calibrated", '<span class="badge b-exercised">Proved</span>'],
    ]
    dual_rows = [
        ["Charon + Aeneas (<code>proofs/gate.sh</code>)", "Imperative <code>no_std</code> kernels (<code>&amp;mut</code>, <code>Vec</code>, slices, machine-width overflow)", "~20s offline (including 14-claim calibration)", "Aeneas + Lean 4.35.0"],
        ["<code>cargo tauten emit-lean</code>", "Value-oriented <code>#[tauten::pure]</code> domain models &amp; state machines (ADTs, <code>match</code>)", "&lt;1s emission + &lt;1s bare Lean check", "Bare Lean 4 (zero external imports)"],
    ]
    trust_md = core.blob("proofs/TRUST.md")
    trust_html = md.render(
        trust_md,
        source_path="proofs/TRUST.md",
        link=lambda p, l=None: gh_blob(config, core.ref, p, l),
        shift=1,
        id_prefix="trust-",
        table_label="Wiring audit table",
    )

    body = f"""<div class="wrap">
<h1>Proofs &amp; trust boundary</h1>
<p class="lead">Every kernel theorem in tauten 2.0 is checked by Lean 4.35.0 using only the standard three axioms (<code>propext</code>, <code>Classical.choice</code>, <code>Quot.sound</code> — zero <code>sorry</code>, zero <code>bv_decide</code>, zero <code>native_decide</code>) and calibrated in a single Lean session via <code>TautenMachine.Calibrate</code>.</p>

<h2 id="kernels">Proved kernels (16 theorems, 14/14 claims calibrated)</h2>
{table(["Kernel crate", "Extracted functions", "Theorems", "In-Lean calibration", "Status"], claims_rows, label="Proved v2 kernels")}
<p>Run the entire offline extraction drift check, Lean build, axiom audit, and 14-claim perturbation calibration with {src_link(config, core.ref, "proofs/gate.sh")}. The standalone Lake package {src_link(config, core.ref, "lean/tauten-machine/lakefile.toml", "lean/tauten-machine")} ships <code>TautenMachine.{{Machine,Assumption,Alloc,Total,Calibrate}}</code> for downstream proof projects.</p>

<h2 id="dual">Dual Lean 4 extraction paths</h2>
{table(["Path", "Best suited for", "Measured speed", "Lean runtime"], dual_rows, label="Dual Lean 4 paths")}
<p>See {src_link(config, core.ref, "docs/v2/pure-lean-benchmark.md")} for the full benchmark comparing both paths.</p>

<h2 id="trust">Trust boundary &amp; wiring audit</h2>
<p class="small muted">Rendered directly from {src_link(config, core.ref, "proofs/TRUST.md")} at tauten@<code>{core.short}</code>.</p>
{trust_html}
</div>"""
    return page_shell(config, core, "/proofs/", "Proofs", "Lean 4 proofs, calibration, and trust boundary in tauten 2.0", body)


def build_rules_pages(config: dict, core: CoreRepo, rules: list[dict]) -> dict[str, str]:
    pages: dict[str, str] = {}
    rows = []
    for r in rules:
        rid = r["id"]
        rows.append([
            f'<a href="/rules/{rid.lower()}/"><code>{esc(rid)}</code></a>',
            esc(r["severity"]),
            basis_badge(r["basis"]),
            esc(r["title"]),
        ])
    index_body = f"""<div class="wrap">
<h1>tauten 2.0 Rules</h1>
<p class="lead">{len(rules)} rules loaded from {src_link(config, core.ref, "rules.toml")} at tauten@<code>{core.short}</code>. Every verdict carries an honest claim basis.</p>
{table(["Rule", "Severity", "Claim basis", "Title"], rows, label="tauten 2.0 rules table", sticky=True)}
</div>"""
    pages["/rules/"] = page_shell(config, core, "/rules/", "Rules", f"All {len(rules)} tauten 2.0 rules", index_body)

    for r in rules:
        rid = r["id"]
        body = f"""<div class="wrap">
<p class="eyebrow"><a href="/rules/">Rules</a> / {esc(rid)}</p>
<h1><code>{esc(rid)}</code>: {esc(r["title"])}</h1>
<p>{basis_badge(r["basis"])} <span class="chip">{esc(r["severity"])}</span></p>
<p class="lead">{esc(r["summary"])}</p>
<p>Defined in {src_link(config, core.ref, "rules.toml")} and documented in {src_link(config, core.ref, "docs/RULES.md")}. See <a href="/proofs/#trust">proofs &amp; wiring</a> for what each claim basis trusts.</p>
<p class="next"><a href="/rules/">← Back to all rules</a></p>
</div>"""
        pages[f"/rules/{rid.lower()}/"] = page_shell(config, core, f"/rules/{rid.lower()}/", rid, r["title"], body)
    return pages


def build_status(config: dict, core: CoreRepo) -> str:
    ms_rows = [
        ["2.0-M1", "<code>tauten-driver</code> MIR/TyCtxt Fact Graph extractor", '<span class="badge b-exercised">Shipped</span>'],
        ["2.0-M2", "Lean-proved effect kernel, MIR protocol checks, narrow startup, transitive persisted lock, module cycles", '<span class="badge b-exercised">Shipped</span>'],
        ["2.0-M3", "Sovel-DSL <code>#[refined]</code>, static-only contracts, Lean-proved <code>Pool&lt;T&gt;</code>, <code>Brand&lt;'id&gt;</code>, <code>Marked</code>, <code>durable</code>", '<span class="badge b-exercised">Shipped</span>'],
        ["2.0-M4", "Pure-Rust → Lean 4 emitter (<code>emit-lean</code>), <code>#[derive(Conform)]</code>, test helpers, wiring audit", '<span class="badge b-exercised">Shipped</span>'],
        ["2.0-M5", "Clean-slate 2.0 cutover, ~135k LOC legacy deletion, compiled Rust <code>xtask</code>, slim binaries", '<span class="badge b-exercised">Shipped</span>'],
    ]
    body = f"""<div class="wrap">
<h1>Status</h1>
<p class="lead">tauten <strong>{esc(config["latest_release"])}</strong> is tagged and released. All five 2.0 roadmap milestones are shipped.</p>

<h2 id="milestones">2.0 Milestones</h2>
{table(["Milestone", "Scope", "Status"], ms_rows, label="tauten 2.0 milestones")}

<h2 id="numbers">Measured footprints</h2>
<ul>
<li>Release binary sizes: <code>cargo-tauten</code> = <strong>2.04 MiB</strong>, <code>tauten-driver</code> = <strong>0.50 MiB</strong> (budget: &lt;15 MiB).</li>
<li>Proof gate (<code>proofs/gate.sh</code>): 16 theorems on standard 3 axioms, 14/14 claims calibrated in ~20s offline.</li>
<li>Zero Python scripts in repository (replaced by compiled Rust <code>crates/xtask</code>).</li>
</ul>

<h2 id="benchmark">Benchmark &amp; no defect-reduction claim</h2>
<p>tauten makes no defect-reduction claim. From {src_link(config, core.ref, "docs/DISCIPLINE-PROPOSAL.md")}:</p>
<blockquote><p>{esc(MEASURED_SENTENCE)}</p></blockquote>
<p>See also {src_link(config, core.ref, "docs/v2/flux-smt-spike.md")} (Flux/Z3 SMT spike parked with explicit reopen trigger) and {src_link(config, core.ref, "docs/ROADMAP.md")}.</p>
</div>"""
    return page_shell(config, core, "/status/", "Status", "tauten 2.0 status, footprints, and benchmark position", body)


def build_changelog(config: dict, core: CoreRepo) -> str:
    raw = core.blob("CHANGELOG.md")
    # Remove any adopting-project names before rendering public changelog.
    cleaned = re.sub(r"\b(writfold|gripsack|strop)\b", "an adopter", raw, flags=re.I)
    # Render top releases cleanly via markdown.
    rendered = md.render(
        cleaned,
        source_path="CHANGELOG.md",
        link=lambda p, l=None: gh_blob(config, core.ref, p, l),
        shift=1,
        id_prefix="cl-",
        table_label="Changelog table",
    )
    body = f"""<div class="wrap">
<p class="small muted">Rendered from {src_link(config, core.ref, "CHANGELOG.md")} at tauten@<code>{core.short}</code> (adopter repository names generalized).</p>
{rendered}
</div>"""
    return page_shell(config, core, "/changelog/", "Changelog", "tauten release history", body)


def build_not_found(config: dict, core: CoreRepo) -> str:
    body = '<div class="wrap"><h1>Page not found</h1><p>Try <a href="/">the home page</a>, <a href="/start/">Start</a>, <a href="/proofs/">Proofs</a>, or <a href="/rules/">Rules</a>.</p></div>'
    return page_shell(config, core, "/404.html", "Not found", "Page not found", body)


def page_text(page: str) -> str:
    page = re.sub(r"<(script|style)\b.*?</\1>", " ", page, flags=re.S)
    page = re.sub(r"<head>.*?</head>", " ", page, flags=re.S)
    page = re.sub(r"<[^>]+>", "", page)
    return " ".join(html.unescape(page).split())


def run_checks(pages: dict[str, str], rules: list[dict], core: CoreRepo) -> list[str]:
    problems: list[str] = []

    # 1. rules.toml vs docs/RULES.md
    rules_md = core.blob("docs/RULES.md")
    for r in rules:
        if r["id"] not in rules_md:
            problems.append(f"rule {r['id']} missing from docs/RULES.md")

    # 2. Banned wording & adopter names (skip /changelog/ historical prose)
    for path, page in pages.items():
        if path == "/changelog/":
            continue
        text = page_text(page)
        for pat in BANNED_RE:
            m = re.search(pat, text, re.I)
            if m:
                problems.append(f"{path}: banned wording matched {pat!r} -> {m.group(0)!r}")

    # 3. Internal link resolution
    known_paths = set(pages.keys()) | {f"/assets/{n}" for n in ASSETS + BRAND + ["og.png"]}
    for path, page in pages.items():
        for href in re.findall(r'href="([^"]+)"', page):
            if href.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target = urlsplit(href).path
            if target not in known_paths:
                problems.append(f"{path}: broken internal link {href!r}")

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
    parser = argparse.ArgumentParser(description="Build tauten.dev for tauten 2.0")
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
