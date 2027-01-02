package main

import (
	"crypto/sha256"
	"fmt"
	"io/fs"
	"math"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"

	"golang.org/x/net/html"
)

func digest(file string) (string, error) {
	b, err := os.ReadFile(file)
	return fmt.Sprintf("%x", sha256.Sum256(b))[:8], err
}

type document struct {
	ids   map[string]bool
	links []string
}

func readDocument(file string) (document, error) {
	d := document{ids: map[string]bool{}}
	f, err := os.Open(file)
	if err != nil {
		return d, err
	}
	defer f.Close()
	root, err := html.Parse(f)
	if err != nil {
		return d, err
	}
	for n := range root.Descendants() {
		for _, a := range n.Attr {
			switch {
			case a.Key == "id" && d.ids[a.Val]:
				return d, fmt.Errorf("%s: two elements with the id %q", file, a.Val)
			case a.Key == "id":
				d.ids[a.Val] = true
			case a.Key == "href" && n.Data == "a":
				d.links = append(d.links, a.Val)
			case a.Key == "src", a.Key == "href" && n.Data == "link" && !canonical(n):
				if !strings.HasPrefix(a.Val, "/") {
					return d, fmt.Errorf("%s: loads %s from elsewhere", file, a.Val)
				}
				d.links = append(d.links, a.Val)
			}
		}
	}
	return d, nil
}

func canonical(n *html.Node) bool {
	for _, a := range n.Attr {
		if a.Key == "rel" && a.Val == "canonical" {
			return true
		}
	}
	return false
}

// kept are the addresses of the 2.x site. People have links to them.
var kept = append(strings.Fields("start library proofs status changelog rules"), strings.Fields(strings.ReplaceAll(
	" a008 a020 c001 c002 c003 c004 e001 e002 m001 m002 m003 p001 p002 r006 s050 s051 u003 u004", " ", " rules/tau-"))...)

// check reads the built site: each link inside it, and each link to a file of the core repository at a commit.
func check(s *Site, out string) error {
	docs := map[string]document{}
	err := filepath.WalkDir(out, func(file string, e fs.DirEntry, err error) error {
		if err != nil || filepath.Ext(file) != ".html" {
			return err
		}
		d, err := readDocument(file)
		docs[file] = d
		return err
	})
	if err != nil {
		return err
	}
	var wrong []string
	for _, page := range kept {
		if _, ok := docs[filepath.Join(out, page, "index.html")]; !ok {
			wrong = append(wrong, "an address of the 2.x site is gone: /"+page)
		}
	}
	files := s.Pins.Repository + "/"
	for file, d := range docs {
		for _, l := range d.links {
			u, err := url.Parse(l)
			if err != nil {
				return err
			}
			if rest, ok := strings.CutPrefix(u.Scheme+"://"+u.Host+u.Path, files); ok {
				if p := strings.SplitN(rest, "/", 3); len(p) == 3 && (p[0] == "blob" || p[0] == "tree") && !s.core.exists(p[1], p[2]) {
					wrong = append(wrong, file+" -> "+l)
				}
				continue
			}
			if u.Host != "" {
				continue
			}
			target := file
			if u.Path != "" {
				target = filepath.Join(out, filepath.FromSlash(u.Path))
				if strings.HasSuffix(u.Path, "/") {
					target = filepath.Join(target, "index.html")
				}
			}
			if _, err := os.Stat(target); err != nil || u.Fragment != "" && !docs[target].ids[u.Fragment] {
				wrong = append(wrong, file+" -> "+l)
			}
		}
	}
	if len(wrong) > 0 {
		return fmt.Errorf("links that lead nowhere:\n  %s", strings.Join(wrong, "\n  "))
	}
	return contrast("assets/site.css")
}

var colour = regexp.MustCompile(`--([\w-]+):\s*light-dark\((#\w{6}),\s*(#\w{6})\)`)

func luminance(hex string) float64 {
	v, _ := strconv.ParseUint(hex[1:], 16, 32)
	channel := func(c uint64) float64 {
		x := float64(c&255) / 255
		if x <= 0.04045 {
			return x / 12.92
		}
		return math.Pow((x+0.055)/1.055, 2.4)
	}
	return 0.2126*channel(v>>16) + 0.7152*channel(v>>8) + 0.0722*channel(v)
}

// contrast asks 4.5 to 1 of every text and syntax colour, on every surface ground it is used on, in both themes.
func contrast(file string) error {
	css, err := os.ReadFile(file)
	if err != nil {
		return err
	}
	colours := map[string][]string{}
	for _, m := range colour.FindAllStringSubmatch(string(css), -1) {
		colours[m[1]] = m[2:]
	}
	for _, text := range []string{
		"ink", "soft", "brand", "link", "green", "red", "slack", "note",
		"syn-kw", "syn-type", "syn-fn", "syn-str", "syn-num", "syn-com",
	} {
		for _, ground := range []string{"paper", "sheet", "surface"} {
			for theme, name := range []string{"light", "dark"} {
				if colours[text] == nil || colours[ground] == nil {
					return fmt.Errorf("%s: no colour --%s or --%s", file, text, ground)
				}
				a, b := luminance(colours[text][theme]), luminance(colours[ground][theme])
				if r := (math.Max(a, b) + 0.05) / (math.Min(a, b) + 0.05); r < 4.5 {
					return fmt.Errorf("%s: --%s on --%s has a contrast of %.2f in the %s theme", file, text, ground, r, name)
				}
			}
		}
	}
	return nil
}
