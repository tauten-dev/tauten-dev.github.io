# tauten.dev

Source of the website of [tauten](https://github.com/tauten-dev/tauten). It shows the design of version 3.0, which is not
built yet, and keeps a reference for 2.x.

## Build

Needs Go and git.

```console
$ go run ./gen
```

This writes `public/`. The generator fetches the two commits of the core repository that `pins.toml` names into `.cache/`,
and reads nothing else of it. With a clone that has both commits, `-core ../tauten` saves the download. Any static file
server can show the result.

A push to `main` runs the same command and deploys `public/` to GitHub Pages. A pull request is only built.

## What is where

| Path | What it is |
|---|---|
| `pins.toml` | the commit of the design, and the 2.x release |
| `content/` | the text of the pages, in Markdown. `<% … %>` calls the generator, for a diagram, a number or a link |
| `content/parts.toml` | the names of the twelve parts and their pages in the design |
| `templates/` | the frame of a page, the diagrams, the pages of parts and rules |
| `assets/` | the style sheet, fonts and pictures, served as they are |
| `gen/` | the generator |

## Examples are quotations

Every block of code or output names the file that it is from:

````markdown
```rust file=spec/3.0/sketch/draft/src/policy.rs
pub fn may_publish(draft: &Draft) -> bool { draft.approved && !draft.blocked }
```
````

The block has to be in that file exactly once, line for line, at the pinned commit. The build adds the link with the line
numbers, and fails when the text is not there. `wrap` breaks long lines, `id=…` gives the block an address, and
`commit=release` quotes the 2.x release. An example that does not exist in the core repository is added there first.

The diagrams of runs and of a claim, the counts of statements, the open questions and the 2.x rules are read from the core
repository as well.

## What else fails the build

- a link inside the site, or to a file of the core repository, that leads nowhere;
- an address of the 2.x site that is gone;
- a page that loads something from elsewhere;
- text with a contrast below 4.5 to 1, in the light or the dark theme;
- counts of statements that differ from the table in the design's `STATUS.md`.

The fonts are Newsreader, Inter, and JetBrains Mono, under the SIL Open Font License, with their licences in `assets/fonts/`.
