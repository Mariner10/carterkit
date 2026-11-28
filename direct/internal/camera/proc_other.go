//go:build !unix

package camera

import (
	"context"
	"os/exec"
)

// encoderCommand without a watcher: the sidecar stops its encoders before it exits.
func encoderCommand(ctx context.Context, name string, args ...string) *exec.Cmd {
	return exec.CommandContext(ctx, name, args...)
}
