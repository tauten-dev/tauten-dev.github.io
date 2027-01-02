// The generator of tauten.dev.
//
//	go run ./gen          builds public/ from content/, templates/, assets/ and the commits in pins.toml
//
// It reads the core repository at the pinned commits only, and fails when a quoted example is no longer in its file, when
// a link leads nowhere, or when a pair of colours has too little contrast.
package main

import (
	"bytes"
	"flag"
	"fmt"
	"html/template"
	"os"
	"path"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	texttemplate "text/template"

	"github.com/BurntSushi/toml"
	"github.com/yuin/goldmark"
)

// Page is one page of the site. The front matter of a file in content/ fills the first fields.
type Page struct {
	URL, Title, Description string
	Section                 string // the entry of the navigation that is marked
	Design                  bool   // the page shows 3.0, so it says that 3.0 is a design
	To                      string // a page that moved: its new address
	Body                    template.HTML
	Site                    *Site
}

// TourFlow describes one focused flow of the guided 3.0 tour.
type TourFlow struct {
	N       int
	Slug    string
	Title   string
	Short   string
	Summary string
	Tries   string
	Outcome string
	URL     string
}

var tourFlows = []TourFlow{
	{
		N:       1,
		Slug:    "decisions",
		Title:   "Decisions & laws",
		Short:   "Decisions & laws",
		Summary: "Write a decision function, see the build refuse it without a law, add a law and cases, catch a real bug at tier b, and fix it.",
		Tries:   "A forgotten check on blocked drafts",
		Outcome: "Caught before merge, with a concrete counterexample",
		URL:     "/example/decisions/",
	},
	{
		N:       2,
		Slug:    "constructs",
		Title:   "Constructs & refusals",
		Short:   "Constructs",
		Summary: "Lock invariants into types, reject invalid literals at compile time, and make forged verdicts or raw I/O impossible to compile.",
		Tries:   "Bad path literals, forged Green values, raw host I/O",
		Outcome: "Refused by rustc before any test runs",
		URL:     "/example/constructs/",
	},
	{
		N:       3,
		Slug:    "world",
		Title:   "Kernels & hostile worlds",
		Short:   "Kernels & world",
		Summary: "Separate effect ordering into a pure state machine and explore it against crashes, partial writes, power loss, and concurrent processes.",
		Tries:   "10 subtle atomic-publish bugs under power loss",
		Outcome: "Every broken kernel refuted with a step-by-step trace",
		URL:     "/example/world/",
	},
	{
		N:       4,
		Slug:    "release",
		Title:   "Qualification & the ratchet",
		Short:   "Release & ratchet",
		Summary: "Qualify from a clean checkout at tier d, verify a safe refactor scores count 0, and watch the ratchet flag a weakened law at count 12.",
		Tries:   "Reverting to buggy code and weakening the law to pass",
		Outcome: "Green run held at count 12 until a human reviews the list",
		URL:     "/example/release/",
	},
}

// Site is what every template can see.
type Site struct {
	Pins      Pins
	Parts     []Part // the model, then the twelve
	Runs      []Run
	Stages    []Stage
	Rules     []Rule
	Families  []Family
	Flows     []TourFlow
	Version   string // of the style sheet, for its address
	JSVersion string // of site.js, for its address
	ThemeVer  string // of theme.js, for its address
	core      *Core
	md        goldmark.Markdown
	views     *template.Template
}

func (s *Site) Twelve() []Part  { return s.Parts[1:] }
func (s *Site) Part(n int) Part { return s.Parts[n] }
func (s *Site) Total(status string) (n int) {
	for _, p := range s.Parts {
		n += p.Count(status)
	}
	return
}
func (s *Site) Standing() (n int) {
	for _, p := range s.Parts {
		n += p.Standing()
	}
	return
}
func (s *Site) Design(file string) string  { return s.core.link(s.Pins.Design.Commit, file) }
func (s *Site) Release(file string) string { return s.core.link(s.Pins.Release.Commit, file) }

// Share is a part of a whole in percent, for the widths in a bar.
func (s *Site) Share(n, of int) string { return fmt.Sprintf("%.3f%%", 100*float64(n)/float64(of)) }
func (s *Site) Statuses() []string     { return Statuses }

// Inline renders a sentence that comes from the design.
func (s *Site) Inline(source string) (template.HTML, error) {
	out, err := inline(s.md, s.Pins.Repository, source)
	return template.HTML(out), err
}

var relativeLink = regexp.MustCompile(`\]\(([^)#:]+)(#[^)]*)?\)`)

