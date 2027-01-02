+++
url = "/tiers/"
title = "From an edit to a release"
description = "The four tiers of tauten 3.0 with their time budgets, how a run ends, what happens to one claim on the way, and what the build server keeps."
section = "tiers"
design = true
+++

<section class="hero" aria-labelledby="tiers-title">

<p class="eyebrow"><span class="dot dot-brand" aria-hidden="true"></span>Four Tiers · Budgets &amp; Server</p>

<h1 id="tiers-title">From an edit <em>to a release</em></h1>

<p class="lede">An author hears something after every edit, and only the build server can qualify a release. In between, the same claims are shown more and more strongly.</p>

</section>

<% show "notice" %>

## Four tiers {#tiers}

<% show "tiers" %>

Tier a has 90 seconds when it starts from nothing. All four budgets are positions. Several of the figures behind them are estimates, and how far the explorer gets on the full world is the first thing to be measured, <% issue 458 %>.

A later tier repeats what the earlier ones ask for and adds its own jobs. Tiers a to c may use a record again when nothing its answer depends on has changed. Tier d never does. It starts from a clean checkout, and its samplers also draw inputs that no earlier run has drawn.

## How a run ends {#ends}

<div class="table-wrap ends">

| Status | Verdict | When |
|---|---|---|
| 0 | <span class="v green">green</span> | everything owed at this tier was shown |
| 1 | <span class="v red">red</span> | something was refuted, missing or wrong, each reason named with its claim |
| 2 | <span class="v none">no verdict</span> | the time was up, or the tool could not start |

</div>

The third ending matters as much as the other two. A run that took too long has shown nothing about the code, even if every record it has is good. The skeleton was given a wrong version of its own ending, one that says green all the same. Judged by itself, it refuses that version:

```output file=spec/3.0/trace/controls.txt
a run that takes longer than its tier allows, with everything shown:
  the end as it is: status 2
  an end that gives the colour all the same: status 0
  the tool with such an end, judged by itself: status 1, law finish: a counterexample; case finish: a counterexample
```

## The life of a claim {#claim}

One claim about `may_publish`, followed through the last tier. Two commits are shown: the one that was qualified, and one where somebody has changed the law together with the function and left a case as it was. All of it is [what the skeleton did](<% design "spec/3.0/trace/trace.tsv" %>). Its verifier stands in for a real one: it tries every value of a small type.

<% show "claim" %>

## On the build server {#server}

The server is designed as one machine with a state and one step. It keeps its runs, what the owner has read, and which run qualified the main line last. The ledger and the releases are computed from these, so they cannot disagree with them.

<% show "server" %>

A run that has ended is frozen, and a record that arrives late changes nothing. A commit is released once. Both are proved of every state the machine can reach.

A release needs all of this at the moment it is published:

- the run ended green, at tier d;
- its commit is no release yet, and no release already contains it;
- the tool of the base and the tool of the candidate read the same promises in the files;
- what it was compared with is still what it has to be compared with;
- every counterexample that the ledger remembers was tried again;
- the count is 0, or the owner has read what is in it.

The ledger is the memory of the server. It keeps every obligation that a run there did not see met. Running the same commit again until it happens to pass does not clear it, and neither does deleting the law. An entry binds later candidates until the owner has acknowledged a list that contains it.

The definitions and proofs are on [page 12](<% design "docs/wiki/3.0/3.0-12-Tiers-and-cost.md" %>) and [page 7](<% design "docs/wiki/3.0/3.0-07-Ratchet.md" %>) of the mathematics.
