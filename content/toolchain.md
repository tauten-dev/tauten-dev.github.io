+++
url = "/toolchain/"
title = "The 3.0 toolchain in plain English"
description = "How froe, assay, and tauten fit together — what each tool checks, when a human runs it, and how an idea goes from froe.toml to a shipped Rust tool."
section = "toolchain"
design = false
+++

<section class="hero" aria-labelledby="toolchain-title">

<p class="eyebrow is-dual"><span class="dot dot-brand" aria-hidden="true"></span><span class="dot dot-link" aria-hidden="true"></span>tauten-dev 3.0 Toolchain · Plain-English Guide</p>

<h1 id="toolchain-title">Three small tools, <em>one honest gauntlet.</em></h1>

<p class="lede">Software built with AI agents drifts in three different ways: tools quietly bloat into monoliths, design models turn green because their checks can never fail, and Rust refactors silently weaken yesterday’s bar. Instead of one giant framework, <strong>tauten-dev</strong> splits the job into three small, standalone tools — one for each failure mode.</p>

<div class="hero-actions">
<a class="btn btn-primary" href="#tools">Meet the three tools <span aria-hidden="true">↓</span></a>
<a class="btn btn-brand" href="#workflow">Step-by-step workflow</a>
<a class="btn btn-copper" href="#cheatsheet">Which tool do I run?</a>
</div>

</section>

<section class="band" aria-labelledby="pipeline">
<div class="band-head">
<p class="band-kicker">The Big Picture</p>

## How the three tools connect {#pipeline}

Each tool is a standalone CLI with deterministic JSON/JSONL output and strict exit codes (<code>0</code> pass, <code>1</code> refuse, <code>2</code> usage or parse error). You only run the stages your tool actually needs.

</div>

<% show "toolchain-pipeline" %>

</section>

<section class="band" aria-labelledby="tools">
<div class="band-head">
<p class="band-kicker">The Three Tools</p>

## What each tool does and when to run it {#tools}

Every tool answers one plain question before you move to the next stage. Status badges below are honest about what is shipped today versus what is still being built.

</div>

<% show "toolchain-detail" %>

</section>

<section class="band" aria-labelledby="workflow">
<div class="band-head">
<p class="band-kicker">Human Workflow</p>

## How a human actually uses the toolchain, step by step {#workflow}

Here is the real day-to-day path from a rough product idea to a shipped tool — whether you are writing the code yourself or steering an AI agent.

</div>

<ol class="workflow-list">
<li class="workflow-step step-shipped">
<div class="workflow-step-num" aria-hidden="true">1</div>
<div class="workflow-step-body">
<div class="workflow-step-head">
<h3>Start with a raw idea and write a short <code>froe.toml</code></h3>
<span class="status-pill status-shipped">froe · Shipped</span>
</div>
<p>Before opening a Rust file, list what durable state the tool owns, its primitive verbs, its flags, and any JSONL seams it reads or writes. Run <code>froe check froe.toml</code> and <code>froe seam</code> across your suite. If <code>froe cleave</code> finds two unrelated crash zones, split the tool now while it is still 40 lines of TOML.</p>
</div>
</li>
<li class="workflow-step step-progress">
<div class="workflow-step-num" aria-hidden="true">2</div>
<div class="workflow-step-body">
<div class="workflow-step-head">
<h3>Model the crash &amp; authority boundary in Alloy 6</h3>
<span class="status-pill status-progress">assay · In Progress</span>
</div>
<p>If your tool writes durable state (files, locks, ledgers), write a tiny Alloy 6 model (<code>.als</code>) of crashes and concurrent actors. Run <code>assay</code> (or <code>tools/alloy-referee</code> today) to prove every <code>check</code> can actually fail via <code>Breach_&lt;Check&gt;</code> and AST mutants, then review the comment-stripped model. <strong>Stateless tools skip this step completely</strong> — <code>froe</code> itself owns zero durable state and needs no Alloy model.</p>
</div>
</li>
<li class="workflow-step step-spec">
<div class="workflow-step-num" aria-hidden="true">3</div>
<div class="workflow-step-body">
<div class="workflow-step-head">
<h3>Write pure Ring-0 Rust decisions and laws</h3>
<span class="status-pill status-spec">tauten · Tiers a &amp; b</span>
</div>
<p>Put pure decisions and state-machine transitions in a Ring-0 kernel crate with zero raw I/O, and state the laws right in Rust. On every edit, tier <code>a</code> (<code>10 s</code>) refuses missing laws or unresolvable rules inside the compiler; on every test run, tier <code>b</code> (<code>60 s</code>) runs cases, drawn inputs, and a fast crash world to catch bugs early.</p>
</div>
</li>
<li class="workflow-step step-spec">
<div class="workflow-step-num" aria-hidden="true">4</div>
<div class="workflow-step-body">
<div class="workflow-step-head">
<h3>Prove decisions and replay the hostile world</h3>
<span class="status-pill status-spec">tauten · Tier c</span>
</div>
<p>Before merging, tier <code>c</code> (<code>10 m</code>) checks pure decisions for all inputs (Verus/Lean proofs) and drives your state machine through deeper partial writes, kills, power loss, and concurrent processes — replaying traces on the real compiled binary so the model and executable cannot drift apart.</p>
</div>
</li>
<li class="workflow-step step-spec">
<div class="workflow-step-num" aria-hidden="true">5</div>
<div class="workflow-step-body">
<div class="workflow-step-head">
<h3>Qualify once against the single linear baseline on <code>main</code></h3>
<span class="status-pill status-spec">tauten · Tier d</span>
</div>
<p>On a clean checkout with zero cache, tier <code>d</code> (<code>60 m</code>) re-runs every claim and compares the promise manifest against the previous qualified baseline on <code>main</code>, while <code>froe ratchet</code> guards the CLI surface. A clean refactor scores <code>count 0</code> and ships; any weakened promise or surface growth pauses for a human to read and sign.</p>
</div>
</li>
</ol>

