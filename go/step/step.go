// Package step has the steps of a workflow that is written as a function.
//
//	//cactus:function workflow=true
//	//cactus:http POST /orders
//	func Order(ctx context.Context, in Input) (string, error) {
//		var payment Payment
//		if err := step.Call(ctx, "Charge", in, &payment, step.Retries(3)); err != nil {
//			return "", err
//		}
//		if err := step.WaitFor(ctx, "approval", nil, step.Timeout(72*time.Hour)); err != nil {
//			return "", err
//		}
//		if err := step.Call(ctx, "Ship", in, nil); err != nil {
//			return "", step.Call(ctx, "Refund", payment, nil)
//		}
//		return payment.ID, nil
//	}
//
// The function stops at a step whose result is not there yet, and its instance is free.
// Later it runs again from the top, and gets the results so far right away. So it must ask
// for the same steps every time: put anything random, the time, and everything with an
// effect into functions that it calls.
//
// To stop, a step ends its goroutine like runtime.Goexit: deferred calls still run, and
// recover does not see it. Several steps run at the same time with Start; get their
// results in the function's own goroutine.
//
// What can only be a mistake in the code, such as an event without a name, panics.
package step

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"regexp"
	"runtime"
	"runtime/debug"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"
)

// Error says that a step finally failed. Code says how, such as handler_error or
// wait_timeout.
type Error struct {
	Step, Code, Message string
}

func (e *Error) Error() string {
	if e.Message == "" {
		return "step " + e.Step + ": " + e.Code
	}
	return "step " + e.Step + ": " + e.Message
}

// Option changes one step.
type Option func(*asked)

// Name is that of the step. By default it is the name of the function or event, with a
// number when it comes again.
func Name(name string) Option { return func(a *asked) { a.Name = name } }

// Retries is how often to call the function again after an error, by default what the
// function says itself.
func Retries(n int) Option {
	if n < 0 {
		panic("step: retries is how often to try again, 0 or more")
	}
	return func(a *asked) { a.Retries = &n }
}

// Timeout is how long to wait for an event. Without it the workflow's own limit counts.
func Timeout(d time.Duration) Option {
	checkDuration(d)
	return func(a *asked) { a.Timeout = d.Seconds() }
}

// Call calls a function of the project by its name, and decodes its result into out unless
// that is nil. An *Error says that it finally failed.
func Call(ctx context.Context, function string, in, out any, options ...Option) error {
	return Start(ctx, function, in, options...).Result(out)
}

// Start is like Call, without waiting: several can run at the same time. The workflow ends
// after all of them.
func Start(ctx context.Context, function string, in any, options ...Option) *Pending {
	if function == "" {
		panic("step: a step calls a function by its name")
	}
	if in == nil {
		in = struct{}{}
	}
	input, err := json.Marshal(in)
	if err != nil {
		panic(fmt.Sprintf("step: the input of %s: %v", function, err))
	}
	return current(ctx).ask(asked{Kind: "call", Target: function, Input: input}, options)
}

var eventName = regexp.MustCompile(`^[A-Za-z0-9_.-]{1,64}$`)

// WaitFor waits for an event that someone sends to this Run, and decodes its data into out
// unless that is nil. After Timeout it returns an *Error with the code wait_timeout.
func WaitFor(ctx context.Context, event string, out any, options ...Option) error {
	if !eventName.MatchString(event) {
		panic("step: the name of an event has letters, digits, _, - and ., 64 at most")
	}
	return current(ctx).ask(asked{Kind: "wait", Target: event}, options).Result(out)
}

// Sleep waits without an instance.
func Sleep(ctx context.Context, d time.Duration, options ...Option) {
	checkDuration(d)
	if err := current(ctx).ask(asked{Kind: "sleep", Timeout: d.Seconds()}, options).Result(nil); err != nil {
		panic(err) // nothing makes a sleep fail
	}
}

func checkDuration(d time.Duration) {
	if d <= 0 || d > 10*366*24*time.Hour {
		panic(fmt.Sprintf("step: %s is not a time to wait: more than nothing, and at most ten years", d))
	}
}

// Pending is a step that has begun.
type Pending struct {
	flow *flow
	name string
}

// Result decodes the result of the step into out, unless that is nil. An *Error says that
// the step finally failed.
func (p *Pending) Result(out any) error {
	s := p.flow.result(p.name)
	if s.State != "succeeded" {
		return s.failure()
	}
	if out == nil || len(s.Result) == 0 {
		return nil
	}
	if err := json.Unmarshal(s.Result, out); err != nil {
		return fmt.Errorf("the result of step %s: %w", p.name, err)
	}
	return nil
}

// asked is a step as the platform hears about it.
type asked struct {
	Name    string          `json:"name"`
	Kind    string          `json:"kind"`
	Target  string          `json:"target"`
	Input   json.RawMessage `json:"input,omitempty"`
	Retries *int            `json:"retries,omitempty"`
	Timeout float64         `json:"timeout,omitempty"` // in seconds
}

// known is what became of a step.
type known struct {
	Name   string          `json:"name"`
	Kind   string          `json:"kind"`
	Target string          `json:"target"`
	State  string          `json:"state"`
	Result json.RawMessage `json:"result"`
	Error  struct {
		Code    string `json:"code"`
		Message string `json:"message"`
	} `json:"error"`
}

func (k known) running() bool { return k.State == "" || k.State == "running" }

func (k known) failure() *Error {
	code := k.Error.Code
	if code == "" {
		code = k.State
	}
	return &Error{Step: k.Name, Code: code, Message: k.Error.Message}
}

