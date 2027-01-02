+++
url = "/"
title = "tauten: when may Rust written by agents be called green?"
description = "tauten decides whether Rust code written by AI agents may be called green. Version 3.0 is a design that is not built yet; take the guided tour to see how it works."
section = ""
design = true
+++

<section class="hero" aria-labelledby="hero-title">

<p class="eyebrow is-dual"><span class="dot dot-brand" aria-hidden="true"></span><span class="dot dot-link" aria-hidden="true"></span>Rust verification · Version 3.0 design</p>

<h1 id="hero-title">When may code written by agents be <em>called green?</em></h1>

<p class="lede">AI agents can make tests pass without making the code right. With <strong>tauten</strong>, you state once in Rust what must hold — tauten works out from the compiled program what else is owed, checks it across four tiers, and counts every change that weakens a promise.</p>

<div class="hero-actions">
<a class="btn btn-primary" href="/toolchain/">How the 3-tool chain works <span aria-hidden="true">→</span></a>
<a class="btn btn-brand" href="/example/decisions/">Start the 4-flow tour</a>
<a class="btn btn-copper" href="/status/">Where 3.0 stands</a>
</div>

</section>

<% show "notice" %>

<section class="band" aria-labelledby="toolchain">
<div class="band-head">
<p class="band-kicker">The 3.0 Toolchain at a Glance</p>

## Three small tools, one gauntlet {#toolchain}

Before Rust code ever reaches a release gate, two smaller tools guard your tool boundaries and your design models. Each runs standalone over plain JSON/JSONL manifests.

</div>

<% show "toolchain-cards" %>

<% show "toolchain-pipeline" %>

<p class="section-link"><a href="/toolchain/">Read the plain-English toolchain guide, real commands &amp; cheat-sheet →</a></p>

</section>

<section class="band" aria-labelledby="loop">
<div class="band-head">
<p class="band-kicker">Architecture &amp; Verification Loop</p>

## One program, four escalating tiers, one proved verdict {#loop}

A pure Rust product moves from edit-time compiler checks through hostile-world exploration to a clean-checkout qualification gate — with every weakened promise counted against the last release.

</div>

<% show "arch-loop" %>

</section>

<section class="band" aria-labelledby="walkthrough">
<div class="band-head">
<p class="band-kicker">Interactive Walkthrough</p>

## Watch one function go from edit to release {#walkthrough}

A small product (`draft`) decides whether a draft may be published: **approved, and not blocked**. Step through six real runs of the 3.0 skeleton to see how tauten catches a missing law, catches a bug, qualifies a release, and catches a sneaky law-weakening — all on the exact same function.

</div>

<div class="story-tour" data-tour>
<div class="story-rail" role="tablist" aria-label="Six runs of may_publish">
<button type="button" class="story-tab is-active" role="tab" aria-selected="true" data-step-tab="0" data-tone="red">
<span class="tab-dot red" aria-hidden="true"></span>
<span class="tab-kicker">1 · build</span>
<span class="tab-title">No law yet</span>
<span class="tab-badge red">red</span>
</button>
<button type="button" class="story-tab" role="tab" aria-selected="false" tabindex="-1" data-step-tab="1" data-tone="green">
<span class="tab-dot green" aria-hidden="true"></span>
<span class="tab-kicker">2 · build</span>
<span class="tab-title">Law added</span>
<span class="tab-badge green">green</span>
</button>
<button type="button" class="story-tab" role="tab" aria-selected="false" tabindex="-1" data-step-tab="2" data-tone="red">
<span class="tab-dot red" aria-hidden="true"></span>
<span class="tab-kicker">3 · test</span>
<span class="tab-title">Bug caught</span>
<span class="tab-badge red">red</span>
</button>
<button type="button" class="story-tab" role="tab" aria-selected="false" tabindex="-1" data-step-tab="3" data-tone="green">
<span class="tab-dot green" aria-hidden="true"></span>
<span class="tab-kicker">4 · qualify</span>
<span class="tab-title">Fixed &amp; shipped</span>
<span class="tab-badge green">green</span>
</button>
<button type="button" class="story-tab" role="tab" aria-selected="false" tabindex="-1" data-step-tab="4" data-tone="green">
<span class="tab-dot green" aria-hidden="true"></span>
<span class="tab-kicker">5 · qualify</span>
<span class="tab-title">Safe refactor</span>
<span class="tab-badge green">count 0</span>
</button>
<button type="button" class="story-tab tab-sag" role="tab" aria-selected="false" tabindex="-1" data-step-tab="5" data-tone="warn">
<span class="tab-dot warn" aria-hidden="true"></span>
<span class="tab-kicker">6 · qualify</span>
<span class="tab-title">Law weakened</span>
<span class="tab-badge warn">count 12</span>
</button>
</div>

