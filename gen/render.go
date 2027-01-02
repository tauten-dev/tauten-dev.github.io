package main

import (
	"bytes"
	"fmt"
	"html"
	"regexp"
	"strings"

	"github.com/alecthomas/chroma/v2"
	chromahtml "github.com/alecthomas/chroma/v2/formatters/html"
	"github.com/alecthomas/chroma/v2/lexers"
	"github.com/alecthomas/chroma/v2/styles"
	"github.com/yuin/goldmark"
	"github.com/yuin/goldmark/ast"
	"github.com/yuin/goldmark/extension"
	"github.com/yuin/goldmark/parser"
	"github.com/yuin/goldmark/renderer"
	ghtml "github.com/yuin/goldmark/renderer/html"
	"github.com/yuin/goldmark/text"
	"github.com/yuin/goldmark/util"
)

// output colours what the tool prints: the verdicts, and a count above 0.
var output = chroma.MustNewLexer(&chroma.Config{Name: "output"}, func() chroma.Rules {
	return chroma.Rules{"root": {
		{Pattern: `\b(?:green|holds|closed|builds)\b`, Type: chroma.GenericInserted},
		{Pattern: `\b(?:red|RED|BROKEN|a counterexample|no law|error\[\w+\]|POWER LOSS|KILL)\b`, Type: chroma.GenericDeleted},
		{Pattern: `\bcount [1-9]\d*`, Type: chroma.GenericEmph},
		{Pattern: `\w+|\s+|.`, Type: chroma.Text},
	}}
})

func highlight(lang, code string) (string, error) {
	var lexer chroma.Lexer = output
	if lang != "output" {
		if lexer = lexers.Get(lang); lexer == nil {
			return "", fmt.Errorf("no lexer for %q", lang)
		}
	}
	tokens, err := chroma.Coalesce(lexer).Tokenise(nil, code)
	if err != nil {
		return "", err
	}
	var b bytes.Buffer
	err = chromahtml.New(chromahtml.WithClasses(true), chromahtml.PreventSurroundingPre(true)).Format(&b, styles.Fallback, tokens)
	return b.String(), err
}

// quotes renders a fenced block. Every block is a quotation: its info string names the file it is from,
//
//	```rust file=spec/3.0/sketch/draft/src/policy.rs wrap id=law
//
// and the block has to be in that file, once, line for line, at the pinned commit.
type quotes struct {
	core  *Core
	pins  Pins
	count *int
}

func (q quotes) RegisterFuncs(r renderer.NodeRendererFuncRegisterer) {
	r.Register(ast.KindFencedCodeBlock, q.render)
	r.Register(ast.KindCodeBlock, func(util.BufWriter, []byte, ast.Node, bool) (ast.WalkStatus, error) {
		return ast.WalkStop, fmt.Errorf("an indented code block: quote a file in a fenced one")
	})
}

