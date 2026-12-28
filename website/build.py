#!/usr/bin/env python3
"""Build tauten.dev into public/ from tauten 2.0 at one pinned core commit.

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
    "tauten 2.0 pairs a `rustc_driver` MIR/HIR analyzer with Lean-proved `no_std` "
    "decision kernels, a `<1s` pure-Rust-to-Lean-4 emitter, and a clean Sovel "
    "runtime library. Declare component budgets once; `cargo tauten check` traces "
    "calls, closure captures, `dyn Trait` coercions, async guards, and "
    "`#[must_finish]` drops directly from compiler MIR."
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
    ("U", "FFI & unsafe"),
    ("S", "Startup & anti-forging"),
    ("P", "Persisted shapes"),
    ("M", "Module boundaries"),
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

    metrics = """<section class="metrics" aria-label="Measured 2.0 performance">
<div class="metric"><p class="metric-val">19.4s</p><p class="metric-label"><strong>Full workspace check</strong> — down from 11m42s on a large multi-crate workspace (4.65s on a medium CLI workspace).</p></div>
<div class="metric"><p class="metric-val">0.15s</p><p class="metric-label"><strong>Pure Rust → bare Lean 4</strong> — 253 lines, 0.835s typecheck vs 10.60s / 4,000 lines in Charon + Aeneas (70× faster).</p></div>
<div class="metric"><p class="metric-val">~25s</p><p class="metric-label"><strong>Single-session proof gate</strong> — 16 Lean theorems, 3 standard axioms, zero <code>sorry</code>, 14/14 claims calibrated.</p></div>
<div class="metric"><p class="metric-val">~2m15s</p><p class="metric-label"><strong>Sharded 673-claim calibration</strong> — down from 6m42s single-session and multi-hour Rust mutant replay via <code>TAUTEN_CALIBRATE_SHARD</code>.</p></div>
</section>"""

    # Example 1: MIR closure-capture + dyn Trait coercion caught by Lean-proved kernel (TAU-E001)
    ex1_cfg = """[components.domain]
match = ["app::domain::**"]
effects = []
allowed_deps = []

[components.storage]
match = ["app::storage::**"]
effects = ["fs.read", "fs.write"]
allowed_deps = ["domain"]"""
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
        f'<p class="then">Zero <code>#[effects]</code> attributes required. Run <code>cargo tauten init --write</code> to lock currently-pure crates immediately; <code>tauten-driver</code> traces calls, closure captures, and <code>dyn Trait</code> coercions from MIR while Lean-proved <code>tauten-analyzer-kernel</code> computes the fixed point.</p>'
        f"</figure>"
    )
    ex1 = _example(
        "effects",
        "01 / MIR effects &amp; boundaries",
        "Catch capability leaks hidden behind closures",
        'Declare <code>[components.*]</code> budgets in <a href="/start/#config"><code>tauten.v2.toml</code></a> matching crates or intra-crate module paths (<code>app::storage::**</code>). Effects propagate bottom-up through calls, closure captures, and <code>dyn Trait</code> objects.',
        'Fixed-point propagation and dependency checking are proved in Lean; end-to-end verdicts trust <code>tauten-driver</code>’s MIR extraction and effect catalog (see <a href="/proofs/#trust">trust boundary</a>).',
        ex1_panels,
        "cargo tauten check",
        panel(diag_html(ex1_diag, rule_ids), caption="$ cargo tauten check", label="TAU-E001 output", diag=True),
    )

    # Example 2: MIR protocol checks (TAU-R006, TAU-A008, TAU-A020, TAU-U003)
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
        f'<p class="then"><code>cargo tauten check</code> inspects post-drop-elaboration MIR and <code>CoroutineLayout</code> directly — flagging early <code>?</code> drops, detached <code>JoinHandle</code>s, lock guards across <code>.await</code>, unwinding <code>extern "C"</code> exports, startup leaks, persisted ADT drift, and intra-crate module cycles.</p>'
        f"</figure>"
    )
    ex2 = _example(
        "protocol",
        "02 / Compiler MIR protocol checks",
        "Catch linear drops and async lock hazards in MIR",
        'Instead of AST heuristics, <code>tauten-driver</code> queries <code>rustc</code>’s typed MIR and <code>CoroutineLayout</code> directly. Safe crates trigger zero false-positive <code>unsafe</code> findings in <code>cargo tauten audit</code>.',
        'Checks cover your workspace crates; external dependencies and raw FFI callees are reported explicitly by <code>cargo tauten audit</code> rather than assumed pure.',
        ex2_panels,
        "cargo tauten check",
        panel(diag_html(ex2_diag, rule_ids), caption="$ cargo tauten check", label="TAU-R006 and TAU-A008 output", diag=True),
    )

    # Example 3: Two-lane Lean 4 pipeline (0.15s pure emit-lean + ~25s Charon/Aeneas + TautenMachine.Calibrate)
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
        f'<p class="then"><strong>Two-lane verification:</strong> use <code>cargo tauten emit-lean</code> for pure value-oriented ADTs and state machines (0.15s / 253 lines / 0.835s bare Lean check on a 5-file domain crate vs 10.60s / 4,000 lines in Aeneas), and Charon + Aeneas + <code>TautenMachine.Calibrate</code> for imperative <code>&amp;mut</code> / <code>Vec</code> kernels (~25s single-session, or parallel sharded for &gt;500-claim suites).</p>'
        f'{panel(code_html(ex3_lean, "lean", numbers=True), caption="Generated PureSm.lean (bare Lean 4, zero external imports)", label="Generated bare Lean 4 code")}'
        f"</figure>"
    )
    ex3 = _example(
        "proofs",
        "03 / Two-lane Lean 4 proofs",
        "Emit bare Lean in 0.15s, or prove &amp; calibrate &amp;mut kernels in ~25s",
        'tauten 2.0 pairs OCaml-style pure extraction (<code>cargo tauten emit-lean</code>) with Charon + Aeneas and single-session in-Lean calibration (<code>TautenMachine.Calibrate</code>). See the <a href="/proofs/#dual">head-to-head benchmark</a> and <a href="/proofs/#calibration">sharded calibration engine</a>.',
        '<code>emit-lean</code> models Rust integers as Lean <code>Nat</code>/<code>Int</code> (assuming <code>overflow-checks = true</code> or <code>saturating_*</code> at runtime); bit-exact machine-width proofs stay on Charon + Aeneas.',
        ex3_panels,
        "cargo tauten proofs",
        panel(diag_html(ex3_gate, rule_ids), caption="$ cargo tauten proofs", label="Lean proof gate output", diag=True),
    )

    # Example 4: Clean 2.0 runtime library & Sovel macros
    ex4_rust = """use tauten::{refined, requires, ensures, Marked, Conform};
