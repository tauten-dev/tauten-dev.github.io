+++
url = "/example/"
title = "Guided tour of tauten 3.0"
description = "Follow one small Rust product through four focused flows: decisions & laws, constructs & refusals, kernels & hostile worlds, and qualification & the ratchet."
section = "example"
design = true
+++

<div class="hero">

<p class="eyebrow">Guided tour · Four flows</p>

# A product under 3.0

Meet `draft` — a small publisher that reads `drafts/NAME` and writes `public/NAME`. We follow it across four focused flows so you can see one mechanism at a time instead of everything at once.

<div class="hero-actions">
<a class="btn btn-primary" href="/example/decisions/">Begin Flow 1: Decisions &amp; laws <span aria-hidden="true">→</span></a>
</div>

</div>

<% show "notice" %>

## Two promises `draft` has to keep {#promises}

<div class="pair">
<div class="promise-card">

### 1. The right drafts go out

A draft is published **if and only if** it is approved and not blocked. Nobody should be able to forget the block check — or silently delete the requirement later.

</div>
<div class="promise-card">

### 2. Readers never see a half-written page

Whoever reads `public/NAME` sees either the old page or the new page, **whole**, even if the process is killed, the disk refuses a call, another program interferes, or power cuts out mid-write.

</div>
</div>

## Pick a flow {#flows}

<% show "tour-cards" %>

## All eight runs on one wire {#runs}

Across Flow 1 and Flow 4, the same `may_publish` function runs eight times as its code and law evolve. Click any bead to jump straight to that exact run. On the last run, the law is weakened to fit buggy code — it stays green, and the wire sags under **count 12**.

<% show "runs" %>
