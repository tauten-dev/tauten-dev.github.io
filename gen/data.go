package main

import (
	"encoding/csv"
	"fmt"
	"regexp"
	"strconv"
	"strings"

	"github.com/BurntSushi/toml"
)

// Statuses, from the most certain to the least.
var Statuses = []string{"proved", "argued", "assumed", "defined", "open"}

type Statement struct{ Label, Status, Text string }

// Part is one of the twelve parts, or the model (0), with its statements.
type Part struct {
	N          int
	Slug       string
	Name       string
	Line       string
	Doc, Wiki  string
	Statements []Statement
}

func (p Part) URL() string    { return "/parts/" + p.Slug + "/" }
func (p Part) Status() string { return fmt.Sprintf("spec/3.0/status/P%02d.tsv", p.N) }
func (p Part) With(status string) (found []Statement) {
	for _, s := range p.Statements {
		if s.Status == status {
			found = append(found, s)
		}
	}
	return
}
func (p Part) Count(status string) int { return len(p.With(status)) }

// Standing is the number of statements that the design makes now: all but the refuted ones.
func (p Part) Standing() int { return len(p.Statements) - p.Count("refuted") }

func tsv(text string, fields int) ([][]string, error) {
	r := csv.NewReader(strings.NewReader(text))
	r.Comma, r.Comment, r.LazyQuotes, r.FieldsPerRecord = '\t', '#', true, fields
	return r.ReadAll()
}

func loadParts(core *Core, commit, listed string) ([]Part, error) {
	var file struct {
		Part []struct {
			N                           int
			Slug, Name, Line, Doc, Wiki string
		}
	}
	if _, err := toml.Decode(listed, &file); err != nil {
		return nil, err
	}
	var parts []Part
	for _, l := range file.Part {
		p := Part{N: l.N, Slug: l.Slug, Name: l.Name, Line: l.Line, Doc: l.Doc, Wiki: l.Wiki}
		text, err := core.read(commit, p.Status())
		if err != nil {
			return nil, err
		}
		rows, err := tsv(text, 5)
		if err != nil {
			return nil, fmt.Errorf("%s: %w", p.Status(), err)
		}
		for _, r := range rows {
			p.Statements = append(p.Statements, Statement{r[0], r[1], r[4]})
		}
		parts = append(parts, p)
	}
	return parts, sameAsTable(core, commit, parts)
}

// sameAsTable compares the counts with the table that the design prints in STATUS.md.
func sameAsTable(core *Core, commit string, parts []Part) error {
	text, err := core.read(commit, "spec/3.0/STATUS.md")
	if err != nil {
		return err
	}
	var all Part
	for _, p := range parts {
		all.Statements = append(all.Statements, p.Statements...)
	}
	for _, p := range append(parts, all) {
		cells := ""
		for _, s := range append(append([]string{}, Statuses...), "refuted") {
			cells += fmt.Sprintf(" %d |", p.Count(s))
		}
		if !strings.Contains(text, " |"+cells) {
			return fmt.Errorf("part %d: the counts |%s are not in the table of STATUS.md", p.N, cells)
		}
	}
	return nil
}

// Run is one run of the skeleton on the walkthrough's product, from expected/change.txt.
type Run struct {
	What, Command, Colour, Tier string
	Status                      int
	Base                        string
	Reasons                     []string
}

var (
	runTitle   = regexp.MustCompile("^(.*), `(\\w+)`:$")
	runVerdict = regexp.MustCompile(`^  verdict: (\w+)   tier: (\w)`)
)

// Count is what the comparison counted, or -1 without a base.
func (r Run) Count() int {
	if n, err := strconv.Atoi(strings.TrimPrefix(r.Base, "count ")); err == nil {
		return n
	}
	return -1
}

