//go:build unix

package camera

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"syscall"
	"testing"
	"time"
)

// TestMain doubles as the "sidecar" of the test below: started with CAMERA_ORPHAN_HELPER set, it
// starts an encoder-like child the way the camera does, prints the child's pid and waits to be killed.
func TestMain(m *testing.M) {
	if os.Getenv("CAMERA_ORPHAN_HELPER") == "1" {
		cmd := encoderCommand(context.Background(), "sleep", "600")
		if err := cmd.Start(); err != nil {
			fmt.Println("error", err)
			os.Exit(2)
		}
		fmt.Println(cmd.Process.Pid)
		time.Sleep(10 * time.Minute)
		os.Exit(0)
	}
	os.Exit(m.Run())
}

func alive(pid int) bool { return syscall.Kill(pid, 0) == nil }

// A sidecar that is killed outright (SIGKILL, a crash) must not leave its encoder running: on a
// Mac hub ffmpeg stayed behind, encoding for nobody, each time the sidecar was killed.
func TestEncoderDiesWithAKilledSidecar(t *testing.T) {
	helper := exec.Command(os.Args[0], "-test.run", "^$")
	helper.Env = append(os.Environ(), "CAMERA_ORPHAN_HELPER=1")
	out, err := helper.StdoutPipe()
	if err != nil {
		t.Fatal(err)
	}
	if err := helper.Start(); err != nil {
		t.Fatal(err)
	}
	buf := make([]byte, 32)
	n, _ := out.Read(buf)
	child, err := strconv.Atoi(strings.TrimSpace(string(buf[:n])))
	if err != nil || child <= 0 {
		t.Fatalf("helper said %q", buf[:n])
	}
	time.Sleep(300 * time.Millisecond)
	if !alive(child) {
		t.Fatal("the encoder did not start")
	}
	// every process of the encoder's group (the encoder itself and what watches over it)
	group := func() string {
		b, _ := exec.Command("pgrep", "-g", strconv.Itoa(child), "-l").Output()
		return strings.TrimSpace(string(b))
	}
	if !strings.Contains(group(), "sleep") {
		t.Fatalf("no encoder in group %d: %q", child, group())
	}
	_ = helper.Process.Kill()
	_ = helper.Wait()
	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		if group() == "" {
			return
		}
		time.Sleep(100 * time.Millisecond)
	}
	left := group()
	_ = syscall.Kill(-child, syscall.SIGKILL)
	t.Fatalf("still running after the sidecar was killed: %q", left)
}

// Stopping an encoder (its context ends) takes everything it started with it.
func TestStoppingAnEncoderLeavesNothingBehind(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cmd := encoderCommand(ctx, "sleep", "600")
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	pid := cmd.Process.Pid
	time.Sleep(300 * time.Millisecond)
	cancel()
	_ = cmd.Wait()
	deadline := time.Now().Add(3 * time.Second)
	for time.Now().Before(deadline) {
		b, _ := exec.Command("pgrep", "-g", strconv.Itoa(pid)).Output()
		if strings.TrimSpace(string(b)) == "" {
			return
		}
		time.Sleep(100 * time.Millisecond)
	}
	_ = syscall.Kill(-pid, syscall.SIGKILL)
	t.Fatal("processes left in the encoder's group after it was stopped")
}
