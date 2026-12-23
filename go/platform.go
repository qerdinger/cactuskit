package cactuskit

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"
)

// passKey is where the platform puts the pass of a call in its context. It is a
// plain string because the platform does not import this package.
const passKey = "cactus.pass"

// CallError is what Call and Request return when Cactus, or the function that was
// called, answers with an error.
type CallError struct {
	Status     int
	Code       string
	Message    string
	Invocation string
}

func (e *CallError) Error() string { return fmt.Sprintf("%d %s: %s", e.Status, e.Code, e.Message) }

var client = &http.Client{
	Transport:     &http.Transport{},                                                             // no proxy
	CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }, // following one could send the pass elsewhere
}

// Call calls a function and decodes its result into out, unless out is nil. The
// name is project/environment/function, or only function in the same project and
// environment. The calling function needs network=cactus:
//
//	//cactus:function network=cactus
//	func Report(ctx context.Context, in Text) (Counts, error) {
//		var out Counts
//		err := cactuskit.Call(ctx, "text-tools/prod/count", in, &out)
//		return out, err
//	}
//
// Pass on the context the function received: from it Cactus knows which function
// calls, and for which user.
func Call(ctx context.Context, name string, in, out any) error {
	parts := strings.Split(name, "/")
	switch len(parts) {
	case 1:
		parts = []string{"-", "-", parts[0]} // the caller's own project and environment
	case 5:
		parts = append([]string{parts[0], "preview"}, parts[1:]...)
	}
	if len(parts) != 3 && len(parts) != 6 {
		return fmt.Errorf("a function is named project/environment/function, not %q", name)
	}
	for i, p := range parts {
		if p == "" {
			return fmt.Errorf("a function is named project/environment/function, not %q", name)
		}
		parts[i] = url.PathEscape(p)
	}
	if in == nil {
		in = struct{}{}
	}
	return Request(ctx, http.MethodPost, "/call/"+strings.Join(parts, "/"), in, out)
}

// Request sends a request to the Cactus API, with in as JSON unless it is nil, and
// decodes the answer into out unless it is nil.
func Request(ctx context.Context, method, path string, in, out any) error {
	base := os.Getenv("CACTUS_API")
	if base == "" {
		return errors.New("this function cannot reach Cactus: declare it with network=cactus")
	}
	if !strings.HasPrefix(path, "/") { // it would change the host
		return fmt.Errorf("the path must start with /: %q", path)
	}
	var body io.Reader
	if in != nil {
		b, err := json.Marshal(in)
		if err != nil {
			return err
		}
		body = bytes.NewReader(b)
	}
	req, err := http.NewRequestWithContext(ctx, method, strings.TrimRight(base, "/")+path, body)
	if err != nil {
		return err
	}
	req.Header.Set("Accept", "application/json")
	if in != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	if pass, _ := ctx.Value(passKey).(string); pass != "" {
		req.Header.Set("X-Cactus-Token", pass)
	}
	res, err := client.Do(req)
	if err != nil {
		return err
	}
	defer res.Body.Close()
	b, err := io.ReadAll(res.Body)
	if err != nil {
		return err
	}
	if res.StatusCode < 200 || res.StatusCode > 299 {
		e := &CallError{Status: res.StatusCode, Code: "error", Message: "the request failed", Invocation: res.Header.Get("X-Cactus-Invocation-Id")}
		var answer struct {
			Error struct{ Code, Message string }
		}
		if json.Unmarshal(b, &answer) == nil && answer.Error.Message != "" {
			e.Code, e.Message = answer.Error.Code, answer.Error.Message
		}
		return e
	}
	if out == nil || len(b) == 0 {
		return nil
	}
	return json.Unmarshal(b, out)
}
