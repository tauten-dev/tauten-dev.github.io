+++
url = "/status/"
title = "Where 3.0 stands"
description = "What is proved, argued, assumed and open in the design of tauten 3.0, what two outside reviews found, and where the build starts."
section = "status"
design = true
+++

<section class="hero" aria-labelledby="status-title">

<p class="eyebrow"><span class="dot dot-link" aria-hidden="true"></span>Honest Accounting · 3.0 Spec</p>

<h1 id="status-title">Where 3.0 <em>stands</em></h1>

<p class="lede">There is a design and a checked specification. There is no tool. This page says how much of the design is known, and where it is weakest.</p>

</section>

<% show "notice" %>

## The statements {#statements}

Every claim the design makes about itself is a row with a status. The status is computed from a proof, a program or a run, and a page of the design that says more than its row does not pass the check.

<% show "standing" %>

<div class="table-wrap">

| Status | What stands behind it |
|---|---|
| proved | Lean's kernel accepted the statement, with no axiom beyond its standard three |
| argued | reasons in prose, and a collection of Rust programs of which none breaks it |
| assumed | nothing: it is a named row of the [trusted base](/parts/trusted-base/) |
| defined | it is a definition |
| open | nothing yet, and an issue says what would settle it |

</div>

Another <% .Total "refuted" %> statements are earlier wordings that turned out to be false. Each has a counterexample, and it is kept as a test that the present wording has to pass.

A proof here is about a definition. That the definition says what was meant, and that the Rust will do what it says, are separate questions. The first step of the build has to answer the second one for the three functions that decide, <% issue 438 %>.

<% show "parts-table" %>

Every row with what shows it is in [STATUS.md](<% design "spec/3.0/STATUS.md" %>).

## Two outside reviews {#reviews}

The **first** read the whole design and made 16 findings. All were reproduced and repaired.

The **second** read those repairs. Of the 16 findings, 4 were closed, 9 had moved to a neighbouring place and 3 were open. It made 15 new ones, and its answer was that the design was not ready to build from.

The repairs after that were made by cause. The server became one machine. Who computed a value became part of its type. Every rule about Rust asks the compiler in one way and refuses what it cannot resolve. The demonstrations behind the statements are checked for being empty.

**No outside review has read the design since.** The first round of repairs moved most of the faults it meant to close, so it is fair to expect that some of the later ones moved too.

## Where it is weakest {#weak}

- An author who wants green cheaply can restate the code as its own law. That is not counted, and the design calls it its weakest point.
- A fix that came without a test can be lost again with a count of 0. Nothing in the design closes this.
- [Constructs](/parts/constructs/) has no proved statement. Its subject is what the Rust compiler does, so its evidence is reasons and programs, and a program that nobody wrote was not tried.
- The verifier that would stand behind most claims about all inputs was tried once, on one protocol, by one builder, <% issue 378 %>.
- Nothing measured shows that the explorer gets far enough in a file system where other programs may do anything, <% issue 458 %>.
- Rules that cannot follow a program refuse it. How many good programs that costs on real code is not known.

## What waits for the owner {#owner}

The design was merged as a candidate so that work could go on. That is no acceptance. [Twenty-one questions](<% design "docs/architecture/3.0/16-decisions.md" %>) were decided provisionally, each with its evidence and with what would reverse it. Other questions have no answer yet:

- whether a green run of the last tier needs at least one claim that an engine checked, <% issue 461 %>;
- who carries the engines' answers to the server, so that nothing alters them on the way, <% issue 496 %>;
- whether an acknowledgement has to pass through something that an agent does not hold.

## The build {#build}

<% show "steps" %>

It starts with [the walking skeleton](https://github.com/tauten-dev/tauten/issues/498): the thinnest real version of each crate on the path of two claims, and every known fault of 2.x as a failing test, <% issue 403 %>. No product moves to 3.0 before those tests pass. There are no dates.

The state is kept in <% issue 435 %>. To check the specification yourself, run `spec/3.0/check.sh` in the [core repository](<% design "spec/3.0/" %>). [REVIEW.md](<% design "spec/3.0/REVIEW.md" %>) says what to press on.
