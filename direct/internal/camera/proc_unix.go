//go:build unix

package camera

import (
	"context"
	"os/exec"
	"syscall"
)

// watched runs "$@" and kills it when the pipe on its stdin closes, which the kernel does when the
// sidecar ends in any way (SIGKILL and a crash included). The command itself reads /dev/null.
// Shell builtins only: it must work with any PATH.
const watched = `exec 3<&0
"$@" 3<&- </dev/null &
p=$!
( while read -r _ <&3; do :; done; kill -9 $p 2>/dev/null ) &
w=$!
wait $p
rc=$?
kill $w 2>/dev/null
exit $rc`

// encoderCommand is an encoder that cannot outlive the sidecar: it runs in a process group of its
// own under a small shell that holds a pipe from the sidecar. Stopping it (the context ends) kills
// the whole group; the sidecar dying closes the pipe and the shell kills the encoder.
func encoderCommand(ctx context.Context, name string, args ...string) *exec.Cmd {
	cmd := exec.CommandContext(ctx, "/bin/sh", append([]string{"-c", watched, "sh", name}, args...)...)
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	cmd.Cancel = func() error { return syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL) }
	_, _ = cmd.StdinPipe() // held open for the life of the sidecar; Wait closes it
	return cmd
}
