package main

import (
	"bytes"
	"fmt"
	"html"
	"html/template"
	"regexp"
	"strconv"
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

// output colours what tauten prints: headings, field labels, verdicts, counterexamples, counts, and noisy lists.
var output = chroma.MustNewLexer(&chroma.Config{Name: "output"}, func() chroma.Rules {
	return chroma.Rules{"root": {
		// De-emphasise the long list of functions that owe nothing so verdicts pop cleanly.
		{Pattern: `[ \t]+functions that owe nothing, \d+:[^\n]*`, Type: chroma.CommentSingle},
		// Key verdicts and failure modes.
		{Pattern: `\b(?:RED at \d+\+\d+|red|RED|BROKEN|a counterexample|no law|error\[\w+\]|POWER LOSS|KILL|status 1)\b`, Type: chroma.GenericDeleted},
		{Pattern: `error: [^\n]+`, Type: chroma.GenericDeleted},
		{Pattern: `\b(?:green|holds|closed|builds|status 0|count 0|0 relaxations|true)\b`, Type: chroma.GenericInserted},
		{Pattern: `\b(?:count [1-9]\d*|NOT a qualification|status 2|D-\d{2})\b`, Type: chroma.GenericEmph},
		// Structural labels in tauten output.
		{Pattern: `\b(?:verdict|tier|claims|base|pending|configurations|worlds):`, Type: chroma.NameAttribute},
		// Commands in backticks and quoted literals.
		{Pattern: "`[^`]+`", Type: chroma.NameDecorator},
		{Pattern: `"[^"]*"`, Type: chroma.LiteralString},
		// Claims & tiers.
		{Pattern: `\bP[1-4]\b`, Type: chroma.KeywordType},
		{Pattern: `^\d+\.\s+[^\n]+`, Type: chroma.GenericHeading},
		{Pattern: `\w+|\s+|.`, Type: chroma.Text},
	}}
})

// splitTokenLines splits a slice of Chroma tokens at newline boundaries so each line can be
// rendered with exact line numbers and optional per-line highlight classes without broken spans.
func splitTokenLines(tokens []chroma.Token) [][]chroma.Token {
	lines := [][]chroma.Token{{}}
	for _, tok := range tokens {
		if !strings.Contains(tok.Value, "\n") {
			lines[len(lines)-1] = append(lines[len(lines)-1], tok)
			continue
		}
		parts := strings.Split(tok.Value, "\n")
		for i, part := range parts {
			if i > 0 {
				lines = append(lines, []chroma.Token{})
			}
			if part != "" {
				lines[len(lines)-1] = append(lines[len(lines)-1], chroma.Token{Type: tok.Type, Value: part})
			}
		}
	}
	return lines
}

// parseHighlights parses specs like "2,4-6:err,8:ok" into a map of 1-based line index -> class suffix.
func parseHighlights(spec string) (map[int]string, error) {
	marks := map[int]string{}
	if spec == "" {
		return marks, nil
	}
	for _, item := range strings.Split(spec, ",") {
		item = strings.TrimSpace(item)
		if item == "" {
			continue
		}
		rangePart, kind, hasKind := strings.Cut(item, ":")
		cls := "hl"
		if hasKind {
			switch kind {
			case "err", "ok", "warn":
				cls = "hl hl-" + kind
			default:
				return nil, fmt.Errorf("unknown highlight kind %q in %q", kind, spec)
			}
		}
		aStr, bStr, isRange := strings.Cut(rangePart, "-")
		a, err := strconv.Atoi(aStr)
		if err != nil || a < 1 {
			return nil, fmt.Errorf("invalid highlight line %q", item)
		}
		b := a
		if isRange {
			b, err = strconv.Atoi(bStr)
			if err != nil || b < a {
				return nil, fmt.Errorf("invalid highlight range %q", item)
			}
		}
		for i := a; i <= b; i++ {
			marks[i] = cls
		}
	}
	return marks, nil
}

func highlightLines(lang, code string, firstLine int, showLines bool, marks map[int]string) (string, error) {
	var lexer chroma.Lexer = output
	if lang != "output" {
		if lexer = lexers.Get(lang); lexer == nil {
			return "", fmt.Errorf("no lexer for %q", lang)
		}
	}
	iter, err := chroma.Coalesce(lexer).Tokenise(nil, code)
	if err != nil {
		return "", err
	}
	tokLines := splitTokenLines(iter.Tokens())
	fmtr := chromahtml.New(chromahtml.WithClasses(true), chromahtml.PreventSurroundingPre(true))

	var out strings.Builder
	for i, lineToks := range tokLines {
		var lb bytes.Buffer
		if len(lineToks) > 0 {
			if err := fmtr.Format(&lb, styles.Fallback, chroma.Literator(lineToks...)); err != nil {
				return "", err
			}
		}
		lineCls := "line"
		if m, ok := marks[i+1]; ok {
			lineCls += " " + m
		}
		out.WriteString(`<span class="` + lineCls + `">`)
		if showLines {
			fmt.Fprintf(&out, `<span class="ln" aria-hidden="true">%d</span>`, firstLine+i)
		}
		out.WriteString(`<span class="lc">` + lb.String() + `</span></span>`)
	}
	return out.String(), nil
}

// quotes renders a fenced block. Every block is a quotation: its info string names the file it is from,
//
//	```rust file=spec/3.0/sketch/draft/src/policy.rs badge=Rust_·_Law hl=2:ok id=law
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

func defaultBadge(lang string) string {
	switch lang {
	case "rust":
		return "Rust"
	case "output":
		return "tauten output"
	case "console":
		return "Shell"
	case "toml":
		return "TOML"
	default:
		return strings.ToUpper(lang)
	}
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

	marks, err := parseHighlights(at["hl"])
	if err != nil {
		return ast.WalkStop, fmt.Errorf("highlighting %q: %w", file, err)
	}
	lang := words[0]
	_, noLines := at["nolines"]
	showLines := lang != "output" && lang != "console" && !noLines

	shown, err := highlightLines(lang, strings.TrimSuffix(dedent(code), "\n"), first, showLines, marks)
	if err != nil {
		return ast.WalkStop, err
	}

	class, id := "quote", ""
	if lang == "output" {
		class += " output"
	} else {
		class += " code-block"
	}
	if showLines {
		class += " numbered"
	}
	if _, ok := at["wrap"]; ok {
		class += " wrap"
	}
	if tone := at["tone"]; tone != "" {
		class += " tone-" + tone
	}
	if at["id"] != "" {
		id = ` id="` + html.EscapeString(at["id"]) + `"`
	}

	badge := defaultBadge(lang)
	if rawBadge := at["badge"]; rawBadge != "" {
		badge = strings.ReplaceAll(rawBadge, "_", " ")
	}
	lines, hash := fmt.Sprintf("L%d–%d", first, last), fmt.Sprintf("#L%d-L%d", first, last)
	ariaLines := fmt.Sprintf("lines %d to %d", first, last)
	if first == last {
		lines, hash = fmt.Sprintf("L%d", first), fmt.Sprintf("#L%d", first)
		ariaLines = fmt.Sprintf("line %d", first)
	}
	fmt.Fprintf(w,
		`<figure class="%s"%s><div class="quote-head"><span class="quote-badge">%s</span><a class="quote-file" href="%s%s">%s <span class="quote-lines">%s</span></a><button class="quote-copy" type="button" hidden>Copy</button></div><pre tabindex="0" role="region" aria-label="%s, %s"><code>%s</code></pre></figure>`+"\n",
		class, id, html.EscapeString(badge), q.core.link(commit, file), hash, html.EscapeString(short), lines, html.EscapeString(short), ariaLines, shown)
	return ast.WalkSkipChildren, nil
}

// renderSnippet highlights a standalone command snippet (used on /toolchain/ for real CLI examples)
// with the same chrome and Copy button as verbatim quotations, without relaxing the quotation check on markdown fences.
func renderSnippet(lang, badge, label, href, tone, code string) (template.HTML, error) {
	shown, err := highlightLines(lang, strings.TrimSpace(dedent(code)), 1, false, nil)
	if err != nil {
		return "", err
	}
	class := "quote code-block snippet"
	if tone != "" {
		class += " tone-" + tone
	}
	var out strings.Builder
	fmt.Fprintf(&out,
		`<figure class="%s"><div class="quote-head"><span class="quote-badge">%s</span><a class="quote-file" href="%s">%s</a><button class="quote-copy" type="button" hidden>Copy</button></div><pre tabindex="0" role="region" aria-label="%s"><code>%s</code></pre></figure>`,
		class, html.EscapeString(badge), html.EscapeString(href), html.EscapeString(label), html.EscapeString(badge+" commands"), shown)
	return template.HTML(out.String()), nil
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
