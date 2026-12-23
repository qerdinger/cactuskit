// Package cactuskit has optional helpers for Go functions on the Cactus platform.
//
// Functions are declared with a //cactus:function comment and need no library.
// This package only saves writing a type to choose the response status:
//
//	//cactus:function method=POST
//	func Create(ctx context.Context, in Order) (cactuskit.Result[Order], error) {
//		if in.Quantity < 1 {
//			return cactuskit.Result[Order]{}, cactuskit.Error(422, errors.New("no quantity"))
//		}
//		return cactuskit.WithStatus(201, in), nil
//	}
//
// The platform recognises any value or error with a StatusCode() int method, so
// types of your own work just as well.
package cactuskit

import (
	"encoding/json"
	"fmt"
	"net/http"
)

// Result is a value with a response status. Its JSON is that of the value.
type Result[T any] struct {
	Value  T
	status int
}

// WithStatus answers value with the given HTTP status.
func WithStatus[T any](status int, value T) Result[T] {
	return Result[T]{Value: value, status: valid(status)}
}

// StatusCode is 200 for a Result made without WithStatus.
func (r Result[T]) StatusCode() int {
	if r.status == 0 {
		return http.StatusOK
	}
	return r.status
}

// MarshalJSON implements json.Marshaler.
func (r Result[T]) MarshalJSON() ([]byte, error) { return json.Marshal(r.Value) }

type statusError struct {
	status int
	err    error
}

// Error answers a call with the given HTTP status and logs err. The caller only
// sees the message of err in debug mode. It returns nil when err is nil.
func Error(status int, err error) error {
	if err == nil {
		return nil
	}
	return &statusError{status: valid(status), err: err}
}

func (e *statusError) Error() string   { return e.err.Error() }
func (e *statusError) Unwrap() error   { return e.err }
func (e *statusError) StatusCode() int { return e.status }

func valid(status int) int {
	if status < 200 || status > 599 {
		panic(fmt.Sprintf("cactuskit: %d is not a response status", status))
	}
	return status
}
