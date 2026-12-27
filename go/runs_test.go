package cactuskit

import (
	"context"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestCurrentRun(t *testing.T) {
	if _, ok := CurrentRun(context.Background()); ok {
		t.Error("a request has no Run")
	}
	ctx := context.WithValue(context.Background(), any(runKey), json.RawMessage(`{"id":"r1","attempt":2,"scheduled_at":"2026-06-01T03:00:00Z"}`))
	run, ok := CurrentRun(ctx)
	if !ok || run.ID != "r1" || run.Attempt != 2 || run.ScheduledAt.Year() != 2026 {
		t.Errorf("%+v", run)
	}
}

func TestEnqueueAndSendEvent(t *testing.T) {
	var got string
	api := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, _ := io.ReadAll(r.Body)
		got = r.Method + " " + r.URL.EscapedPath() + " " + string(b)
		_, _ = io.WriteString(w, `{"id":"r1"}`)
	}))
	defer api.Close()
	t.Setenv("CACTUS_API", api.URL)
	ctx := context.Background()
	if id, err := Enqueue(ctx, "mail", map[string]string{"to": "ada"}, 90*time.Second); err != nil || id != "r1" || got != `POST /runs {"delay":90,"input":{"to":"ada"},"queue":"mail"}` {
		t.Errorf("%s %v %s", id, err, got)
	}
	if err := SendEvent(ctx, "r/1", "approval", nil); err != nil || got != `POST /runs/r%2F1/events/approval null` {
		t.Errorf("%v %s", err, got)
	}
}
