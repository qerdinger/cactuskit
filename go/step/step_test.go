package step

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"reflect"
	"strings"
	"testing"
	"time"
)

type object = map[string]any

// functions are those of contract/replays, in the language's own way.
var functions = map[string]func(context.Context) (any, error){
	"order": func(ctx context.Context) (any, error) {
		var p struct{ ID string }
		if err := Call(ctx, "charge", object{"id": "o1"}, &p, Retries(3)); err != nil {
			return nil, err
		}
		if err := WaitFor(ctx, "approval", nil, Timeout(72*time.Hour)); err != nil {
			return nil, err
		}
		var e *Error
		if err := Call(ctx, "ship", object{"payment": p.ID}, nil); errors.As(err, &e) {
			err = Call(ctx, "refund", object{"why": e.Code}, nil)
			return p.ID, err
		}
		return p.ID, nil
	},
	"together": func(ctx context.Context) (any, error) {
		a, b := Start(ctx, "resize", object{"n": 1}), Start(ctx, "resize", object{"n": 2})
		Sleep(ctx, time.Hour)
		out := make([]int, 2)
		return out, errors.Join(a.Result(&out[0]), b.Result(&out[1]))
	},
	"forgotten": func(ctx context.Context) (any, error) {
		Start(ctx, "audit", nil)
		return "ok", nil
	},
	"stubborn": func(ctx context.Context) (out any, _ error) {
		defer func() {
			_ = recover()
			out = "done"
		}()
		_ = Call(ctx, "a", nil, nil)
		return nil, nil
	},
	"changed": func(ctx context.Context) (any, error) { return "done", Call(ctx, "b", nil, nil) },
}

// round answers as the platform's shim does.
func round(t *testing.T, fn func(context.Context) (any, error), steps string) object {
	t.Helper()
	o := Replay(context.Background(), json.RawMessage(steps), fn)
	out := object{"status": 200, "payload": o.Result}
	switch {
	case o.Err != nil:
		t.Fatal(o.Err)
	case o.Suspended:
		out["suspended"], out["steps"] = true, o.Steps
	case o.Final != nil:
		out = object{"status": 500, "final": true, "error": object{"code": o.Final.Code, "message": o.Final.Message}}
	}
	return plain(t, out).(object)
}

func plain(t *testing.T, v any) (out any) {
	t.Helper()
	b, err := json.Marshal(v)
	if err == nil {
		err = json.Unmarshal(b, &out)
	}
	if err != nil {
		t.Fatal(err)
	}
	return out
}

func TestContract(t *testing.T) {
	raw, err := os.ReadFile("../../contract/replays/cases.json")
	if err != nil {
		t.Fatal(err)
	}
	var cases []struct {
		Name   string
		Rounds []struct {
			Steps json.RawMessage
			Reply object
		}
	}
	if err := json.Unmarshal(raw, &cases); err != nil {
		t.Fatal(err)
	}
	for _, c := range cases {
		fn := functions[c.Name]
		if fn == nil {
			t.Fatalf("no function for %s", c.Name)
		}
		for i, r := range c.Rounds {
			got := round(t, fn, string(r.Steps))
			if e, _ := r.Reply["error"].(object); e["code"] == "replay_mismatch" {
				delete(got["error"].(object), "message")
			}
			for k, want := range r.Reply {
				if !reflect.DeepEqual(got[k], want) {
					t.Errorf("%s, round %d: %s is %v, want %v", c.Name, i, k, got[k], want)
				}
			}
		}
	}
}

const a = `{"name":"a","kind":"call","target":"a","state":"succeeded","result":{"n":1}}`

func names(t *testing.T, reply object) string {
	t.Helper()
	var out []string
	steps, _ := reply["steps"].([]any)
	for _, s := range steps {
		out = append(out, s.(object)["name"].(string)+"="+s.(object)["target"].(string))
	}
	return strings.Join(out, " ")
}

func TestNothingGoesOnAfterAStop(t *testing.T) {
	cleans := func(ctx context.Context) (any, error) {
		defer func() { _ = Call(ctx, "z", nil, nil) }()
		return nil, Call(ctx, "a", nil, nil)
	}
	if got := names(t, round(t, cleans, `[]`)); got != "a=a" {
		t.Errorf("first: %s", got)
	}
	if got := names(t, round(t, cleans, `[`+a+`]`)); got != "z=z" {
		t.Errorf("then: %s", got)
	}
	// A step ended the goroutine that this one waits for.
	stuck := func(ctx context.Context) (any, error) {
		done := make(chan error)
		go func() { done <- Call(ctx, "a", nil, nil) }()
		return "ok", <-done
	}
	if got := names(t, round(t, stuck, `[]`)); got != "a=a" {
		t.Errorf("stuck: %s", got)
	}
	if got := round(t, stuck, `[`+a+`]`); got["payload"] != "ok" {
		t.Errorf("stuck: %v", got)
	}
}

func TestOtherErrorsAreNotFinal(t *testing.T) {
	other := errors.New("x")
	broken := func(ctx context.Context) (any, error) {
		if err := Call(ctx, "a", nil, nil); err != nil {
			return nil, err
		}
		return nil, other
	}
	if o := Replay(context.Background(), json.RawMessage(`[`+a+`]`), broken); o.Err != other || o.Final != nil {
		t.Errorf("%+v", o)
	}
	wrapped := func(ctx context.Context) (any, error) { return nil, fmt.Errorf("no: %w", Call(ctx, "a", nil, nil)) }
	if o := Replay(context.Background(), json.RawMessage(`[{"name":"a","kind":"call","target":"a","state":"failed","error":{"code":"x"}}]`), wrapped); o.Final == nil || o.Final.Code != "x" || o.Final.Message != "no: step a: x" {
		t.Errorf("%+v", o)
	}
	defer func() {
		if recover() != "boom" {
			t.Error("a panic goes on in the goroutine of the platform")
		}
	}()
	Replay(context.Background(), nil, func(context.Context) (any, error) { panic("boom") })
}

func TestNames(t *testing.T) {
	got := round(t, func(ctx context.Context) (any, error) {
		Start(ctx, "Shop.Charge", nil)
		Start(ctx, "Fn", nil, Name("mine"))
		Start(ctx, "Fn", nil)
		return nil, nil
	}, `[]`)
	if n := names(t, got); n != "Shop_Charge=Shop.Charge mine=Fn Fn=Fn" {
		t.Error(n)
	}
}

func TestMistakesPanic(t *testing.T) {
	inside := func(f func(ctx context.Context)) func() {
		return func() {
			Replay(context.Background(), nil, func(ctx context.Context) (any, error) { f(ctx); return nil, nil })
		}
	}
	for name, f := range map[string]func(){
		"outside of a workflow": func() { _ = Call(context.Background(), "a", nil, nil) },
		"without a name":        inside(func(ctx context.Context) { Start(ctx, "", nil) }),
		"no JSON":               inside(func(ctx context.Context) { Start(ctx, "a", make(chan int)) }),
		"retries":               inside(func(ctx context.Context) { Start(ctx, "a", nil, Retries(-1)) }),
		"an event":              inside(func(ctx context.Context) { _ = WaitFor(ctx, "a b", nil) }),
		"a duration":            inside(func(ctx context.Context) { Sleep(ctx, 0) }),
	} {
		func() {
			defer func() {
				if p := fmt.Sprint(recover()); !strings.HasPrefix(p, "step: ") {
					t.Errorf("%s: %v", name, p)
				}
			}()
			f()
		}()
	}
}
