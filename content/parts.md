+++
url = "/parts/"
title = "The twelve parts"
description = "The twelve parts of the design of tauten 3.0 in one picture, with a page for each."
section = "parts"
design = true
+++

<section class="hero" aria-labelledby="parts-title">

<p class="eyebrow"><span class="dot dot-brand" aria-hidden="true"></span>Architecture · Specification</p>

<h1 id="parts-title">The twelve <em>parts</em></h1>

<p class="lede">The compiled program is read once. From what was read follows what is owed, in four kinds of claim. One function gives the verdict, and the server compares it with the last release. The other parts hold this up.</p>

</section>

<% show "notice" %>

<% show "map" %>

## Part by part {#list}

<% show "parts-table" %>

Under all of them lies [the model](<% design "docs/wiki/3.0/3.0-00-Model.md" %>). A product is a pure **kernel** that is given one input at a time and answers with at most one effect to perform, a **shell** that only carries it out, and a **world**. A promise is a property of the runs of the three together. The model counts as part 0, and its statements are in the totals.

Each part has a page about how it will be built, in [`docs/architecture/3.0`](<% design "docs/architecture/3.0/" %>), and a page with its definitions and proofs, in [`docs/wiki/3.0`](<% design "docs/wiki/3.0/" %>). [The map](<% design "docs/architecture/3.0.md" %>) joins them.
