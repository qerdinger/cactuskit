package cactuskit

import (
	"encoding/json"
	"errors"
	"fmt"
	"testing"
)

// statusCoder is what the platform's shim looks for.
type statusCoder interface{ StatusCode() int }

func TestResult(t *testing.T) {
	var out any = WithStatus(201, map[string]int{"id": 7})
	if out.(statusCoder).StatusCode() != 201 {
		t.Fatal("status")
	}
	if b, err := json.Marshal(out); err != nil || string(b) != `{"id":7}` {
		t.Fatalf("%s %v", b, err)
	}
	if (Result[int]{}).StatusCode() != 200 {
		t.Fatal("the zero Result is a 200")
	}
}

func TestError(t *testing.T) {
	cause := errors.New("no such order")
	err := fmt.Errorf("wrapped: %w", Error(404, cause))
	var coder statusCoder
	if !errors.As(err, &coder) || coder.StatusCode() != 404 || !errors.Is(err, cause) {
		t.Fatalf("%v", err)
	}
	if Error(404, nil) != nil {
		t.Fatal("no error stays no error")
	}
}

func TestInvalidStatus(t *testing.T) {
	defer func() {
		if recover() == nil {
			t.Fatal("99 must panic")
		}
	}()
	WithStatus(99, 0)
}
