package cactuskit

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestConnections(t *testing.T) {
	var asked string
	api := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, _ := io.ReadAll(r.Body)
		asked = r.Method + " " + r.URL.String() + " " + string(b)
		if r.Method != "GET" {
			w.WriteHeader(204)
			return
		}
		_, _ = io.WriteString(w, `{"connections":[{"id":"c1","function":"Chat"}]}`)
	}))
	defer api.Close()
	t.Setenv("CACTUS_API", api.URL)
	ctx := context.Background()
	got, err := Connections(ctx, "Chat")
	if err != nil || len(got) != 1 || got[0] != (Connection{"c1", "Chat"}) || asked != "GET /connections?function=Chat " {
		t.Errorf("%v %v %s", got, err, asked)
	}
	for want, message := range map[string]any{`{"text":"hi"}`: "hi", `{"text":"{\"a\":1}"}`: map[string]int{"a": 1}, `{"data":"AP8="}`: []byte{0, 255}} {
		if err := Send(ctx, "c1", message); err != nil || asked != "POST /connections/c1 "+want {
			t.Errorf("%v %s", err, asked)
		}
	}
	if err := Disconnect(ctx, "c1", 4001, "a b"); err != nil || asked != "DELETE /connections/c1?code=4001&reason=a+b " {
		t.Errorf("%v %s", err, asked)
	}
}

func TestSocketEvent(t *testing.T) {
	text := "hi"
	e := SocketEvent{Text: &text, Session: []byte(`{"Count":2}`)}
	var session struct{ Count int }
	if err := e.Remember(&session); err != nil || session.Count != 2 || e.String() != "hi" {
		t.Errorf("%v %+v", err, session)
	}
	if err := (SocketEvent{}).Remember(&session); err != nil || session.Count != 2 {
		t.Errorf("without a session nothing changes: %v %+v", err, session)
	}
}
