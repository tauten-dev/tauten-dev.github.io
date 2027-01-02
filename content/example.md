+++
url = "/example/"
title = "Guided tour of tauten 3.0"
description = "Follow one small Rust product through four focused flows: decisions & laws, constructs & refusals, kernels & hostile worlds, and qualification & the ratchet."
section = "example"
design = true
+++

<section class="hero" aria-labelledby="tour-title">

<p class="eyebrow is-dual"><span class="dot dot-brand" aria-hidden="true"></span><span class="dot dot-link" aria-hidden="true"></span>Guided tour · Four flows</p>

<h1 id="tour-title">A small product <em>under 3.0.</em></h1>

<p class="lede">Meet <code>draft</code> — a small publisher that reads <code>drafts/NAME</code> and writes <code>public/NAME</code>. Follow it across four focused flows so you see one verification mechanism at a time.</p>

<div class="hero-actions">
<a class="btn btn-primary" href="/example/decisions/">Begin Flow 1: Decisions &amp; laws <span aria-hidden="true">→</span></a>
<a class="btn btn-brand" href="#runs">Jump to the 8-run wire</a>
</div>

</section>

<% show "notice" %>

<section class="band" aria-labelledby="promises">
<div class="band-head">
<p class="band-kicker">The Product Contract</p>

## Two promises `draft` has to keep {#promises}

Every run in this tour checks the same two guarantees — one about pure business logic, and one about crash safety on disk.

</div>

<div class="pair">
<article class="promise-card accent-brand">
<p class="card-num">Promise 01 · Pure decision</p>

### The right drafts go out

A draft is published **if and only if** it is approved and not blocked. Nobody should be able to forget the block check — or silently delete the requirement later.

</article>
<article class="promise-card accent-link">
<p class="card-num">Promise 02 · Crash durability</p>

### Readers never see a half-written page

Whoever reads `public/NAME` sees either the old page or the new page, **whole**, even if the process is killed, the disk refuses a call, another program interferes, or power cuts out mid-write.

</article>
</div>

</section>

<section class="band" aria-labelledby="model">
<div class="band-head">
<p class="band-kicker">Pure Kernel vs Hostile World</p>

## One state machine, two worlds {#model}

Because product code never calls raw OS APIs directly, tauten runs the exact same kernel on the real host in production and inside a byte-level failure model during verification.

</div>

<% show "kernel-world" %>

</section>

<section class="band" aria-labelledby="flows">
<div class="band-head">
<p class="band-kicker">Four Focused Flows</p>

## Pick a flow {#flows}

Start from Flow 1 for the full story, or jump directly to constructs, hostile-world exploration, or the release ratchet.

</div>

<% show "tour-cards" %>

</section>

<section class="band" aria-labelledby="runs">
<div class="band-head">
<p class="band-kicker">Full Timeline</p>

## All eight runs on one wire {#runs}

Across Flow 1 and Flow 4, the same `may_publish` function runs eight times as its code and law evolve. Click any bead to jump straight to that exact run. On the last run, the law is weakened to fit buggy code — it stays green, and the wire sags under **count 12**.

</div>

<% show "runs" %>

</section>
