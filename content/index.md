+++
url = "/"
title = "tauten: when may Rust written by agents be called green?"
description = "tauten decides whether Rust code written by AI agents may be called green. Version 3.0 is a design that is not built yet; this site shows what it will look like."
section = ""
design = true
+++

<div class="hero">

# When may code be called green?

More and more Rust is written by AI agents, and there are many ways to make a check pass without making the code right. tauten decides whether such code may be called green. You state once, in Rust, what has to be true. tauten works out from the compiled program what else is owed, checks it, and counts every change that asks for less.

</div>

<% show "notice" %>

## One function, eight runs {#runs}

A small product decides whether a draft may be published. These are eight answers to the same question while its code and its law change. The last change goes back to a faulty function and rewrites the law to fit it. That run is green too. What gives it away is the count.

<% show "runs" %>

## What green promises {#green}

<div class="pair">
<div>

### About the run

Everything that was owed was asked for. Every job that had to run came back with an answer. Nothing was refuted, and each claim was shown at least as strongly as its minimum asks. This needs no trust beyond the one function that says green, and it is proved.

</div>
<div>

### About the product

Where the records tell the truth and the named assumptions hold, every claim is true at every point that was asked for. This is proved as well, from its conditions. The conditions are [assumptions with names](/parts/trusted-base/), and every result prints them.

</div>
</div>

Green does not say that the laws are the right ones, or that anything holds outside what was covered. And today both sentences speak of records. That they carry over to the program that ships is <% issue 460 %>, and open.

## What you write {#write}

The decision is an ordinary function. A law is a second one: it is given an input and an answer, and says whether the answer is right. It never calls the function it speaks about.

```rust file=spec/3.0/sketch/draft/src/policy.rs
pub fn may_publish(draft: &Draft) -> bool { draft.approved && !draft.blocked }
```
```rust file=spec/3.0/sketch/draft/src/policy.rs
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

Nothing has to be marked or configured for the law to be owed. `may_publish` decides something and the product uses it, and so a build without the law is red:

```output file=spec/3.0/sketch/expected/change.txt wrap
the decision without its law, `build`:
  verdict: red   tier: a   NOT a qualification
  claims: 6 owed; engines started 0, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 16: crashes, decision, files, first_attempt, goes_out_when_approved_and_not_blocked, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
    may_publish: no law
  status 1
```

[Follow this product from its first decision to its release](/example/)

## Four tiers {#tiers}

The same claims are owed at every tier. What grows is how strongly they have to be shown. A run that passes its budget has no verdict: it is not red, and it is never green.

<% show "tiers" %>

[What happens in a run, step by step](/tiers/)

## Twelve parts {#parts}

<% show "map" %>

## Where it stands {#stands}

The design makes <% .Standing %> statements about itself. Each has a status, and a check computes the status from the proofs, the programs and the runs behind it.

<% show "standing" %>

Two outside reviews found faults, which were repaired. Nobody outside has read the design since. The build begins with a walking skeleton that takes two claims through every stage, <% issue 498 %>.

[Everything that is proved, assumed and open](/status/)