// Says is a section of a page of the design, with its links made to lead to the pinned commit.
func (s *Site) Says(p Part, heading string) (template.HTML, error) {
	text, err := s.core.read(s.Pins.Design.Commit, p.Doc)
	if err != nil {
		return "", err
	}
	source := relativeLink.ReplaceAllStringFunc(section(text, heading), func(l string) string {
		m := relativeLink.FindStringSubmatch(l)
		return "](" + s.Design(path.Join(path.Dir(p.Doc), m[1])) + m[2] + ")"
	})
	out, err := markdown(s.md, source)
	return template.HTML(out), err
}

func (s *Site) view(name string, data any) (template.HTML, error) {
	var b bytes.Buffer
	err := s.views.ExecuteTemplate(&b, name, data)
	return template.HTML(b.String()), err
}

// fill renders a content file: first the calls between <% and %>, then the markdown.
func (s *Site) fill(source string) (template.HTML, error) {
	cleanHTML := func(out template.HTML, err error) (string, error) {
		if err != nil {
			return "", err
		}
		return "\n" + blankLines.ReplaceAllString(strings.TrimSpace(string(out)), "\n") + "\n", nil
	}
	t, err := texttemplate.New("content").Delims("<%", "%>").Funcs(texttemplate.FuncMap{
		// A blank line would end the block of HTML in markdown.
		"show": func(name string) (string, error) {
			out, err := s.view(name, s)
			return cleanHTML(out, err)
		},
		"tournav": func(active int) (string, error) {
			out, err := s.view("tour-nav", map[string]any{"Site": s, "Active": active})
			return cleanHTML(out, err)
		},
		"tourpager": func(active int) (string, error) {
			data := map[string]any{"Site": s, "Active": active}
			if active > 1 && active <= len(s.Flows) {
				data["Before"] = s.Flows[active-2]
			}
			if active >= 1 && active < len(s.Flows) {
				data["After"] = s.Flows[active]
			}
			out, err := s.view("tour-pager", data)
			return cleanHTML(out, err)
		},
		"issue":   func(n int) string { return fmt.Sprintf("[#%d](%s/issues/%d)", n, s.Pins.Repository, n) },
		"design":  s.Design,
		"release": s.Release,
	}).Parse(source)
	if err != nil {
		return "", err
	}
	var b strings.Builder
	if err := t.Execute(&b, s); err != nil {
		return "", err
	}
	out, err := markdown(s.md, b.String())
	return template.HTML(out), err
}

var blankLines = regexp.MustCompile(`\n\s*\n`)

func (s *Site) content(file string) (Page, error) {
	raw, err := os.ReadFile(filepath.Join("content", file))
	if err != nil {
		return Page{}, err
	}
	pieces := strings.SplitN(string(raw), "+++\n", 3)
	if len(pieces) != 3 {
		return Page{}, fmt.Errorf("%s: no front matter", file)
	}
	p := Page{Site: s}
	if _, err := toml.Decode(pieces[1], &p); err != nil {
		return Page{}, fmt.Errorf("%s: %w", file, err)
	}
	if p.Body, err = s.fill(pieces[2]); err != nil {
		return Page{}, fmt.Errorf("%s: %w", file, err)
	}
	return p, nil
}

func (s *Site) pages() ([]Page, error) {
	var pages []Page
	for _, file := range []string{
		"index.md",
		"toolchain.md",
		"example.md",
		"example/decisions.md",
		"example/constructs.md",
		"example/world.md",
		"example/release.md",
		"parts.md",
		"tiers.md",
		"status.md",
		"2.x.md",
		"404.md",
	} {
		p, err := s.content(file)
		if err != nil {
			return nil, err
		}
		pages = append(pages, p)
	}
	for i, part := range s.Twelve() {
		lead, err := s.content(fmt.Sprintf("parts/%02d.md", part.N))
		if err != nil {
			return nil, err
		}
		data := map[string]any{"Site": s, "Part": part, "Lead": lead.Body}
		if i > 0 {
			data["Before"] = s.Twelve()[i-1]
		}
		if i < len(s.Twelve())-1 {
			data["After"] = s.Twelve()[i+1]
		}
		body, err := s.view("part", data)
		if err != nil {
			return nil, err
		}
		pages = append(pages, Page{URL: part.URL(), Title: fmt.Sprintf("%d %s", part.N, part.Name), Description: part.Line, Section: "parts", Design: true, Body: body, Site: s})
	}
	rules, err := s.view("rules", s)
	if err != nil {
		return nil, err
	}
	pages = append(pages, Page{URL: "/rules/", Title: "Rules of tauten 2.x", Description: fmt.Sprintf("The %d rules of tauten %s", len(s.Rules), s.Pins.Release.Version), Section: "2.x", Body: rules, Site: s})
	for i, r := range s.Rules {
		data := map[string]any{"Site": s, "Rule": r}
		if i > 0 {
			data["Before"] = s.Rules[i-1]
		}
		if i < len(s.Rules)-1 {
			data["After"] = s.Rules[i+1]
		}
		body, err := s.view("rule", data)
		if err != nil {
			return nil, err
		}
		pages = append(pages, Page{URL: r.URL(), Title: r.ID, Description: r.Title, Section: "2.x", Body: body, Site: s})
	}
	// Pages of the 2.x site, whose addresses are kept.
	for from, to := range map[string]string{"/start/": "/2.x/#install", "/library/": "/2.x/#library", "/proofs/": "/2.x/#proofs", "/changelog/": "/2.x/#changelog"} {
		pages = append(pages, Page{URL: from, Title: "Moved", To: to, Section: "2.x", Site: s})
	}
	sort.SliceStable(pages, func(i, j int) bool { return pages[i].URL < pages[j].URL })
	return pages, nil
}

