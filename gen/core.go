package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

// Pins is pins.toml.
type Pins struct {
	Repository string
	Site       string
	Design     struct{ Commit string }
	Release    struct{ Version, Commit string }
}

// Core reads files of the core repository at a pinned commit. Nothing is read from a working copy.
type Core struct {
	dir  string
	url  string
	seen map[string]string
}

func git(dir string, args ...string) (string, error) {
	cmd := exec.Command("git", append([]string{"-C", dir}, args...)...)
	var errs strings.Builder
	cmd.Stderr = &errs
	out, err := cmd.Output()
	if err != nil {
		return "", fmt.Errorf("git %s: %s", strings.Join(args, " "), strings.TrimSpace(errs.String()))
	}
	return string(out), nil
}

// openCore uses the clone in dir, or keeps a small one of its own in .cache and fetches the pinned commits into it.
func openCore(dir, url string, commits ...string) (*Core, error) {
	own := dir == ""
	if own {
		dir = filepath.Join(".cache", "core.git")
		if _, err := os.Stat(dir); err != nil {
			if err := os.MkdirAll(dir, 0o755); err != nil {
				return nil, err
			}
			if _, err := git(dir, "init", "--quiet", "--bare"); err != nil {
				return nil, err
			}
		}
	}
	for _, c := range commits {
		if _, err := git(dir, "cat-file", "-e", c+"^{commit}"); err == nil {
			continue
		}
		if !own {
			return nil, fmt.Errorf("%s does not have the pinned commit %s", dir, c)
		}
		if _, err := git(dir, "fetch", "--quiet", "--depth", "1", url, c); err != nil {
			return nil, err
		}
	}
	return &Core{dir: dir, url: url, seen: map[string]string{}}, nil
}

func (c *Core) read(commit, path string) (string, error) {
	key := commit + ":" + path
	if text, ok := c.seen[key]; ok {
		return text, nil
	}
	text, err := git(c.dir, "show", key)
	if err == nil {
		c.seen[key] = text
	}
	return text, err
}

func (c *Core) exists(commit, path string) bool {
	_, err := git(c.dir, "cat-file", "-e", commit+":"+strings.TrimSuffix(path, "/"))
	return err == nil
}

// link is the address of a file or a directory at a commit.
func (c *Core) link(commit, path string) string {
	kind := "blob"
	if strings.HasSuffix(path, "/") {
		kind, path = "tree", strings.TrimSuffix(path, "/")
	}
	return c.url + "/" + kind + "/" + commit + "/" + path
}