<div class="story-panels">

<article class="story-panel is-active" role="tabpanel" data-step-panel="0">
<div class="story-head">
<div>
<span class="story-step-tag">Step 1 of 6 · Tier a (build)</span>
<h3>An agent writes a decision without stating its law</h3>
</div>
<span class="verdict-pill red">RED · Exit 1</span>
</div>
<p class="story-lead">Nobody annotated <code>may_publish</code> or edited a config file. Because the function makes a decision that the product reaches, tauten automatically demands a law on the very next compile.</p>
<div class="story-grid">
<div>

```rust file=spec/3.0/sketch/draft/src/policy.rs badge=Rust_·_Decision hl=1:warn
pub fn may_publish(draft: &Draft) -> bool { draft.approved && !draft.blocked }
```

</div>
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap badge=tauten_·_tier_a tone=err hl=2:err,6:err
the decision without its law, `build`:
  verdict: red   tier: a   NOT a qualification
  claims: 6 owed; engines started 0, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 16: crashes, decision, files, first_attempt, goes_out_when_approved_and_not_blocked, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
    may_publish: no law
  status 1
```

</div>
</div>
<p class="story-takeaway"><strong>Why it matters:</strong> Nothing is opt-in. Leaving out a spec can never make a build silently pass.</p>
</article>

<article class="story-panel" role="tabpanel" data-step-panel="1">
<div class="story-head">
<div>
<span class="story-step-tag">Step 2 of 6 · Tier a (build)</span>
<h3>Add the law (while the function still has a bug)</h3>
</div>
<span class="verdict-pill green">GREEN · 0 engines</span>
</div>
<p class="story-lead">Suppose the code is still the buggy <code>first_attempt</code> (<code>draft.approved</code>, forgetting blocks), but the law is now in place. Tier a only checks that every owed statement exists — so the edit-loop build stays fast.</p>
<div class="story-grid">
<div>

```rust file=spec/3.0/sketch/draft/src/policy.rs badge=Rust_·_Law hl=3,5-7
/// What is promised, as the answers that are right for each draft. It can say that the function is wrong without
/// calling it.
#[tauten::law(of = may_publish)]
pub fn goes_out_when_approved_and_not_blocked(draft: &Draft, out: &bool) -> bool {
    match (draft.approved, draft.blocked) {
        (true, false) => *out,
        (false, _) | (true, true) => !*out,
    }
}
```

</div>
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap badge=tauten_·_tier_a tone=ok hl=2:ok,3
the first attempt, with the law, `build`:
  verdict: green   tier: a   NOT a qualification
  claims: 7 owed; engines started 0, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

</div>
</div>
<p class="story-takeaway"><strong>Why it matters:</strong> Tier a finishes in seconds inside the compiler and prints <code>NOT a qualification</code> — it never pretends to have proved the body.</p>
</article>

<article class="story-panel" role="tabpanel" data-step-panel="2">
<div class="story-head">
<div>
<span class="story-step-tag">Step 3 of 6 · Tier b (test)</span>
<h3>Run tests — tauten refutes the buggy function</h3>
</div>
<span class="verdict-pill red">RED · Counterexample</span>
</div>
<p class="story-lead">At tier b, four engines run the law and cases against <code>first_attempt</code>. The draft that was approved and later blocked breaks both the law and the <code>blocked_later</code> case.</p>
<div class="story-grid">
<div>

```rust file=spec/3.0/sketch/draft/src/policy.rs badge=Rust_·_Buggy_attempt tone=err hl=2:err
/// The first attempt, kept as a control: approval was given, and a block came later.
pub fn first_attempt(draft: &Draft) -> bool { draft.approved }
```

</div>
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap badge=tauten_·_tier_b tone=err hl=2:err,6:err,7:err
the first attempt, with the law, `test`:
  verdict: red   tier: b   NOT a qualification
  claims: 7 owed; engines started 4, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
    law may_publish: a counterexample
    case may_publish: a counterexample
  status 1
```