func build(coreDir, out string) error {
	s := &Site{Flows: tourFlows}
	if _, err := toml.DecodeFile("pins.toml", &s.Pins); err != nil {
		return err
	}
	design, release := s.Pins.Design.Commit, s.Pins.Release.Commit
	var err error
	if s.core, err = openCore(coreDir, s.Pins.Repository, design, release); err != nil {
		return err
	}
	quoted := 0
	s.md = newMarkdown(quotes{s.core, s.Pins, &quoted})

	listed, err := os.ReadFile("content/parts.toml")
	if err != nil {
		return err
	}
	if s.Parts, err = loadParts(s.core, design, string(listed)); err != nil {
		return err
	}
	changes, err := s.core.read(design, "spec/3.0/sketch/expected/change.txt")
	if err != nil {
		return err
	}
	if s.Runs, err = loadRuns(changes); err != nil {
		return err
	}
	trace, err := s.core.read(design, "spec/3.0/trace/trace.tsv")
	if err != nil {
		return err
	}
	if s.Stages, err = loadStages(trace); err != nil {
		return err
	}
	rules, err := s.core.read(release, "rules.toml")
	if err != nil {
		return err
	}
	if s.Rules, s.Families, err = loadRules(rules); err != nil {
		return err
	}
	if s.Version, err = digest("assets/site.css"); err != nil {
		return err
	}
	if s.JSVersion, err = digest("assets/site.js"); err != nil {
		return err
	}
	if s.ThemeVer, err = digest("assets/theme.js"); err != nil {
		return err
	}
	if s.views, err = template.New("").Funcs(template.FuncMap{
		"cmd": renderSnippet,
	}).ParseGlob("templates/*.html"); err != nil {
		return err
	}
	pages, err := s.pages()
	if err != nil {
		return err
	}

	if err := os.RemoveAll(out); err != nil {
		return err
	}
	if err := os.CopyFS(filepath.Join(out, "assets"), os.DirFS("assets")); err != nil {
		return err
	}
	var listing strings.Builder
	for _, p := range pages {
		name := "page"
		if p.To != "" {
			name = "moved"
		}
		html, err := s.view(name, p)
		if err != nil {
			return fmt.Errorf("%s: %w", p.URL, err)
		}
		file := filepath.Join(out, filepath.FromSlash(p.URL), "index.html")
		if p.URL == "/404.html" {
			file = filepath.Join(out, "404.html")
		} else if p.To == "" {
			fmt.Fprintf(&listing, "  <url><loc>%s%s</loc></url>\n", s.Pins.Site, p.URL)
		}
		if err := write(file, string(html)); err != nil {
			return err
		}
	}
	for file, text := range map[string]string{
		"sitemap.xml":     "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n" + listing.String() + "</urlset>\n",
		"robots.txt":      "User-agent: *\nAllow: /\nSitemap: " + s.Pins.Site + "/sitemap.xml\n",
		"CNAME":           strings.TrimPrefix(s.Pins.Site, "https://") + "\n",
		".nojekyll":       "",
		"build-info.json": fmt.Sprintf("{\n  \"design\": %q,\n  \"release\": %q,\n  \"pages\": %d\n}\n", design, release, len(pages)),
	} {
		if err := write(filepath.Join(out, file), text); err != nil {
			return err
		}
	}
	if err := check(s, out); err != nil {
		return err
	}
	fmt.Printf("%s: %d pages, %d quotations found in their files, links and contrast checked\n", out, len(pages), quoted)
	return nil
}

func write(file, text string) error {
	if err := os.MkdirAll(filepath.Dir(file), 0o755); err != nil {
		return err
	}
	return os.WriteFile(file, []byte(text), 0o644)
}

func main() {
	core := flag.String("core", "", "a clone of the core repository that has the pinned commits (default: fetch them into .cache/)")
	out := flag.String("out", "public", "the directory to write")
	flag.Parse()
	if err := build(*core, *out); err != nil {
		fmt.Fprintln(os.Stderr, "build failed:", err)
		os.Exit(1)
	}
}
