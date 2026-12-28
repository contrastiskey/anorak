package main

import (
	"os/exec"
	"strings"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestVersionFlag(t *testing.T) {
	tests := []struct {
		name    string
		ldflags string
		want    string
	}{
		{name: "default", want: "dev"},
		{name: "set at build time", ldflags: "-X main._version=0.18.0", want: "0.18.0"},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			// go test runs in this package's directory, so "." is the program.
			out, err := exec.Command("go", "run", "-ldflags", tt.ldflags, ".", "--version").Output()
			require.NoError(t, err)

			assert.Equal(t, tt.want, strings.TrimSpace(string(out)))
		})
	}
}