// flow is one run of the function: what it got before, and what it asks for now.
type flow struct {
	mu      sync.Mutex
	history map[string]known
	order   []string // of the history
	asked   []string
	seen    map[string]bool
	fresh   []asked
	// stopped says that the function needs a result which is not there, broken that it
	// took another way than before. The flags count, and not how the function ended.
	stopped bool
	broken  string
	stop    chan struct{} // closed with stopped
}

type flowKey struct{}

func current(ctx context.Context) *flow {
	f, _ := ctx.Value(flowKey{}).(*flow)
	if f == nil {
		panic("step: steps are for a function with workflow=true, while the platform runs it; pass on the context that the function received")
	}
	return f
}

// halt ends the goroutine. The caller holds the lock.
func (f *flow) halt() {
	if !f.stopped {
		f.stopped = true
		close(f.stop)
	}
	f.mu.Unlock()
	runtime.Goexit()
}

var notWord = regexp.MustCompile(`[^A-Za-z0-9_]`)

func (f *flow) ask(a asked, options []Option) *Pending {
	for _, o := range options {
		o(&a)
	}
	f.mu.Lock()
	if f.stopped { // such as in a deferred call
		f.halt()
	}
	base := a.Name
	if base == "" {
		base = notWord.ReplaceAllString(a.Target, "_")
	}
	if base == "" {
		base = a.Kind
	}
	a.Name = base
	for n := 2; slices.Contains(f.asked, a.Name); n++ {
		a.Name = base + "_" + strconv.Itoa(n)
	}
	f.asked = append(f.asked, a.Name)
	if before, ok := f.history[a.Name]; !ok {
		f.fresh = append(f.fresh, a)
	} else if before.Kind != a.Kind || before.Target != a.Target {
		f.broken = fmt.Sprintf("step %s was %s, and is %s now", a.Name,
			strings.TrimSpace(before.Kind+" "+before.Target), strings.TrimSpace(a.Kind+" "+a.Target))
		f.halt()
	}
	f.mu.Unlock()
	return &Pending{flow: f, name: a.Name}
}

// result returns a step that has ended.
func (f *flow) result(name string) known {
	f.mu.Lock()
	s := f.history[name]
	if f.stopped || s.running() {
		f.halt()
	}
	f.seen[name] = true
	f.mu.Unlock()
	return s
}

// Outcome is how one run of the function ended.
type Outcome struct {
	// Suspended says that it stopped at a step. Steps are the new ones, as JSON.
	Suspended bool
	Steps     json.RawMessage
	// Final is the failure of the whole workflow, which trying again would not change.
	Final *Error
	// Result and Err are what the function returned otherwise.
	Result any
	Err    error
}

// patience is how long goroutines may take to end once the function has stopped. One that
// waits for another, which a step ended, never does.
const patience = time.Second

// Replay is for the program that the platform makes for a function, and not for functions.
// It runs the function once with the steps so far, as JSON.
func Replay(ctx context.Context, steps json.RawMessage, function func(context.Context) (any, error)) Outcome {
	f := &flow{history: map[string]known{}, seen: map[string]bool{}, fresh: []asked{}, stop: make(chan struct{})}
	var before []known
	if len(steps) > 0 {
		if err := json.Unmarshal(steps, &before); err != nil {
			return Outcome{Err: fmt.Errorf("the steps so far: %w", err)}
		}
	}
	for _, s := range before {
		f.history[s.Name] = s
		f.order = append(f.order, s.Name)
	}

	var out Outcome
	var panicked any
	done := make(chan struct{})
	go func() {
		defer close(done)
		returned := false
		var result any
		var err error
		defer func() {
			switch p := recover(); {
			case p != nil:
				fmt.Fprintf(os.Stderr, "panic: %v\n%s", p, debug.Stack())
				panicked = p
			case returned:
				out.Result, out.Err = result, err
			default:
				out.Err = errors.New("the function ended its goroutine")
			}
		}()
		result, err = function(context.WithValue(ctx, flowKey{}, f))
		returned = true
	}()
	select {
	case <-done:
	case <-f.stop:
		select {
		case <-done:
		case <-time.After(patience):
		}
	}

	f.mu.Lock()
	defer f.mu.Unlock()
	if !f.stopped { // so the goroutine has ended
		if panicked != nil {
			panic(panicked)
		}
		if out.Err != nil {
			var e *Error
			if errors.As(out.Err, &e) {
				return Outcome{Final: &Error{Step: e.Step, Code: e.Code, Message: out.Err.Error()}}
			}
			return out
		}
	}
	// What the function asks for from now on is not in this answer.
	defer func() {
		if !f.stopped {
			f.stopped = true
			close(f.stop)
		}
	}()
	if f.broken == "" {
		for _, name := range f.order {
			if !slices.Contains(f.asked, name) {
				f.broken = "it asked for step " + name + " before, and not this time"
				break
			}
		}
	}
	if f.broken != "" {
		return Outcome{Final: &Error{Code: "replay_mismatch", Message: "the workflow took another way than before: " + f.broken +
			". It must ask for the same steps every time it runs"}}
	}
	suspended := f.stopped
	for _, name := range f.asked {
		if suspended {
			break
		}
		s := f.history[name]
		switch {
		case s.running():
			suspended = true // the workflow ends after all of its steps
		case s.State != "succeeded" && !f.seen[name]:
			e := s.failure() // nobody looked at it: the end of the workflow does
			return Outcome{Final: &Error{Step: e.Step, Code: e.Code, Message: e.Error()}}
		}
	}
	if suspended {
		b, err := json.Marshal(f.fresh)
		return Outcome{Suspended: err == nil, Steps: b, Err: err}
	}
	return out
}