func (q quotes) render(w util.BufWriter, source []byte, node ast.Node, entering bool) (ast.WalkStatus, error) {
	if !entering {
		return ast.WalkContinue, nil
	}
	n := node.(*ast.FencedCodeBlock)
	if n.Info == nil {
		return ast.WalkStop, fmt.Errorf("a code block that names no file")
	}
	words := strings.Fields(string(n.Info.Segment.Value(source)))
	at := map[string]string{"commit": "design"}
	for _, word := range words[1:] {
		k, v, _ := strings.Cut(word, "=")
		at[k] = v
	}
	var b strings.Builder
	for i := 0; i < n.Lines().Len(); i++ {
		line := n.Lines().At(i)
		b.Write(line.Value(source))
	}
	code, file := b.String(), at["file"]
	commit, short := q.pins.Design.Commit, strings.TrimPrefix(file, "spec/3.0/")
	if at["commit"] == "release" {
		commit = q.pins.Release.Commit
	}
	whole, err := q.core.read(commit, file)
	if err != nil {
		return ast.WalkStop, fmt.Errorf("quoting %q: %w", file, err)
	}
	if found := strings.Count("\n"+whole, "\n"+code); found != 1 {
		return ast.WalkStop, fmt.Errorf("the example is in %s %d times at %.7s, and has to be there once:\n%s", file, found, commit, code)
	}
	first := strings.Count(whole[:strings.Index("\n"+whole, "\n"+code)], "\n") + 1
	last := first + strings.Count(code, "\n") - 1
	*q.count++

	shown, err := highlight(words[0], strings.TrimSuffix(dedent(code), "\n"))
	if err != nil {
		return ast.WalkStop, err
	}
	class, id := "quote", ""
	if words[0] == "output" {
		class += " output"
	}
	if _, ok := at["wrap"]; ok {
		class += " wrap"
	}
	if at["id"] != "" {
		id = ` id="` + at["id"] + `"`
	}
	lines, hash := fmt.Sprintf("lines %d to %d", first, last), fmt.Sprintf("#L%d-L%d", first, last)
	if first == last {
		lines, hash = fmt.Sprintf("line %d", first), fmt.Sprintf("#L%d", first)
	}
	fmt.Fprintf(w, `<figure class="%s"%s><pre tabindex="0" role="region" aria-label="%s, %s"><code>%s</code></pre><figcaption><a href="%s%s">%s</a>, %s</figcaption></figure>`+"\n",
		class, id, html.EscapeString(short), lines, shown, q.core.link(commit, file), hash, html.EscapeString(short), lines)
	return ast.WalkSkipChildren, nil
}

// dedent takes away the indentation that all lines share.
func dedent(code string) string {
	lines, least := strings.Split(code, "\n"), -1
	for _, l := range lines {
		if strings.TrimSpace(l) == "" {
			continue
		}
		if n := len(l) - len(strings.TrimLeft(l, " ")); least < 0 || n < least {
			least = n
		}
	}
	for i, l := range lines {
		if least > 0 && len(l) >= least {
			lines[i] = l[least:]
		}
	}
	return strings.Join(lines, "\n")
}

func newMarkdown(q quotes) goldmark.Markdown {
	return goldmark.New(
		goldmark.WithExtensions(extension.Table, extension.Typographer),
		goldmark.WithParserOptions(parser.WithAutoHeadingID(), parser.WithAttribute()),
		goldmark.WithRendererOptions(ghtml.WithUnsafe(), renderer.WithNodeRenderers(util.Prioritized(q, 100))),
	)
}

func markdown(md goldmark.Markdown, source string) (string, error) {
	var b bytes.Buffer
	err := md.Convert([]byte(source), &b)
	return b.String(), err
}

// inline renders one sentence of the design, with its issue numbers as links.
var issueNumber = regexp.MustCompile(`(^|[^\w/\[])#(\d+)\b`)

func inline(md goldmark.Markdown, repository, source string) (string, error) {
	out, err := markdown(md, issueNumber.ReplaceAllString(source, "$1[#$2]("+repository+"/issues/$2)"))
	out = strings.TrimSpace(out)
	return strings.TrimSuffix(strings.TrimPrefix(out, "<p>"), "</p>"), err
}

// section is the text below one second-level heading of a page of the design, up to the next.
func section(page, heading string) string {
	source := []byte(page)
	doc := goldmark.New().Parser().Parse(text.NewReader(source))
	from, to := -1, len(source)
	for n := doc.FirstChild(); n != nil; n = n.NextSibling() {
		h, ok := n.(*ast.Heading)
		if !ok || h.Level > 2 || h.Lines().Len() == 0 {
			continue
		}
		line := h.Lines().At(0)
		if from >= 0 {
			to = bytes.LastIndexByte(source[:line.Start], '\n') + 1
			break
		}
		if string(line.Value(source)) == heading {
			from = line.Stop
		}
	}
	if from < 0 {
		return ""
	}
	return strings.TrimSpace(string(source[from:to]))
}
