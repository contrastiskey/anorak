package factory

import (
	"io/fs"
	"os"
	"path/filepath"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

type sample struct {
	Status string `json:"status"`
	PR     int    `json:"pr"`
}

func TestSaveJSONOverwritesAndLeavesNoTempFile(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "state.json")

	require.NoError(t, saveJSON(path, sample{Status: "queued"}))
	require.NoError(t, saveJSON(path, sample{Status: "checked", PR: 7}))

	var got sample
	require.NoError(t, loadJSON(path, &got))
	assert.Equal(t, sample{Status: "checked", PR: 7}, got)

	entries, err := os.ReadDir(dir)
	require.NoError(t, err)
	require.Len(t, entries, 1)
	assert.Equal(t, "state.json", entries[0].Name())
}

func TestSaveJSONFailedRenameLeavesNoTempFile(t *testing.T) {
	dir := t.TempDir()
	// A non-empty directory where the file should go: the temp file is
	// written, then the rename over it fails.
	path := filepath.Join(dir, "state.json")
	require.NoError(t, os.MkdirAll(filepath.Join(path, "child"), 0o700))

	err := saveJSON(path, sample{Status: "queued"})
	require.Error(t, err)

	entries, err := os.ReadDir(dir)
	require.NoError(t, err)
	require.Len(t, entries, 1)
	assert.Equal(t, "state.json", entries[0].Name())
}

func TestLoadJSONMissingFileIsNotExist(t *testing.T) {
	var got sample
	err := loadJSON(filepath.Join(t.TempDir(), "missing.json"), &got)

	assert.ErrorIs(t, err, fs.ErrNotExist)
}

func TestLoadJSONBrokenFileIsNotNotExist(t *testing.T) {
	path := filepath.Join(t.TempDir(), "state.json")
	require.NoError(t, os.WriteFile(path, []byte("{half"), 0o600))

	var got sample
	err := loadJSON(path, &got)

	require.Error(t, err)
	assert.NotErrorIs(t, err, fs.ErrNotExist)
}
