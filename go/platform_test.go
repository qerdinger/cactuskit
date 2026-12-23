package cactuskit

import (
	"context"
	"errors"
	"io"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestCall(t *testing.T) {
	var path, pass, body string
	elsewhere := httptest.NewServer(http.HandlerFunc(func(_ http.ResponseWriter, r *http.Request) { t.Error("the pass went elsewhere") }))
	defer elsewhere.Close()
	api := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		b, _ := io.ReadAll(r.Body)
		path, pass, body = r.URL.EscapedPath(), r.Header.Get("X-Cactus-Token"), string(b)
		switch r.URL.Path {
		case "/call/shop/prod/broken":
			w.Header().Set("X-Cactus-Invocation-Id", "7")
			w.WriteHeader(404)
			_, _ = io.WriteString(w, `{"error":{"code":"route_not_found","message":"no such route"}}`)
		case "/away":
			http.Redirect(w, r, elsewhere.URL, http.StatusFound)
		default:
			_, _ = io.WriteString(w, `{"n":3}`)
		}
	}))
	defer api.Close()
	ctx := context.WithValue(context.Background(), any(passKey), "cactp_x")

	if err := Call(ctx, "count", nil, nil); err == nil {
		t.Error("without network=cactus there is no address")
	}
	t.Setenv("CACTUS_API", api.URL+"/")
	for name, want := range map[string]string{
		"my shop/prod/Orders.create": "/call/my%20shop/prod/Orders.create",
		"count":                      "/call/-/-/count",
		"shop/acme/shop/12/count":    "/call/shop/preview/acme/shop/12/count",
	} {
		var out struct{ N int }
		if err := Call(ctx, name, map[string]string{"a": "b"}, &out); err != nil || out.N != 3 || path != want || pass != "cactp_x" || body != `{"a":"b"}` {
			t.Errorf("%s: %v %+v %s %s %s", name, err, out, path, pass, body)
		}
	}
	var failed *CallError
	if err := Call(ctx, "shop/prod/broken", nil, nil); !errors.As(err, &failed) || failed.Status != 404 || failed.Code != "route_not_found" || failed.Invocation != "7" {
		t.Errorf("%v", err)
	}
	if err := Request(ctx, "GET", "/away", nil, nil); !errors.As(err, &failed) || failed.Status != 302 {
		t.Errorf("a redirect is not followed: %v", err)
	}
	for _, name := range []string{"", "a/b", "a//b", "a/b/c/d"} {
		if Call(ctx, name, nil, nil) == nil {
			t.Errorf("%q is no name", name)
		}
	}
	if Request(ctx, "GET", "@elsewhere", nil, nil) == nil {
		t.Error("a path must not change the host")
	}
}