</div>
</div>
<p class="story-takeaway"><strong>Why it matters:</strong> The law never calls the function — it judges any candidate output and catches the forgotten <code>!draft.blocked</code> immediately.</p>
</article>

<article class="story-panel" role="tabpanel" data-step-panel="3">
<div class="story-head">
<div>
<span class="story-step-tag">Step 4 of 6 · Tier d (qualify)</span>
<h3>Fix the bug and qualify a release from a clean checkout</h3>
</div>
<span class="verdict-pill green">GREEN · Qualified</span>
</div>
<p class="story-lead">With <code>draft.approved &amp;&amp; !draft.blocked</code> in place, the build server runs tier d with zero cache. All 9 engines pass, and the server records the full manifest of promises as the baseline.</p>
<div class="story-grid">
<div>

```rust file=spec/3.0/sketch/draft/src/policy.rs badge=Rust_·_Fixed tone=ok hl=4:ok
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Data)]
pub struct Draft { pub approved: bool, pub blocked: bool }

pub fn may_publish(draft: &Draft) -> bool { draft.approved && !draft.blocked }
```

</div>
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap badge=tauten_·_tier_d tone=ok hl=2:ok,3,4:ok
the decision as it is now, `qualify`:
  verdict: green   tier: d
  claims: 7 owed; engines started 9, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

</div>
</div>
<p class="story-takeaway"><strong>Why it matters:</strong> Only tier d can qualify a release, and it never trusts cached records from earlier runs.</p>
</article>

<article class="story-panel" role="tabpanel" data-step-panel="4">
<div class="story-head">
<div>
<span class="story-step-tag">Step 5 of 6 · Tier d (qualify)</span>
<h3>Refactor the body — same promise, count 0</h3>
</div>
<span class="verdict-pill green">GREEN · count 0</span>
</div>
<p class="story-lead">Later, someone rewrites the function body differently while keeping the exact same answers. Because the code hash changed, all 9 engines re-run — and the comparison against the last release finds zero relaxations.</p>
<div class="story-grid story-single">
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap badge=tauten_·_tier_d tone=ok hl=2:ok,4:ok
later: the same answers from another body, `qualify`:
  verdict: green   tier: d
  claims: 7 owed; engines started 9, records from the cache 0, dropped 0
  base: count 0
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

</div>
</div>
<p class="story-takeaway"><strong>Why it matters:</strong> Good refactors stay frictionless — count 0 needs no manual sign-off.</p>
</article>

<article class="story-panel" role="tabpanel" data-step-panel="5">
<div class="story-head">
<div>
<span class="story-step-tag">Step 6 of 6 · Tier d (qualify) · The Ratchet</span>
<h3>An agent weakens the law to make buggy code pass</h3>
</div>
<span class="verdict-pill warn">GREEN · count 12</span>
</div>
<p class="story-lead">Now someone restores the buggy <code>first_attempt</code>, edits the law so it no longer mentions blocked drafts, and deletes the <code>blocked_later</code> case. Every remaining claim holds, so the run is green — <strong>and the ratchet flags 12 relaxations</strong>.</p>
<div class="story-grid story-single">
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap badge=tauten_·_tier_d_·_Ratchet tone=warn hl=2:ok,3:warn,4:warn
later: the law no longer speaks of blocked drafts, `qualify`:
  verdict: green   tier: d
  claims: 5 owed; engines started 7, records from the cache 0, dropped 0
  base: count 12
  functions that owe nothing, 16: blocked_later, crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