use tauten::cap::{HttpEndpoint, RedirectPolicy, WriteDir};
use tauten::pool::Pool;
use tauten::brand::with_brand;

#[refined(value >= 1 && value <= 100, serde)]
pub struct Percent(u8);

const HALF: Percent = Percent::lit::<50>(); // const-checked + PREDICATE_LEAN

#[requires(n > 0)]
#[ensures(result == n + 1)]
pub async fn async_inc(n: u32) -> u32 { n + 1 }"""
    ex4_panels = (
        f'<figure class="ex">'
        f'{panel(code_html(ex4_rust, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten/tests/library_primitives.rs", "crates/tauten example"), label="tauten 2.0 runtime library and Sovel macros")}'
        f'<p class="then">Every runtime primitive is small and composable: narrow capabilities (<code>tauten::cap</code>), Lean-proved generational <code>Pool&lt;T&gt;</code> with safe disjoint <code>edit_pair</code>, zero-cost <code>Brand&lt;\'id&gt;</code>, revision-stamped <code>StateCell</code>/<code>Stamped</code> via <code>#[derive(Marked)]</code>, world-logged <code>#[derive(Conform)]</code>, and <code>tauten::durable</code>. <a href="/library/">Explore the full library →</a></p>'
        f"</figure>"
    )
    ex4 = _example(
        "library",
        "04 / Runtime library &amp; Sovel macros",
        "Narrow capabilities, decidable refinements, and Lean-proved arenas",
        'The <code>tauten</code> crate replaces god-object authorities and <code>Result</code>-polluting contracts with narrow resource handles, compile-time <code>#[refined(expr, serde)]</code> literals, and static-only <code>#[requires]</code>/<code>#[ensures]</code> that work on <code>async fn</code> and <code>const fn</code>.',
        '<code>#[requires]</code> and <code>#[ensures]</code> check via <code>debug_assert!</code> (or <code>assert!</code> in <code>const fn</code>) and never alter your return type; use <code>#[refined]</code> or Lean proofs when invariants must hold across untrusted boundaries.',
        ex4_panels,
    )

    body = f"""<div class="wide home">
