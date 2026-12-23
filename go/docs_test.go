package cactuskit

import (
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"testing"
)

// TestDocs compiles the Go examples of the documentation.
func TestDocs(t *testing.T) {
	here, err := filepath.Abs(".")
	if err != nil {
		t.Fatal(err)
	}
	fence := regexp.MustCompile("(?ms)^```go\n(.*?)^```")
	for _, name := range []string{"../docs/go.md", "README.md"} {
		text, err := os.ReadFile(name)
		if err != nil {
			t.Fatal(err)
		}
		blocks := fence.FindAllSubmatch(text, -1)
		if len(blocks) == 0 {
			t.Fatalf("%s has no examples", name)
		}
		for i, b := range blocks {
			dir := t.TempDir()
			mod := "module example.com/docs\n\ngo 1.23\n\nrequire github.com/qerdinger/cactuskit/go v0.0.0\n\nreplace github.com/qerdinger/cactuskit/go => " + here + "\n"
			if err := os.WriteFile(filepath.Join(dir, "go.mod"), []byte(mod), 0o600); err != nil {
				t.Fatal(err)
			}
			if err := os.WriteFile(filepath.Join(dir, "example.go"), b[1], 0o600); err != nil {
				t.Fatal(err)
			}
			cmd := exec.Command("go", "vet", "-mod=mod", ".")
			cmd.Dir, cmd.Env = dir, append(os.Environ(), "GOWORK=off")
			if out, err := cmd.CombinedOutput(); err != nil {
				t.Errorf("%s, example %d: %v\n%s", name, i+1, err, out)
			}
		}
	}
}