</section>

<section class="band" aria-labelledby="cheatsheet">
<div class="band-head">
<p class="band-kicker">Quick Reference</p>

## Which tool do I reach for? {#cheatsheet}

Bookmark this cheat-sheet for everyday questions when building or maintaining tools.

</div>

<div class="table-wrap" tabindex="0" role="region" aria-label="Cheat-sheet mapping everyday questions to froe, assay, and tauten commands">
<table class="cheat-table">
<thead>
<tr>
<th scope="col">What you are wondering</th>
<th scope="col">Reach for</th>
<th scope="col">What it tells you</th>
</tr>
</thead>
<tbody>
<tr>
<td><strong>“I want to add a feature to <code>gripsack</code> — does it belong inside <code>gripsack</code> or as its own tool?”</strong></td>
<td><code>froe cleave</code> &amp; <code>froe ratchet</code></td>
<td>Shows whether the feature shares a crash boundary or splits cleanly out, and flags any net surface growth.</td>
</tr>
<tr>
<td><strong>“Did my CLI accumulate duplicate verbs, unused state, or dead flags?”</strong></td>
<td><code>froe basis</code></td>
<td>Finds verbs derivable from simpler primitives, unobserved durable atoms, and flags with no behavioral effect.</td>
</tr>
<tr>
<td><strong>“Tool A pipes JSONL into Tool B — did a field change just break Tool B?”</strong></td>
<td><code>froe seam --fixtures</code></td>
<td>Typechecks producer output against consumer input across every manifest and validates golden JSONL fixtures.</td>
</tr>
<tr>
<td><strong>“An AI says my Alloy crash model is green — do I actually trust it?”</strong></td>
<td><code>assay check</code> <small>(or <code>referee.py</code> today)</small></td>
<td>Mutates the model and removes guards (<code>Breach_&lt;Check&gt;</code>) to verify your checks genuinely fail when rules break.</td>
</tr>
<tr>
<td><strong>“I want to review an Alloy model without being persuaded by nice comments.”</strong></td>
<td><code>assay strip</code></td>
<td>Removes comments for a clean blind review of what the Alloy constraints actually enforce.</td>
</tr>
<tr>
<td><strong>“Did an agent forget a law or sneak raw filesystem I/O into the pure kernel?”</strong></td>
<td><code>tauten</code> Tier <code>a</code> (<code>build</code>)</td>
<td>Refuses missing owed laws and unresolvable rules inside the compiler in seconds.</td>
</tr>
<tr>
<td><strong>“Does my atomic file write survive power loss mid-rename?”</strong></td>
<td><code>tauten</code> Tiers <code>b</code>–<code>c</code></td>
<td>Explores partial writes, kills, power loss, and foreign processes, then replays runs on the real binary.</td>
</tr>
<tr>
<td><strong>“Did this refactor silently drop a guarantee to make tests pass?”</strong></td>
<td><code>tauten</code> Tier <code>d</code> (<code>qualify</code>)</td>
<td>Compares every promise against the linear baseline on <code>main</code> and blocks release at <code>count &gt; 0</code> until reviewed.</td>
</tr>
</tbody>
</table>
</div>

</section>

<nav class="next" aria-label="Continue reading">
<a href="/status/" rel="prev"><small>Honest accounting</small>Where 3.0 stands today</a>
<a href="/example/" rel="next"><small>See tauten 3.0 in action</small>Take the 4-flow guided tour →</a>
</nav>