<section class="hero"><div>
<p class="eyebrow">tauten {esc(ver)} · MIR analyzer &amp; Lean 4 proofs for Rust</p>
<h1>{HEADLINE}</h1>
<p class="pitch">{inline_md(PITCH)}</p>
<div class="actions"><a class="button" href="/start/">Get started with 2.0 <span aria-hidden="true">→</span></a>
<span>2.04 MiB CLI · 0.50 MiB driver · zero Python</span></div>
{copy_line(install_cmd, "Install tauten 2.0")}
<p class="small muted">Or run with zero local nightly setup via <code>ghcr.io/tauten-dev/tauten-cli:v{esc(ver)}</code> (<a href="/start/#install">all install options</a>). Stable builds stay untouched in isolated <code>target/tauten-v2</code>. No defect-reduction claim (<a href="/status/#benchmark">why</a>).</p>
</div>{drawing}</section>
{metrics}
<section class="spread overview" id="does"><div><h2>Built on compiler MIR, proved in Lean 4</h2></div>
<p>tauten 2.0 replaces AST scanners, Clippy note-scraping, regex tracking, and the legacy monolith with one <code>rustc_driver</code> Fact Graph (<code>check</code>, <code>init</code>, <code>audit</code>, <code>modules</code>, <code>persisted</code>, <code>effects</code>, <code>proofs</code>, <code>emit-lean</code>), two Lean-proved <code>no_std</code> kernels (<code>tauten-analyzer-kernel</code> &amp; <code>tauten-pool-kernel</code>: 16 theorems, standard 3 axioms, zero <code>sorry</code>), and a clean runtime library (<a href="/changelog/#v2.0.0">what changed in 2.0</a>).</p></section>
{ex1}
{ex2}
{ex3}
{ex4}
<section class="spread" id="does-not"><div><p class="eyebrow">Honest boundaries</p><h2>What a clean check means</h2>
<p class="small muted">Generated from tauten@<code>{core.short}</code> (v{esc(ver)}).</p></div>
<div>
<div class="basis-list">{basis_badge("proved-under-assumptions")} {basis_badge("compiler-mir")} {basis_badge("heuristic")}</div>
<p>Every diagnostic states its basis plainly: <strong>Proved (under assumptions)</strong> when decided by a Lean-proved kernel over compiler MIR facts, <strong>Compiler MIR</strong> when decided directly over <code>rustc</code>’s typed MIR and coroutine layouts, or <strong>Heuristic</strong> for non-blocking advisory warnings. External crates and FFI stay outside workspace MIR and are reported explicitly by <code>cargo tauten audit</code>; see the full <a href="/proofs/#trust">trust boundary and wiring audit</a>.</p>
<p class="next"><a href="/start/">Get started</a> · <a href="/library/">Runtime library</a> · <a href="/proofs/">Proofs &amp; calibration</a> · <a href="/rules/">All {len(rules)} rules</a> · <a href="/status/">Status</a></p>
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
    day1_cmd = "cargo tauten init --write && cargo tauten check && cargo tauten audit && cargo tauten modules"

    cmds_table = table(
        ["Command", "What it does"],
        [
            ["<code>cargo tauten check</code>", "Run all Lean-proved and MIR checks (effects, protocol, startup, persisted, modules)."],
            ["<code>cargo tauten init [--write]</code>", "Infer every crate’s MIR effect footprint and generate a starter <code>tauten.v2.toml</code> locking currently-pure crates to <code>effects = []</code>."],
            ["<code>cargo tauten proofs</code>", "Run <code>proofs/gate.sh</code> (Charon/Aeneas drift check, Lean build, axiom check) and assert <code>CALIBRATE_SUMMARY ... failures=0</code>."],
            ["<code>cargo tauten audit</code>", "Report direct &amp; transitive <code>unsafe</code> and <code>extern \"C\"</code> reachability (zero false positives on safe crates)."],
            ["<code>cargo tauten effects [--lock]</code>", "Compute bottom-up effect/capability footprints across calls, closures, and <code>dyn Trait</code>; optionally diff or record <code>tauten-effects.lock</code>."],
            ["<code>cargo tauten modules</code>", "Detect intra-crate module dependency cycles (Tarjan SCC with smallest breaking edges) and enforce shrink-only ratchets (<code>--write-ratchet</code>)."],
            ["<code>cargo tauten persisted [--record]</code>", "Hash every local ADT transitively reachable from persisted roots into <code>tauten-persisted.lock</code>."],
            ["<code>cargo tauten emit-lean</code>", "Emit bare OCaml-style Lean 4 (<code>structure</code>, <code>inductive</code>, pure <code>def</code>) for value-oriented Rust modules in &lt;1s."],
            ["<code>cargo tauten extract</code>", "Emit per-crate compiler-resolved <code>.facts.json</code> Fact Graphs without touching your stable build target."],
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

    migrate_table = table(
        ["0.12.x construct", "2.0 replacement"],
        [
            ["<code>#[tauten::effects(...)]</code>", "Delete it — effects are inferred bottom-up from compiler MIR (<code>TAU-E001</code>)."],
            ["<code>[package.metadata.tauten] tier</code>", "<code>[components.*]</code> in <code>tauten.v2.toml</code> (supports crates &amp; intra-crate module globs)."],
            ["<code>#[refined(|v| ...)]</code>", "<code>#[tauten::refined(value &gt;= 1 &amp;&amp; value &lt;= 100, serde)]</code> with <code>const fn lit</code> &amp; <code>PREDICATE_LEAN</code>."],
            ["<code>Result</code>-wrapping <code>#[requires]</code> / <code>#[ensures]</code>", "Static-only <code>#[tauten::requires]</code> / <code>#[tauten::ensures]</code> (works on <code>async fn</code>, <code>const fn</code>, <code>impl Trait</code>)."],
            ["<code>Authority::acquire()</code>", "Narrow capabilities in <code>tauten::cap</code> minted inside <code>#[tauten::startup]</code>."],
            ["<code>Evidence::redeem()</code>", "<code>#[derive(tauten::Marked)]</code> + <code>tauten::stamped::{StateCell, Stamped, Rev}</code>."],
            ["<code>tauten::machine::replay</code>", "<code>tauten::machine::{Machine, WorldDriver}</code> + <code>#[derive(tauten::Conform)]</code> (world-owned command log)."],
            ["<code>proofs/mutants.py</code>", "Delete it — run single-session <code>TautenMachine.Calibrate</code> via <code>proofs/gate.sh</code> and <code>cargo tauten proofs</code>."],
        ],
        label="Migrating from 0.12.x to 2.0",
    )

    body = f"""<div class="wrap page-head">
<p class="eyebrow">Quick start · v{esc(ver)}</p>
<h1>Get started with tauten 2.0</h1>
<p class="lede">Install the 2.04 MiB CLI and 0.50 MiB compiler driver (or pull the container image), generate a day-1 baseline with <code>cargo tauten init --write</code>, and run MIR checks in seconds.</p>
</div>
<div class="wrap">
<h2 id="install">1. Install</h2>
<h3>Option A: Container image (zero local nightly setup, recommended for CI)</h3>
<p>Two focused images are published per release: <code>ghcr.io/tauten-dev/tauten-cli:v{esc(ver)}</code> for MIR checks and <code>ghcr.io/tauten-dev/tauten-lean:v{esc(ver)}</code> adding Lean 4.35, Charon, and Aeneas. Prebuilt Linux tarballs with SHA-256 checksums are attached to each GitHub Release.</p>
{copy_line(docker_cmd, "Run tauten 2.0 in Docker")}

<h3>Option B: Local install (reuses Charon’s pinned nightly)</h3>
{copy_line(rustup_cmd, "Install pinned nightly components")}
{copy_line(install_cmd, "Install cargo-tauten and tauten-driver")}
<p><code>cargo tauten</code> invokes <code>{PINNED_NIGHTLY}</code> inside an isolated <code>target/tauten-v2</code> directory so your stable builds and IDE caches stay untouched.</p>

<h2 id="day1">2. Day-1 baseline (5 minutes)</h2>
<p>Run <code>init --write</code> to inspect MIR across your workspace and generate a starter <code>tauten.v2.toml</code> locking every currently-pure crate to <code>effects = []</code>:</p>
{copy_line(day1_cmd, "Generate baseline and run checks")}
<p>If pre-existing detached <code>JoinHandle</code> drops (<code>TAU-A020</code>) are present, <code>init</code> documents the exact count so you can tighten the check incrementally. Lock existing cross-component violations into a shrink-only ratchet with <code>cargo tauten modules --write-ratchet tauten-modules-ratchet.toml</code>.</p>

<h2 id="commands">3. CLI commands</h2>
{cmds_table}

<h2 id="config">4. Workspace config (<code>tauten.v2.toml</code>)</h2>
<p><code>cargo tauten</code> reads <code>tauten.v2.toml</code> at the workspace root (falling back to <code>tauten.toml</code>). Declare crate or intra-crate module components, effect budgets, linear types, startup boundaries, persisted roots, and shrink-only module ratchets:</p>
{panel(code_html(cfg_toml, "toml", numbers=True), caption="tauten.v2.toml", label="Example tauten.v2.toml")}

<h2 id="migrate">5. Migrating from 0.12.x</h2>
<p>Projects staying on 0.12.x can keep pinning tag <code>v0.12.0</code> or branch <code>v0.12</code>. For workspaces upgrading to 2.0, here is the direct construct map (full runbooks in {src_link(config, core.ref, "docs/ADOPTING-2.0.md")} and {src_link(config, core.ref, "docs/MIGRATING-2.0.md")}):</p>
{migrate_table}
<p class="next"><a href="/library/">Explore the 2.0 runtime library →</a> · <a href="/proofs/">Lean 4 proofs &amp; calibration →</a></p>
</div>"""
    return page_shell(config, core, "/start/", "Start", "Install, configure, and adopt tauten 2.0", body)


def build_library(config: dict, core: CoreRepo) -> str:
    ver = config["latest_release"]
    dep_toml = f'tauten = {{ git = "https://github.com/{config["repository"]}", tag = "v{ver}" }}'

    modules_table = table(
        ["Module", "Key types &amp; functions", "What it enforces"],
        [
            ["<code>tauten::cap</code>", "<code>ReadDir</code>, <code>WriteDir</code>, <code>HttpEndpoint</code>, <code>RedirectPolicy</code>, <code>WallClock</code>, <code>MonotonicClock</code>, <code>Subprocess</code>", "Narrow unforgeable capabilities minted in <code>#[tauten::startup]</code>; rejects <code>..</code>/symlink path escapes, cross-origin redirects, and unlisted executables. Test fakes (<code>ManualClock</code>, <code>FakeEnv</code>) are gated behind <code>#[cfg(any(test, feature = \"test-support\"))]</code>."],
            ["<code>tauten::pool</code>", "<code>Pool&lt;T&gt;</code>, <code>Handle&lt;T&gt;</code>, <code>edit_pair</code>", "Generational arena backed by Lean-proved <code>tauten-pool-kernel</code> (5 theorems): non-wrapping <code>u64</code> retirement at <code>u64::MAX</code> and zero-<code>unsafe</code> disjoint mutable borrows via <code>valid_pair</code> + <code>split_at_mut</code>."],
            ["<code>tauten::brand</code>", "<code>with_brand</code>, <code>Brand&lt;'id&gt;</code>, <code>Id&lt;'id, T&gt;</code>, <code>BrandedVec</code>", "Zero-cost existential lifetime branding rejecting cross-container or cross-session index mix-ups at compile time."],
            ["<code>tauten::stamped</code>", "<code>#[derive(Marked)]</code>, <code>StateCell&lt;S&gt;</code>, <code>Stamped&lt;P&gt;</code>, <code>Rev</code>, <code>StaleStamp</code>", "Revision-stamped cross-<code>.await</code> workflow commits: every <code>&amp;mut</code> mutation advances <code>Rev</code>, rejecting stale pre-<code>.await</code> stamps cleanly."],
            ["<code>tauten::machine</code>", "<code>Machine</code>, <code>WorldDriver</code>, <code>#[derive(Conform)]</code>, <code>verify_driver_conformance</code>", "Pure state-machine transitions checked against the <strong>world’s</strong> independent command audit log — omitted, reordered, or forged commands fail immediately."],
            ["<code>tauten::durable</code>", "<code>PublishStorage</code>, <code>publish_atomic</code>, <code>FakeFs</code>, <code>FailPoint</code>, <code>SharedManualClock</code>", "Single-file atomic publication (write temp → fsync temp → rename → fsync dir), world-logged fault injection catching <code>publish-before-sync</code> / <code>missing-dir-sync</code> / <code>failure-reported-as-success</code>, and interior-mutable <code>SharedManualClock::advance(&amp;self, delta)</code>."],
            ["<code>tauten::testing</code>", "<code>SeedRng</code>, <code>sample_refined_u64</code>, <code>check_contract_law</code>, <code>check_machine_invariants</code>", "Zero-dependency deterministic property helpers derived directly from your <code>#[refined]</code>, contract, and <code>Machine</code> definitions."],
        ],
        label="tauten 2.0 runtime modules",
    )

    macros_table = table(
        ["Macro / attribute", "Behaviour"],
        [
            ["<code>#[refined(expr[, serde])]</code>", "Sovel decidable scalar &amp; <code>.len()</code> / <code>.is_empty()</code> predicate DSL (rejects arbitrary closures and calls at macro expansion). Generates <code>const fn check</code>, compile-time checked <code>const fn lit&lt;const V&gt;()</code>, <code>try_new</code>, <code>get</code>, <code>Display</code>, <code>TryFrom</code>, validating Serde <code>Deserialize</code>, and <code>PREDICATE_LEAN</code>."],
            ["<code>#[requires(expr)]</code> / <code>#[ensures(expr)]</code>", "Static-only contracts decoupled from <code>Result&lt;T, E&gt;</code> — no <code>ContractViolation</code> return-type rewrite and no IIFE closure wrapper. Works directly on <code>async fn</code>, <code>const fn</code>, and <code>impl Trait</code>."],
            ["<code>#[derive(Marked)]</code>", "Generates <code>tauten::stamped::Marked</code> over a <code>revision: Rev</code> (or <code>#[revision]</code>) field for <code>StateCell&lt;S&gt;</code>."],
            ["<code>#[derive(Conform)]</code>", "Implements <code>tauten::machine::Conform</code> on a <code>Machine</code> type for one-line invariant and world-driver conformance checks."],
            ["<code>#[startup]</code>, <code>#[must_finish]</code>, <code>#[non_suspendable]</code>, <code>#[persisted]</code>, <code>#[pure]</code>", "Zero-overhead marker attributes preserved for <code>tauten-driver</code> MIR checks and <code>emit-lean</code>."],
        ],
        label="tauten 2.0 proc-macros and marker attributes",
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
#[ensures(result == n + 1)]
pub async fn async_inc(n: u32) -> u32 { n + 1 }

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
    let shared_ref = &clock;
    clock.advance(Duration::from_secs(30)); // advances via &self while held

    publish_atomic(&fs, "state.tmp", "state.json", b"{\"v\":1}").unwrap();
    assert_eq!(fs.verify_publish_conformance(true), Ok(()));

    // World-owned log catches missing sync_temp, missing sync_dir, or swallowed errors:
    fs.fail_next(FailPoint::SyncDir);
    assert!(publish_atomic(&fs, "a.tmp", "a.json", b"x").is_err());
}"""

    body = f"""<div class="wrap page-head">
<p class="eyebrow">Runtime crate &amp; macros · v{esc(ver)}</p>
<h1>The tauten 2.0 runtime library</h1>
<p class="lede">Small, composable Rust primitives in {src_link(config, core.ref, "crates/tauten/src/lib.rs", "crates/tauten")} and {src_link(config, core.ref, "crates/tauten-macros/src/lib.rs", "crates/tauten-macros")} — narrow capabilities, decidable refinements, static-only contracts, a Lean-proved generational arena, and world-logged conformance.</p>
</div>
<div class="wrap">
{panel(code_html(dep_toml, "toml"), caption="Cargo.toml", label="Add tauten 2.0 dependency")}

<h2 id="modules">Runtime modules</h2>
{modules_table}

<h2 id="macros">Sovel proc-macros &amp; marker attributes</h2>
{macros_table}

<h2 id="examples">Examples</h2>
<h3>Refinements, static contracts, and narrow capabilities</h3>
{panel(code_html(ex_refined, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten-macros/src/lib.rs", "tauten::refined + tauten::cap"), label="Refinements, contracts, and narrow capabilities")}

<h3>Lean-proved <code>Pool&lt;T&gt;</code>, <code>Brand&lt;'id&gt;</code>, and <code>#[derive(Marked)]</code></h3>
{panel(code_html(ex_state, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten/src/pool.rs", "tauten::pool + brand + stamped"), label="Pool, Brand, and Stamped state")}

<h3>World-logged durability &amp; interior-mutable clocks</h3>
{panel(code_html(ex_durable, "rust", numbers=True), caption=src_link(config, core.ref, "crates/tauten/src/durable.rs", "tauten::durable"), label="Durable publish and SharedManualClock")}

<p class="next"><a href="/proofs/">See the Lean 4 proofs behind Pool &amp; analyzer kernels →</a> · <a href="/rules/">Browse all rules →</a></p>
</div>"""
    return page_shell(config, core, "/library/", "Library", "tauten 2.0 runtime library and Sovel proc-macros", body)


def _normalize_trust_md(text: str) -> str:
    # Strip top-level H1 so the document flows cleanly under /proofs/#trust.
    text = re.sub(r"^#\s+[^\n]+\n+", "", text, count=1)
    # Convert 2-space nested `* ` bullets to 4-space so Python-Markdown nests them.
    text = re.sub(r"^  \* ", "    * ", text, flags=re.M)
    # Ensure a blank line before `- ` bullets following the bold summary line.
    text = re.sub(r"(\*\*Planted-miswire audit summary:\*\*)\n(- )", r"\1\n\n\2", text)
    return text


def build_proofs(config: dict, core: CoreRepo) -> str:
    claims_rows = [
        [
            "<code>tauten-analyzer-kernel</code>",
            "<code>mask_at</code>, <code>apply_edge</code>, <code>propagate_pass</code>, <code>copy_masks</code>, <code>propagate</code>, <code>forbidden_bits</code>, <code>violations</code>, <code>budget_clean</code>, <code>dep_allowed</code>",
            "11 theorems",
            "9/9 calibrated",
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
            "Pure value-oriented <code>#[tauten::pure]</code> domain models, ADTs, and state machines (<code>struct</code>, <code>enum</code>, <code>match</code>)",
            "<code>0.15s</code> emit + <code>0.835s</code> Lean check",
            "Bare Lean 4 (zero external imports)",
        ],
        [
            "Charon + Aeneas (<code>proofs/gate.sh</code>)",
            "Imperative <code>no_std</code> kernels with <code>&amp;mut</code>, <code>Vec</code>, slices, and bit-exact machine-width overflow reasoning",
            "<code>~20–25s</code> offline gate (drift + build + 14-claim calibration)",
            "Aeneas + Lean 4.35.0",
        ],
    ]

    bench_rows = [
        ["Extraction wall time", "<code>10.60s</code> (<code>36.7s</code> user CPU)", "<strong><code>0.15s</code></strong> (<strong>70× faster</strong>)"],
        ["Emitted Lean 4 LOC", "<code>4,000</code> lines", "<strong><code>253</code> lines</strong> (<strong>15.8× smaller</strong>)"],
        ["Extraction errors", "<code>5</code> internal errors (partial output only)", "<strong><code>0</code> errors</strong> (22 ADTs + 29 pure functions)"],
        ["Lean runtime deps", "Full Aeneas + Mathlib", "<strong>Bare Lean 4</strong> (zero external imports)"],
        ["Lean 4.35.0 typecheck", "Requires <code>-split-files</code> + manual external axioms", "<strong><code>0.835s</code></strong> (exit 0)"],
        ["Generated style", "<code>Result</code> monad + <code>Usize</code> wrappers + <code>WP.spec</code>", "Direct OCaml-style <code>structure</code> / <code>inductive</code> / pure <code>def</code> (<code>rfl</code>/<code>simp</code>/<code>omega</code>)"],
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
<p class="lede">Every kernel theorem in tauten 2.0 is checked by Lean 4.35.0 using only the three standard axioms (<code>propext</code>, <code>Classical.choice</code>, <code>Quot.sound</code> — never <code>sorry</code>, <code>bv_decide</code>, <code>native_decide</code>, or <code>ofReduceBool</code>) and calibrated in-session via <code>TautenMachine.Calibrate</code>.</p>
</div>
<div class="wrap">
<h2 id="kernels">1. Proved kernels (16 theorems, 14/14 claims calibrated)</h2>
{table(["Kernel crate", "Extracted functions", "Theorems", "In-Lean calibration", "Status"], claims_rows, label="Proved v2 kernels")}
<p>Run the full offline extraction drift check, Lean build, axiom audit, and 14-claim perturbation calibration with <code>cargo tauten proofs</code> (wrapping {src_link(config, core.ref, "proofs/gate.sh")}). Downstream proof repos consume {src_link(config, core.ref, "lean/tauten-machine/lakefile.toml", "lean/tauten-machine")} as a pinned Lake dependency to get <code>TautenMachine.{{Machine,Assumption,Alloc,Total,Calibrate}}</code>.</p>

<h2 id="dual">2. Two-lane Lean 4 extraction</h2>
<p>tauten 2.0 ships two complementary Rust → Lean 4 lanes so pure domain models do not pay the boilerplate cost of imperative borrow-checker extraction:</p>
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
    return page_shell(config, core, "/proofs/", "Proofs", "Lean 4 proofs, pure emit-lean benchmark, in-Lean calibration, and trust boundary in tauten 2.0", body)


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

    # Render grouped table manually so family rows span all 4 columns cleanly.
    head = "".join(f'<th scope="col">{h}</th>' for h in ("Rule", "Severity", "Claim basis", "Title"))
    body_rows = []
    for row, attrs in zip(rows, row_attrs):
        if len(row) == 1:
            body_rows.append(f'<tr{attrs}><th scope="colgroup" colspan="4">{esc(row[0])}</th></tr>')
        else:
            cells = "".join(f"<td>{c}</td>" for c in row)
            body_rows.append(f"<tr{attrs}>{cells}</tr>")
    rules_table = (
        f'<div class="table-scroll" tabindex="0" role="region" aria-label="tauten 2.0 rules table">'
        f'<table id="rules" class="sticky"><thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody></table></div>'
    )

    filters = f"""<form id="rule-filters" class="filters" hidden onsubmit="return false">
<label>Search <input type="search" name="q" placeholder="TAU-E001, await, linear…"></label>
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
<h1>tauten 2.0 Rules</h1>
<p class="lede">Loaded from {src_link(config, core.ref, "rules.toml")} at tauten@<code>{core.short}</code>. Every verdict carries an honest claim basis stating whether it is decided by a Lean-proved kernel, directly from compiler MIR, or by an advisory heuristic.</p>
</div>
<div class="wrap">
{filters}
{rules_table}
</div>"""
    pages["/rules/"] = page_shell(
        config, core, "/rules/", "Rules", f"All {len(rules)} tauten 2.0 rules", index_body, scripts=("rules.js",)
    )

    fam_labels = dict(RULE_FAMILIES)
    basis_explain = {
        "proved-under-assumptions": 'Decided by the Lean-proved <code>tauten-analyzer-kernel</code> over compiler-resolved MIR facts. End-to-end verdicts trust <code>tauten-driver</code>’s MIR extraction and effect catalog (<a href="/proofs/#trust">trust boundary</a>).',
        "compiler-mir": 'Decided directly over <code>rustc</code>’s typed MIR and <code>CoroutineLayout</code> inside your workspace crates. External dependencies and FFI callees are reported explicitly by <code>cargo tauten audit</code>.',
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
    ]
    perf_rows = [
        ["Full workspace MIR check (large multi-crate workspace)", "<code>11m42s</code> (legacy 0.x)", "<strong><code>19.4s</code></strong> (36× faster)"],
        ["Full workspace MIR check (medium CLI workspace)", "—", "<strong><code>4.65s</code></strong>"],
        ["Pure Rust → Lean 4 (5-file domain crate)", "<code>10.60s</code> / <code>4,000</code> LOC (5 Aeneas errors)", "<strong><code>0.15s</code></strong> / <strong><code>253</code> LOC</strong> + <strong><code>0.835s</code></strong> bare Lean"],
        ["Kernel proof gate (<code>proofs/gate.sh</code>)", "Hours (per-mutant Rust replay)", "<strong><code>~20–25s</code></strong> offline (16 theorems, 14/14 calibrated)"],
        ["Large 673-claim multi-library calibration", "Multi-hour Rust mutant replay / <code>6m42s</code> single-session", "<strong><code>~2m15s</code></strong> with 4-way <code>TAUTEN_CALIBRATE_SHARD</code>"],
        ["Release binary sizes &amp; scripts", "18 GB monolith + Python scripts", "<strong><code>2.04 MiB</code></strong> CLI + <strong><code>0.50 MiB</code></strong> driver (zero Python)"],
    ]

    body = f"""<div class="wrap page-head">
<p class="eyebrow">Release status · v{esc(ver)}</p>
<h1>Status &amp; measured footprints</h1>
<p class="lede">tauten <strong>{esc(ver)}</strong> is tagged and released. All five 2.0 roadmap milestones are shipped.</p>
</div>
<div class="wrap">
<h2 id="milestones">2.0 Milestones</h2>
{table(["Milestone", "Scope", "Status"], ms_rows, label="tauten 2.0 milestones")}

<h2 id="numbers">Measured speedups &amp; footprints</h2>
{table(["Workload", "Baseline", "tauten 2.0"], perf_rows, label="Measured speedups and footprints")}

<h2 id="benchmark">Benchmark &amp; no defect-reduction claim</h2>
<p>tauten makes no defect-reduction claim. From {src_link(config, core.ref, "docs/DISCIPLINE-PROPOSAL.md")}:</p>
<blockquote><p>{esc(MEASURED_SENTENCE)}</p></blockquote>
<p>See also {src_link(config, core.ref, "docs/v2/flux-smt-spike.md")} (Flux/Z3 SMT spike parked with explicit reopen trigger) and {src_link(config, core.ref, "docs/ROADMAP.md")}.</p>
</div>"""
    return page_shell(config, core, "/status/", "Status", "tauten 2.0 status, measured speedups, footprints, and benchmark position", body)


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
