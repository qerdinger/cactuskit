package cactuskit

import (
	"context"
	"encoding/json"
	"net/http"
	"net/url"
	"time"
)

// runKey is where the platform puts what a Run is about in the context of a call, as
// JSON. Like passKey it is a plain string.
const runKey = "cactus.run"

// Run is what a function works for when nobody waits for it: a schedule or a queue
// started it, a workflow, or another function whose result it gets.
type Run struct {
	// ID stays the same when a Run is tried again: record it to not do something twice.
	ID string `json:"id"`
	// Attempt is 1 the first time.
	Attempt int `json:"attempt"`
	// Queue is empty unless the input was in one.
	Queue string `json:"queue"`
	// ScheduledAt is when a schedule was due, zero without one.
	ScheduledAt time.Time `json:"scheduled_at"`
}

// CurrentRun returns the Run that the function works for. It is false when a request
// started the function.
func CurrentRun(ctx context.Context) (Run, bool) {
	about, _ := ctx.Value(runKey).(json.RawMessage)
	run := Run{Attempt: 1}
	if len(about) == 0 || json.Unmarshal(about, &run) != nil || run.ID == "" {
		return Run{}, false
	}
	return run, true
}

// Enqueue puts work in a queue of the caller's own project and environment, and returns
// the id of the Run. It begins after the delay, which may be 0. The function behind the
// queue acts for the function that calls this, not for its user. The caller needs
// network=cactus.
func Enqueue(ctx context.Context, queue string, in any, delay time.Duration) (string, error) {
	if in == nil {
		in = struct{}{}
	}
	var out struct{ ID string }
	err := Request(ctx, http.MethodPost, "/runs", map[string]any{"queue": queue, "input": in, "delay": delay.Seconds()}, &out)
	return out.ID, err
}

// SendEvent sends an event to the Run of a workflow of the caller's own project and
// environment. The step that waits for it, now or later, gets data as its result. The
// caller needs network=cactus.
func SendEvent(ctx context.Context, run, event string, data any) error {
	b, err := json.Marshal(data)
	if err != nil {
		return err
	}
	return Request(ctx, http.MethodPost, "/runs/"+url.PathEscape(run)+"/events/"+url.PathEscape(event), json.RawMessage(b), nil)
}
