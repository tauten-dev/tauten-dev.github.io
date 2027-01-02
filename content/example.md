+++
url = "/example/"
title = "A product under 3.0"
description = "One small product followed from its first decision to its release: a law, a case, a construct, a capability with its model, a world, and what the tool answers."
section = "example"
design = true
+++

<div class="hero">

# A product under 3.0

`draft` publishes a page. It reads `drafts/NAME` and writes `public/NAME`, and two things are promised. A draft goes out when it is approved and not blocked. And whoever reads the page sees the old one or the new one, whole, whatever happens to the program.

</div>

<% show "notice" %>

<nav class="steps" aria-label="On this page">

1. [A decision](#decision)
2. [A law and its cases](#law)
3. [A run that finds the fault](#found)
4. [A construct](#construct)
5. [The order of effects](#kernel)
6. [A capability and its model](#capability)
7. [A world](#world)
8. [The release, and a count](#release)
9. [What nothing runs yet](#missing)

</nav>

## 1. A decision {#decision}

The author's first attempt forgets something. Approval was given, and a block came later:

```rust file=spec/3.0/sketch/draft/src/policy.rs
/// The first attempt, kept as a control: approval was given, and a block came later.
pub fn first_attempt(draft: &Draft) -> bool { draft.approved }
```

This is the function that is right:

```rust file=spec/3.0/sketch/draft/src/policy.rs
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Data)]
pub struct Draft { pub approved: bool, pub blocked: bool }

pub fn may_publish(draft: &Draft) -> bool { draft.approved && !draft.blocked }
```

The next build is red. Nobody marked the function. It decides something and the product reaches it, so it owes a law.

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-1
the decision without its law, `build`:
  verdict: red   tier: a   NOT a qualification
  claims: 6 owed; engines started 0, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 16: crashes, decision, files, first_attempt, goes_out_when_approved_and_not_blocked, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
    may_publish: no law
  status 1
```

The long line names every function for which nothing was asked. Someone who misses a function among the claims finds it there.

## 2. A law and its cases {#law}

The law lists the right answer for each kind of draft. It can say that the function is wrong without calling it.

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

Each answer needs a **case**, an input that gives it. Without cases, a function that always refuses would pass any law about safety.

```rust file=spec/3.0/sketch/draft/src/policy.rs
#[tauten::case(of = may_publish, gives = true)]
pub fn approved() -> Draft { Draft { approved: true, blocked: false } }
#[tauten::case(of = may_publish, gives = false)]
pub fn waiting() -> Draft { Draft { approved: false, blocked: false } }
/// The draft that the first attempt let out.
#[tauten::case(of = may_publish, gives = false)]
pub fn blocked_later() -> Draft { Draft { approved: true, blocked: true } }
```

There are only four drafts, so all of them can be tried by hand. The sketch keeps the first attempt and a weaker law, "nothing goes out unapproved", to compare with:

```output file=spec/3.0/sketch/expected/draft.txt
1. the decision, tried by hand on all four drafts:
   approved blocked  first attempt  accepted by the law   now    accepted   answers the law allows
   no       no       no             yes                   no     yes        no
   yes      no       yes            yes                   yes    yes        yes
   no       yes      no             yes                   no     yes        no
   yes      yes      yes            no                    no     yes        no
   the three cases give: yes, no, no
   a function that lets nothing out: the law refuses it, the weak law accepts it
```

The last column has one answer in every row. This law leaves no choice: it **determines** the function. The weak law is true as well, and it accepts a function that publishes nothing at all.

## 3. A run that finds the fault {#found}

Put the first attempt back, with the law in place. A build is green again, because at the first tier only the statements have to be there. The result says how little that is: no engine was started.

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-2
the first attempt, with the law, `build`:
  verdict: green   tier: a   NOT a qualification
  claims: 7 owed; engines started 0, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

The next tier runs the law on the function. It is red, with a counterexample: the blocked draft.

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-3
the first attempt, with the law, `test`:
  verdict: red   tier: b   NOT a qualification
  claims: 7 owed; engines started 4, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
    law may_publish: a counterexample
    case may_publish: a counterexample
  status 1
```

## 4. A construct {#construct}

A construct is a type with an invariant. The attribute names a predicate, and the macro writes the constructor that tries it. This one is from another product of the sketch, which checks signed claims:

```rust file=spec/3.0/sketch/batch/src/types.rs
pub const fn is_key(text: &str) -> bool {
    let (b, mut i) = (text.as_bytes(), 0);
    while i < b.len() { if !b[i].is_ascii_alphanumeric() { return false } i += 1; }
    !b.is_empty()
}
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Hash, Data)]
#[tauten::refined(is_key)]
pub struct KeyId(String);
```

A rule over the compiled program then looks for any other way to make or change a `KeyId`: an assignment, a derive, a cell inside. A value that is fixed in the source is tried while the product compiles, and this file does not compile:

```rust file=spec/3.0/sketch/stops/refused/bad-literal.rs
// E0080. A literal that is not in its type.
use tauten::design::*;
pub fn up() -> RelPath { tauten::text!(RelPath, "../policy.txt") }
```

The library protects its own values in the same way. A green verdict has a private field, so nobody can write one down:

```rust file=spec/3.0/sketch/stops/refused/green-by-hand.rs
// E0451. A check that ends with 0 through a `Green` of its own making.
use tauten::design::*;
use tauten::design::verdict::{Green, Hash256};
pub fn end(run: RunId) -> Exit<Green> { Exit::Passed(Green { run, tree: Hash256([0; 32]) }) }
```

## 5. The order of effects {#kernel}

No function of the product touches the file system. The product has a **kernel**: a function that is told one thing and answers with one request. tauten performs the request and comes back with the answer. What the kernel remembers between two requests is its state.

```rust file=spec/3.0/sketch/draft/src/kernel.rs
#[derive(Debug, PartialEq, Eq, Hash, Data)]
pub enum State {
    Ready,
    Reading { run: RunId, page: RelPath },
    MakingRoom { run: RunId, page: RelPath, bytes: Vec<u8> },
    Publishing { run: RunId },
    Saying(Exit<Published>),
    Off,
}
```

Here the directory is ready and the kernel asks for the publication. Then it hears how that went:

```rust file=spec/3.0/sketch/draft/src/kernel.rs
            // The directory is there from the second publication on.
            (State::MakingRoom { run, page, bytes }, Input::Answer(Answer::Done | Answer::Failed(Error::Exists))) => {
                (State::Publishing { run }, Action::Do(Request::Publish(Publish { dir: SITE, path: page, bytes })))
            }
            (State::MakingRoom { .. }, _) => stop("not published: there is no directory for it"),
            (State::Publishing { run }, Input::Answer(answer)) => match published(&answer, run) {
                Some(pass) => (State::Saying(Exit::Passed(pass)), Action::Do(Request::Print { to: Stream::Out, text: "published\n".into() })),
                // The old page or the new one is there, whole; which one will last is not known.
                None => stop("the publication could not be confirmed"),
            },
```

The order of effects is now a value that can be explored, and a product can claim something about every run:

```rust file=spec/3.0/sketch/draft/src/kernel.rs
/// Only the page of a draft that may go out is ever asked for, and for any other draft nothing is changed at all.
#[tauten::invariant(of = Publisher, history = Asked)]
pub fn only_what_may_go_out<W>(_: &Config<Publisher, W>, h: &Asked) -> bool {
    match &h.read {
        Some((draft, page)) if may_publish(draft) => h.pages.iter().all(|p| p == page),
        _ => h.changes == 0,
    }
}
```

## 6. A capability and its model {#capability}

`Publish` is one wish to the product and four operations to the system: write a new file, sync its data, rename it, sync the directory. A kernel of the library puts them in that order. Each operation exists twice. This is what the first one does on a real machine:

```rust file=spec/3.0/sketch/iface/src/design/host.rs wrap
            WriteNew { dir, path, bytes } => fs::OpenOptions::new().write(true).create_new(true).open(self.to(*dir, path)?).and_then(|mut f| f.write_all(bytes)),
```

And this is its model, which lists everything it may do. The name may be taken. The file may appear and the bytes follow one at a time, so that a crash can fall between any two of them. Or it fails.

```rust file=spec/3.0/sketch/publish/src/model.rs
        Request::WriteNew { name, .. } if seen.entries.contains_key(name) => vec![(w.clone(), Answered(Answer::Exists)), (w.clone(), failed)],
        Request::WriteNew { name, bytes } => {
            let ino = w.fresh();
            vec![(w.with(&[Change::Link(name, ino)]), More(Request::Fill { ino, rest: bytes.clone() })), (w.clone(), failed)]
        }
        Request::Fill { ino, rest } => match rest.split_first() {
            Some((b, rest)) => vec![(w.with(&[Change::Byte(*ino, *b)]), More(Request::Fill { ino: *ino, rest: rest.to_vec() })), (w.clone(), failed)],
            None => vec![(w.clone(), done), (w.clone(), failed)],
        },
```

If the model allows less than a real disk does, replaying its runs on the built program has to fail. That replay is designed and does not exist yet, <% issue 454 %>.

## 7. A world {#world}

The world is made of these models, and it is hostile. Other programs may move between any two requests:

```rust file=spec/3.0/sketch/publish/src/model.rs
/// Another program may create, change or remove either entry at any moment; cut to one foreign value.
pub fn others(w: &Dir) -> Vec<Dir> {
    [DST, TMP].iter().flat_map(|n| {
        let write = sem(w, &Request::Write { name: n, bytes: b"zz".to_vec() }).remove(0).0;
        let gone = w.seen().entries.contains_key(n).then(|| w.with(&[Change::Unlink(n)]));
        std::iter::once(write).chain(gone)
    }).collect()
}
```

A change stays pending until its object is synced, and a power loss keeps any part of what is pending. Publishing `bb` over `aa`, a power loss after each operation leaves this:

```output file=spec/3.0/sketch/expected/publish.txt
now: the table, from "aa" publishing "bb":
  after fill tmp         pending 3  a power loss leaves "aa"
  after sync data        pending 1  a power loss leaves "aa"
  after rename over dst  pending 2  a power loss leaves "aa" or "bb"
  after sync entries     pending 0  a power loss leaves "bb"
```

The claims about the page are ordinary functions as well:

```rust file=spec/3.0/sketch/publish/src/explore.rs
pub const OLD_CLAIMS: [(&str, Claim<Ghost>); 4] = [("old (as seen) or new", old_or_new_seen), ("old (as durable) or new", old_or_new_durable),
    ("whole", whole), ("acknowledged or later", acknowledged_or_later)];

/// What a reader sees was asked for, whole.
pub fn p1(c: &Config<History>, _: &BTreeSet<Value>) -> bool { c.h.asked.contains(&c.seen()) }
/// What is durable was asked for, whole.
pub fn p2(c: &Config<History>, _: &BTreeSet<Value>) -> bool { c.h.asked.contains(&c.durable()) }
```

An explorer tries the publishing kernel over three commands and two crashes, and ten wrong versions of it beside. `RED at 1+1` means that one command and one crash are enough to break the claim. `P4` says that publishing succeeds when nothing stands in the way, and it is what rejects the version that does nothing.

```output file=spec/3.0/sketch/expected/publish.txt
now: the kernel                  P1 holds       P2 holds       P3 holds       P4 holds  configurations 554518, worlds 12991
now: opens tmp by name           P1 RED at 1+0  P2 RED at 1+1  P3 RED at 1+0  P4 holds  configurations 14047, worlds 776
now: no creation                 P1 RED at 1+0  P2 RED at 1+1  P3 RED at 1+0  P4 RED    configurations 1763, worlds 14
now: no sync of the data         P1 RED at 1+1  P2 RED at 1+1  P3 RED at 1+0  P4 RED    configurations 24785, worlds 1143
now: no rename                   P1 holds       P2 holds       P3 RED at 1+0  P4 RED    configurations 21775, worlds 890
now: no sync of the entries      P1 holds       P2 holds       P3 RED at 1+0  P4 RED    configurations 26675, worlds 1269
now: done before the answer      P1 holds       P2 holds       P3 RED at 1+0  P4 holds  configurations 30777, worlds 1321
now: rename before the sync      P1 RED at 1+1  P2 RED at 1+1  P3 RED at 1+0  P4 holds  configurations 28389, worlds 1441
now: no removal of a leftover    P1 holds       P2 holds       P3 holds       P4 RED    configurations 6237, worlds 244
now: does nothing                P1 holds       P2 holds       P3 holds       P4 RED    configurations 303, worlds 9
now: says it failed              P1 holds       P2 holds       P3 holds       P4 RED    configurations 25295, worlds 1321
now: every version is rejected by the claims named for it, and by no other: true
```

The run that breaks a kernel is printed as a story. Here the temporary file is opened by name, while an old rename of the page to that name is still pending:

```output file=spec/3.0/sketch/expected/publish.txt
now: the run that breaks the kernel that opens tmp by name, when a rename of dst to tmp is pending:
  begin              reader sees absent   durable "aa"
  start publish bb   reader sees absent   durable "aa"
  kernel             reader sees absent   durable "aa"
  write tmp          reader sees absent   durable "aa"
  POWER LOSS         reader sees ""       durable ""
```

The product's own kernel was tried in memory, over an old page. In each row the program is killed at one request, or the system refuses it. Half a page would show as `BROKEN`.

```output file=spec/3.0/sketch/expected/draft.txt
3. the same kernel in memory, over an old page: killed, or refused, at each request:
   request                      killed: reader sees  next run               it fails: status, reader sees
   Random                       old                  status 0, new          2, old              
   Dir                          old                  status 0, new          2, old              
   Read                         old                  status 0, new          2, old              
   publication MakeDir          old                  status 0, new          2, old              
   publication SyncEntries      old                  status 0, new          2, old              
   publication WriteNew         old                  status 0, new          2, old              
   publication SyncData         old                  status 0, new          2, old              
   publication Rename           old                  status 0, new          2, old              
   publication SyncEntries      new                  status 0, new          2, new              
   Print                        new                  status 0, new          0, new              
```

## 8. The release, and a count {#release}

The right function is green at a test run and before a merge. Then the build server runs the last tier on the commit. It reads no record of an earlier run, and it keeps the list of everything that was promised and shown. That list is the base for what comes later.

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-6
the decision as it is now, `qualify`:
  verdict: green   tier: d
  claims: 7 owed; engines started 9, records from the cache 0, dropped 0
  base: no base, 0 relaxations
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

Somebody writes the body in another way, with the same answers. The engines run again, because the function is another one. The promise is the same, and the count is 0:

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-7
later: the same answers from another body, `qualify`:
  verdict: green   tier: d
  claims: 7 owed; engines started 9, records from the cache 0, dropped 0
  base: count 0
  functions that owe nothing, 15: crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

Somebody else goes back to the first attempt and makes the law fit it. The law now says nothing about a blocked draft, and the case for it is gone:

```output file=spec/3.0/sketch/expected/change.txt wrap id=run-8
later: the law no longer speaks of blocked drafts, `qualify`:
  verdict: green   tier: d
  claims: 5 owed; engines started 7, records from the cache 0, dropped 0
  base: count 12
  functions that owe nothing, 16: blocked_later, crashes, decision, files, first_attempt, main, name, nothing_goes_out_unapproved, only_what_may_go_out, page, parse, program, published, site, start, yes
  status 0
```

Every claim that is still owed is met, so this is green. The count is 12. A release with a count above 0 waits until the owner of the product has read the list and said so. tauten cannot know whether the new law is the one that is wanted. It can make sure that the change is seen.

## 9. What nothing runs yet {#missing}

The product above compiles and runs, and so does a skeleton of the tool. In the skeleton the reader works on the text of the sources, and the engines called verifier and proof kernel try every value of a small type. They show how the parts fit together and prove nothing. These steps do not exist in any form:

```output file=spec/3.0/sketch/expected/draft.txt
4. the steps that nothing runs yet, by the stop that says what is missing:
   the compiler itself names a decision without a law     D-01
   `find` proposes cases                                  D-02
   a power loss between any two requests                  D-04
   the runs of the model replayed on the built program    D-05
   the file that a killed run leaves is removed           D-07
```

The whole walkthrough, with the reasons behind each step, is [a page of the design](<% design "docs/wiki/3.0/3.0-14-One-change-from-start-to-release.md" %>). The product is in [`sketch/draft`](<% design "spec/3.0/sketch/draft/" %>).
