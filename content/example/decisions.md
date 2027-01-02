+++
url = "/example/decisions/"
title = "Flow 1: Decisions & laws"
description = "Write a decision function, watch the build fail without a law, add a law and cases, catch a real bug at tier b, and fix it."
section = "example"
design = true
+++

<% tournav 1 %>

<section class="hero" aria-labelledby="flow-title">

<p class="eyebrow"><span class="dot dot-brand" aria-hidden="true"></span>Tour · Flow 1 of 4</p>

<h1 id="flow-title">Decisions &amp; <em>laws</em></h1>

<p class="lede">How tauten forces every decision function to carry a law and example cases — and catches a forgotten edge case before code is ever merged.</p>

</section>

<% show "notice" %>

## Step 1 · A buggy first attempt vs the real decision {#decision}

The product decides whether a `Draft` may be published. The author's first attempt checks `approved`, forgetting that a block can arrive later:

```rust file=spec/3.0/sketch/draft/src/policy.rs badge=Buggy_attempt tone=err hl=2:err
/// The first attempt, kept as a control: approval was given, and a block came later.
pub fn first_attempt(draft: &Draft) -> bool { draft.approved }
```

This is the intended decision:

```rust file=spec/3.0/sketch/draft/src/policy.rs badge=Intended_decision tone=ok hl=4:ok
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Data)]
pub struct Draft { pub approved: bool, pub blocked: bool }

pub fn may_publish(draft: &Draft) -> bool { draft.approved && !draft.blocked }
```

## Step 2 · Build without a law → `red` at tier a {#no-law}

Nobody annotated `may_publish` or configured a rule list. Because `may_publish` makes a decision that the product reaches, `build` (tier a) fails immediately:

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-1 badge=Run_1_·_Tier_a_·_build tone=err hl=2:err,6:err,7:err
the decision without its law, `build`:
  verdict: red   tier: a   NOT a qualification
  claims: 6 owed; engines started 0, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 16: crashes, decision, files, first_attempt, goes_out_when_approved_and_not_blocked, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
    may_publish: no law
  status 1
```

<div class="callout">
<strong>Reading the output:</strong> The dimmed line (<code>functions that owe nothing</code>) is an audit list — if you expected a function to require a law and don't see it among the claims, you spot it there immediately.
</div>

## Step 3 · State the law and its three cases {#law}

A **law** is an ordinary Rust function taking an input and a candidate answer, returning `bool`. It never calls `may_publish` — so it can judge any implementation independently.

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

Each outcome also needs a **case** — a concrete input that produces it. Without cases, a function that always returns `false` would trivially satisfy any safety-only law.

```rust file=spec/3.0/sketch/draft/src/policy.rs badge=Rust_·_Cases hl=6-7
#[tauten::case(of = may_publish, gives = true)]
pub fn approved() -> Draft { Draft { approved: true, blocked: false } }
#[tauten::case(of = may_publish, gives = false)]
pub fn waiting() -> Draft { Draft { approved: false, blocked: false } }
/// The draft that the first attempt let out.
#[tauten::case(of = may_publish, gives = false)]
pub fn blocked_later() -> Draft { Draft { approved: true, blocked: true } }
```

Since `Draft` has only four combinations, the sketch checks all four by hand — comparing `first_attempt`, the fixed function, and a weaker law (`nothing_goes_out_unapproved`):

```output file=spec/3.0/sketch/expected/draft.txt badge=All_4_drafts_·_Truth_table hl=6:err,8:warn
1. the decision, tried by hand on all four drafts:
   approved blocked  first attempt  accepted by the law   now    accepted   answers the law allows
   no       no       no             yes                   no     yes        no
   yes      no       yes            yes                   yes    yes        yes
   no       yes      no             yes                   no     yes        no
   yes      yes      yes            no                    no     yes        no
   the three cases give: yes, no, no
   a function that lets nothing out: the law refuses it, the weak law accepts it
```

<div class="callout">
<strong>Strong vs weak laws:</strong> Every row in the right-hand column allows exactly one answer — the law <em>determines</em> the function. By contrast, the weaker law would happily accept a broken function that never publishes anything.
</div>

## Step 4 · Put the buggy code back: `build` passes, `test` catches it {#found}

Now watch the split between **tier a** (`build`, fast edit loop) and **tier b** (`test`, runs the engines). With the buggy `first_attempt` back in place alongside the law:

<div class="compare">
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-2 badge=Run_2_·_Tier_a_·_build tone=ok hl=2:ok,3
the first attempt, with the law, `build`:
  verdict: green   tier: a   NOT a qualification
  claims: 7 owed; engines started 0, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

<p class="compare-note"><strong>Tier a (<code>build</code>):</strong> Green in seconds — all 7 owed statements exist, 0 engines started.</p>

</div>
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-3 badge=Run_3_·_Tier_b_·_test tone=err hl=2:err,6:err,7:err
the first attempt, with the law, `test`:
  verdict: red   tier: b   NOT a qualification
  claims: 7 owed; engines started 4, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
    law may_publish: a counterexample
    case may_publish: a counterexample
  status 1
```

<p class="compare-note"><strong>Tier b (<code>test</code>):</strong> 4 engines run and immediately refute both the law and the <code>blocked_later</code> case.</p>

</div>
</div>

## Step 5 · Fix the decision → `test` and `merge` turn green {#fixed}

Restoring `draft.approved && !draft.blocked` makes both `test` (tier b) and `merge` (tier c, which proves the decision for all inputs) pass:

<div class="compare">
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-4 badge=Run_4_·_Tier_b_·_test tone=ok hl=2:ok,3
the decision as it is now, `test`:
  verdict: green   tier: b   NOT a qualification
  claims: 7 owed; engines started 4, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

</div>
<div>

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-5 badge=Run_5_·_Tier_c_·_merge tone=ok hl=2:ok,3
the decision as it is now, `merge`:
  verdict: green   tier: c   NOT a qualification
  claims: 7 owed; engines started 5, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

</div>
</div>

Next, see how tauten stops illegal values, forged verdicts, and raw I/O before a single engine even runs.

<% tourpager 1 %>
