+++
url = "/example/release/"
title = "Flow 4: Qualification & the ratchet"
description = "Clean-room tier-d qualification, a safe refactor at count 0, a weakened law caught at count 12, and what nothing runs yet."
section = "example"
design = true
+++

<% tournav 4 %>

<section class="hero" aria-labelledby="flow-title">

<p class="eyebrow"><span class="dot dot-link" aria-hidden="true"></span>Tour · Flow 4 of 4</p>

<h1 id="flow-title">Qualification &amp; <em>the ratchet</em></h1>

<p class="lede">Passing local checks is not a release. Here is how the build server qualifies a clean commit, lets safe refactors ship at <strong>count 0</strong>, and catches a weakened law at <strong>count 12</strong>.</p>

</section>

<% show "notice" %>

## Step 1 · Qualify the baseline release (`tier d`) {#baseline}

Only the build server runs `qualify` (tier d). It starts from a clean checkout, reads **zero cached records**, runs all 9 engines, and saves the manifest of everything promised and shown as the release baseline.

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-6 badge=Run_6_·_Tier_d_·_Baseline tone=ok hl=2:ok,3,4:ok
the decision as it is now, `qualify`:
  verdict: green   tier: d
  claims: 7 owed; engines started 9, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

## Step 2 · Refactor the body without changing the promise → `count 0` {#refactor}

Later, someone rewrites the body of `may_publish` in a different way that gives the exact same answers. Because the function body changed, all 9 engines re-run. The manifest comparison sees zero weaker promises:

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-7 badge=Run_7_·_Tier_d_·_Safe_refactor tone=ok hl=2:ok,4:ok
later: the same answers from another body, `qualify`:
  verdict: green   tier: d
  claims: 7 owed; engines started 9, records from the cache 0, dropped 0
  base: count 0
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

## Step 3 · Weaken the law to fit buggy code → `count 12` {#ratchet}

Now comes the failure mode that breaks ordinary test suites when AI agents edit both code and specs: someone reverts to the buggy `first_attempt`, rewrites the law so it no longer mentions blocked drafts, and deletes the `blocked_later` case.

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-8 badge=Run_8_·_Tier_d_·_Ratchet_triggered tone=warn hl=2:ok,3:warn,4:warn
later: the law no longer speaks of blocked drafts, `qualify`:
  verdict: green   tier: d
  claims: 5 owed; engines started 7, records from the cache 0, dropped 0
  base: count 12
  functions that owe nothing, 16: blocked_later, crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

<div class="callout callout-warn">
<strong>Why it is green <em>and</em> blocked:</strong> Every remaining claim (now 5 instead of 7) holds, so the verdict is <code>green</code>. But <code>base: count 12</code> records every removed case, narrowed claim, and dropped check. A release with a count above 0 waits until the human owner has read the list and explicitly signed off.
</div>

## Step 4 · Honest boundary: what nothing runs yet {#missing}

The `draft` product above compiles and runs, and so does the skeleton of tauten 3.0. In the skeleton, the reader parses source text and the verifier/proof-kernel engines exhaustively test small types to prove the plumbing fits together. These five pieces do not exist yet:

```output file=spec/3.0/sketch/expected/draft.txt badge=Not_built_yet_·_Open_stops tone=warn
4. the steps that nothing runs yet, by the stop that says what is missing:
   the compiler itself names a decision without a law     D-01
   `find` proposes cases                                  D-02
   a power loss between any two requests                  D-04
   the runs of the model replayed on the built program    D-05
   the file that a killed run leaves is removed           D-07
```

Read the full design rationale in [One change from start to release](<% design "docs/wiki/3.0/3.0-14-One-change-from-start-to-release.md" %>) or browse the compiling sketch in [`sketch/draft`](<% design "spec/3.0/sketch/draft/" %>).

<% tourpager 4 %>
