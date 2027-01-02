+++
url = "/example/world/"
title = "Flow 3: Kernels & hostile worlds"
description = "Separate effect ordering into a pure state machine and explore it against kills, partial writes, power loss, and concurrent programs."
section = "example"
design = true
+++

<% tournav 3 %>

<section class="hero" aria-labelledby="flow-title">

<p class="eyebrow"><span class="dot dot-link" aria-hidden="true"></span>Tour · Flow 3 of 4</p>

<h1 id="flow-title">Kernels &amp; <em>hostile worlds</em></h1>

<p class="lede">How <code>draft</code> guarantees that a reader sees either the old page or the new page, <strong>whole</strong> — even under crashes, partial writes, power loss, and interference from other processes.</p>

</section>

<% show "notice" %>

## Step 1 · Move I/O out of your code into a pure kernel {#kernel}

No function of `draft` touches the file system. Instead, the product defines a **kernel**: a pure state machine that receives one answer and returns one `Action::Do(Request::...)`. tauten executes the request and feeds the answer back.

```rust file=spec/3.0/sketch/draft/src/kernel.rs badge=Rust_·_Kernel_state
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

Once the output directory exists, the kernel asks tauten to `Publish` the page, then handles the outcome:

```rust file=spec/3.0/sketch/draft/src/kernel.rs wrap badge=Rust_·_Transition hl=3,7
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

Because every effect is now an ordinary value, you can state a **history invariant** over every possible run of the kernel:

```rust file=spec/3.0/sketch/draft/src/kernel.rs badge=Rust_·_History_invariant hl=2,5-6
/// Only the page of a draft that may go out is ever asked for, and for any other draft nothing is changed at all.
#[tauten::invariant(of = Publisher, history = Asked)]
pub fn only_what_may_go_out<W>(_: &Config<Publisher, W>, h: &Asked) -> bool {
    match &h.read {
        Some((draft, page)) if may_publish(draft) => h.pages.iter().all(|p| p == page),
        _ => h.changes == 0,
    }
}
```

## Step 2 · One capability, two views: real host vs failure model {#capability}

To `draft`, `Publish` is one atomic request. Inside tauten's library, it expands into four OS steps: **write a new temp file → sync its data → rename over destination → sync the directory**. Each step has two implementations:

**1. On the real machine** — performs the actual OS syscall when the compiled binary runs:

```rust file=spec/3.0/sketch/iface/src/design/host.rs wrap badge=Real_machine_·_host.rs
            WriteNew { dir, path, bytes } => fs::OpenOptions::new().write(true).create_new(true).open(self.to(*dir, path)?).and_then(|mut f| f.write_all(bytes)),
```

**2. In the symbolic failure model** — splits writes byte-by-byte so a crash or power cut can land between any two bytes, or fail outright:

```rust file=spec/3.0/sketch/publish/src/model.rs wrap badge=Failure_model_·_model.rs hl=4,7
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

If the model is too optimistic compared to a real disk, replaying its runs on the built binary must fail. That replay engine is designed and not built yet (<% issue 454 %>).

## Step 3 · Add a hostile world and power loss {#world}

Between any two requests of your program, another process may modify or delete entries in the same directory:

```rust file=spec/3.0/sketch/publish/src/model.rs badge=Rust_·_Foreign_processes hl=2,4-5
/// Another program may create, change or remove either entry at any moment; cut to one foreign value.
pub fn others(w: &Dir) -> Vec<Dir> {
    [DST, TMP].iter().flat_map(|n| {
        let write = sem(w, &Request::Write { name: n, bytes: b"zz".to_vec() }).remove(0).0;
        let gone = w.seen().entries.contains_key(n).then(|| w.with(&[Change::Unlink(n)]));
        std::iter::once(write).chain(gone)
    }).collect()
}
```

Unsynced changes remain pending, and a power cut can drop any subset of them. Publishing `"bb"` over `"aa"`, here is what survives a power cut after each of the four operations:

```output file=spec/3.0/sketch/expected/publish.txt badge=Durability_table hl=4,5:ok
now: the table, from "aa" publishing "bb":
  after fill tmp         pending 3  a power loss leaves "aa"
  after sync data        pending 1  a power loss leaves "aa"
  after rename over dst  pending 2  a power loss leaves "aa" or "bb"
  after sync entries     pending 0  a power loss leaves "bb"
```

## Step 4 · Stress-test the kernel against 10 subtle bugs {#matrix}

The explorer checks four properties over three commands and two crashes against the real kernel and **ten intentionally broken variants**. Here is what each column means:

<dl class="legend">
<div><dt>P1</dt><dd>What a reader sees was asked for, whole</dd></div>
<div><dt>P2</dt><dd>What is durable on disk was asked for, whole</dd></div>
<div><dt>P3</dt><dd>Once acknowledged, the new page is durable</dd></div>
<div><dt>P4</dt><dd>Succeeds when nothing blocks it (rejects no-op code)</dd></div>
</dl>

```rust file=spec/3.0/sketch/publish/src/explore.rs wrap badge=Rust_·_World_claims hl=5,7
pub const OLD_CLAIMS: [(&str, Claim<Ghost>); 4] = [("old (as seen) or new", old_or_new_seen), ("old (as durable) or new", old_or_new_durable),
    ("whole", whole), ("acknowledged or later", acknowledged_or_later)];

/// What a reader sees was asked for, whole.
pub fn p1(c: &Config<History>, _: &BTreeSet<Value>) -> bool { c.h.asked.contains(&c.seen()) }
/// What is durable was asked for, whole.
pub fn p2(c: &Config<History>, _: &BTreeSet<Value>) -> bool { c.h.asked.contains(&c.durable()) }
```

`RED at 1+1` means 1 command + 1 crash is enough to break the property. Every single broken variant is caught by the exact claim meant to stop it:

```output file=spec/3.0/sketch/expected/publish.txt badge=Explorer_·_11_kernels hl=1:ok,2:err,4:err,8:err,12:ok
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

## Step 5 · Counterexample trace & kill matrix {#traces}

When a kernel fails, tauten prints the exact sequence of events that broke it. Here, opening `tmp` by name instead of `create_new` collides with a pending rename and loses the page on power loss:

```output file=spec/3.0/sketch/expected/publish.txt badge=Counterexample_trace tone=err hl=6:err
now: the run that breaks the kernel that opens tmp by name, when a rename of dst to tmp is pending:
  begin              reader sees absent   durable "aa"
  start publish bb   reader sees absent   durable "aa"
  kernel             reader sees absent   durable "aa"
  write tmp          reader sees absent   durable "aa"
  POWER LOSS         reader sees ""       durable ""
```

On the real `draft` kernel, killing or refusing the process at **every single request** leaves either `old` or `new` — never a torn page (which would appear as `BROKEN`):

```output file=spec/3.0/sketch/expected/draft.txt badge=Fault_injection_·_Every_request hl=10:ok,11:ok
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

Now follow `draft` to the build server — to see how a release is qualified and how the ratchet catches silent weakening.

<% tourpager 3 %>
