+++
url = "/example/constructs/"
title = "Flow 2: Constructs & refusals"
description = "Refined types with invariants, compile-time literal checks, unforgeable Green verdicts, and private I/O boundaries."
section = "example"
design = true
+++

<% tournav 2 %>

<section class="hero" aria-labelledby="flow-title">

<p class="eyebrow"><span class="dot dot-brand" aria-hidden="true"></span>Tour · Flow 2 of 4</p>

<h1 id="flow-title">Constructs &amp; <em>compile-time refusals</em></h1>

<p class="lede">Some bugs shouldn't wait for tests or solvers. A <strong>construct</strong> locks an invariant into a Rust type so invalid values, forged verdicts, and direct I/O fail to compile.</p>

</section>

<% show "notice" %>

## 1 · Lock an invariant into a type (`KeyId`) {#refined}

In another product of the sketch (`batch`, which checks signed claims), keys must be non-empty ASCII alphanumeric strings. Marking the struct with `#[tauten::refined(is_key)]` generates the checked constructor:

```rust file=spec/3.0/sketch/batch/src/types.rs badge=Rust_·_Refined_construct hl=6-7
pub const fn is_key(text: &str) -> bool {
    let (b, mut i) = (text.as_bytes(), 0);
    while i < b.len() { if !b[i].is_ascii_alphanumeric() { return false } i += 1; }
    !b.is_empty()
}
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord, Hash, Data)]
#[tauten::refined(is_key)]
pub struct KeyId(String);
```

<div class="callout">
<strong>One rule guards every backdoor:</strong> Inside the compiler, tauten checks that no other code can forge or mutate a <code>KeyId</code> — blocking direct field assignments, unsafe derives, or interior mutability cells.
</div>

## 2 · Three shortcuts that fail to compile {#refused}

When a check lives in the type system, an agent trying to cut corners gets stopped by `rustc` immediately. Every example below is a real refusal test from the 3.0 sketch:

### Shortcut A · A path literal with `../` traversal

Fixed values written in source are validated at compile time. Attempting to build a `RelPath` pointing up a directory fails with `E0080`:

```rust file=spec/3.0/sketch/stops/refused/bad-literal.rs badge=Refused_·_E0080 tone=err hl=3:err
// E0080. A literal that is not in its type.
use tauten::design::*;
pub fn up() -> RelPath { tauten::text!(RelPath, "../policy.txt") }
```

### Shortcut B · Forging a `Green` verdict by hand

tauten protects its own proof tokens the same way. Because `Green` has private fields, no code outside the one verdict function can fabricate a passing exit:

```rust file=spec/3.0/sketch/stops/refused/green-by-hand.rs badge=Refused_·_E0451 tone=err hl=4:err
// E0451. A check that ends with 0 through a `Green` of its own making.
use tauten::design::*;
use tauten::design::verdict::{Green, Hash256};
pub fn end(run: RunId) -> Exit<Green> { Exit::Passed(Green { run, tree: Hash256([0; 32]) }) }
```

### Shortcut C · Reaching for raw host I/O directly

Product code is not allowed to touch the operating system directly — it has to describe effects to a pure kernel. Trying to construct the real `Host` fails with `E0603`:

```rust file=spec/3.0/sketch/stops/refused/mint-a-host.rs badge=Refused_·_E0603 tone=err hl=3:err
// E0603. A product that takes the real side for itself.
use tauten::design::*;
pub fn host() -> impl World { tauten::design::host::Host::default() }
```

<div class="callout">
<strong>Why this matters for agent-written code:</strong> Instead of hoping a linter catches a clever workaround, the Rust type checker makes the workaround unrepresentable.
</div>

Next, see what happens when `draft` actually writes files — and how tauten tests the pure kernel against crashes, power loss, and concurrent processes.

<% tourpager 2 %>