func loadRuns(text string) ([]Run, error) {
	var runs []Run
	for _, block := range strings.Split(strings.TrimSpace(text), "\n\n") {
		lines := strings.Split(block, "\n")
		title := runTitle.FindStringSubmatch(lines[0])
		if title == nil {
			return nil, fmt.Errorf("a run without a title: %q", lines[0])
		}
		r := Run{What: strings.TrimPrefix(title[1], "later: "), Command: title[2], Status: -1}
		for _, l := range lines[1:] {
			switch v := runVerdict.FindStringSubmatch(l); {
			case v != nil:
				r.Colour, r.Tier = v[1], v[2]
			case strings.HasPrefix(l, "    "):
				r.Reasons = append(r.Reasons, strings.TrimSpace(l))
			case strings.HasPrefix(l, "  base: "):
				r.Base = strings.TrimPrefix(l, "  base: ")
			case strings.HasPrefix(l, "  status "):
				r.Status, _ = strconv.Atoi(strings.TrimPrefix(l, "  status "))
			}
		}
		if r.Colour == "" || r.Status < 0 || (r.Colour == "green") != (r.Status == 0) {
			return nil, fmt.Errorf("a run that cannot be read: %+v", r)
		}
		runs = append(runs, r)
	}
	return runs, nil
}

// Stage is one stage in the life of a claim, with what was seen there for two commits.
type Stage struct{ Name, Kept, Changed string }

func loadStages(text string) ([]Stage, error) {
	rows, err := tsv(text, 7)
	if err != nil {
		return nil, err
	}
	seen := map[string]string{}
	var names []string
	for _, r := range rows {
		if r[0] != "draft" || r[2] != "d" {
			continue
		}
		seen[r[1]+" "+r[3]] = r[4]
		if r[1] == "clean" {
			names = append(names, r[3])
		}
	}
	var stages []Stage
	for _, n := range names {
		stages = append(stages, Stage{n, seen["clean "+n], seen["stale "+n]})
		if seen["stale "+n] == "" {
			return nil, fmt.Errorf("the trace has no stage %q for the changed commit", n)
		}
	}
	if len(stages) != 10 {
		return nil, fmt.Errorf("the trace has %d stages, and the page explains 10", len(stages))
	}
	return stages, nil
}

// Rule is a rule of the released tool, from its rules.toml.
type Rule struct{ ID, Title, Severity, Basis, Summary string }

func (r Rule) Slug() string   { return strings.ToLower(r.ID) }
func (r Rule) URL() string    { return "/rules/" + r.Slug() + "/" }
func (r Rule) Family() string { return Families[r.ID[4:5]] }

var Families = map[string]string{
	"E": "Effects & capabilities", "R": "Linear resources", "A": "Async & concurrency", "U": "FFI, unsafe & panics",
	"S": "Startup & ambient authority", "P": "Persisted shapes & serialization boundaries",
	"M": "Module boundaries & cycles", "C": "Structural health & complexity",
}

var Bases = map[string]string{"proved-under-assumptions": "Proved (under assumptions)", "compiler-mir": "Compiler MIR", "heuristic": "Heuristic"}

func (r Rule) BasisName() string { return Bases[r.Basis] }

type Family struct {
	Name  string
	Rules []Rule
}

func loadRules(text string) ([]Rule, []Family, error) {
	var file struct{ Rules []Rule }
	if _, err := toml.Decode(text, &file); err != nil {
		return nil, nil, err
	}
	var families []Family
	var ordered []Rule
	for _, k := range strings.Split("ERAUSPMC", "") {
		f := Family{Name: Families[k]}
		for _, r := range file.Rules {
			if r.ID[4:5] == k {
				if r.BasisName() == "" {
					return nil, nil, fmt.Errorf("%s: unknown basis %q", r.ID, r.Basis)
				}
				f.Rules = append(f.Rules, r)
			}
		}
		families, ordered = append(families, f), append(ordered, f.Rules...)
	}
	if len(ordered) != len(file.Rules) {
		return nil, nil, fmt.Errorf("a rule of a family that has no name")
	}
	return ordered, families, nil
}