</div>
</div>
<p class="story-takeaway"><strong>Why it matters:</strong> tauten cannot guess whether a weaker spec was intentional, so it blocks release until the human owner reads all 12 items and explicitly accepts them.</p>
</article>

</div>

<div class="story-controls" hidden>
<div class="story-nav-btns">
<button type="button" class="btn btn-secondary btn-sm" data-tour-prev disabled>← Previous</button>
<span class="story-counter" data-tour-counter>Step 1 of 6</span>
<button type="button" class="btn btn-primary btn-sm" data-tour-next>Next step →</button>
</div>
<a class="story-deep-link" href="/example/decisions/">Read the complete annotated flow →</a>
</div>
</div>
</section>

<section class="band" aria-labelledby="flows">
<div class="band-head">
<p class="band-kicker">Guided Tour</p>

## Explore tauten 3.0 in four focused flows {#flows}

Rather than one long dump, the walkthrough of `draft` is split into four short flows. Start at Flow 1 or jump straight to the mechanism you care about.

</div>

<% show "tour-cards" %>

</section>

<section class="band" aria-labelledby="green">
<div class="band-head">
<p class="band-kicker">Two-Part Guarantee</p>

## What green promises {#green}

Every verdict separates what is proved purely from the run itself from what rests on named assumptions about the machine and engines.

</div>

<div class="pair">
<article class="promise-card accent-brand">
<p class="card-num">01 · About the run</p>

### Everything owed was shown

Everything that was owed was asked for. Every job that had to run came back with an answer. Nothing was refuted, and each claim was shown at least as strongly as its minimum asks. This needs no trust beyond the one function that says green, and it is proved.

</article>
<article class="promise-card accent-link">
<p class="card-num">02 · About the product</p>

### True under named assumptions

Where the records tell the truth and the named assumptions hold, every claim is true at every point that was asked for. This is proved as well, from its conditions. The conditions are [assumptions with names](/parts/trusted-base/), and every result prints them.

</article>
</div>

<div class="callout">

**What green does not claim:** Green does not say that the laws are the right ones, or that anything holds outside what was covered. Today both sentences speak of records; that they carry over to the program that ships is <% issue 460 %>, and open.

</div>

</section>

<section class="band" aria-labelledby="tiers">
<div class="band-head">
<p class="band-kicker">Time Budgets &amp; Strength</p>

## Four tiers {#tiers}

The same claims are owed at every tier. What grows is how strongly they have to be shown. A run that passes its budget has no verdict: it is not red, and it is never green.

</div>

<% show "tiers" %>

<p class="section-link"><a href="/tiers/">What happens in a run, step by step →</a></p>

</section>

<section class="band" aria-labelledby="parts">
<div class="band-head">
<p class="band-kicker">Specification Map</p>

## Twelve parts {#parts}

The compiled program is read once, claims are derived and shown across four kinds of evidence, and one proved function computes the verdict and ratchet.

</div>

<% show "map" %>

</section>

<section class="band" aria-labelledby="stands">
<div class="band-head">
<p class="band-kicker">Honest Accounting</p>

## Where it stands {#stands}

The design makes <% .Standing %> statements about itself. Each has a status, and a check computes the status from the proofs, the programs and the runs behind it.

</div>

<% show "standing" %>

<div class="callout">

Three outside reviews have now read the design. The release baseline has been simplified to one linear baseline on <code>main</code>, <code>froe</code> is shipped, <code>assay</code> is in progress, and Step-0 real-code measurements are running before building the tiny <code>tauten</code> 3.0 core (<% issue 498 %>).

</div>

<p class="section-link"><a href="/status/">Everything that is proved, assumed and open →</a></p>

</section>
