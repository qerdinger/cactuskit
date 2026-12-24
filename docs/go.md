# Go on Cactus

Same outline for every runtime: [Python](python.md) · [Node.js](node.md) · [Go](go.md)

## 1. Quick start

`go.mod` with a module path, and `greet/greet.go`:

```go
package greet

import "context"

type Input struct {
	Name string `json:"name,omitempty"`
}

//cactus:function
func Hello(ctx context.Context, in Input) (map[string]string, error) {
	return map[string]string{"hello": in.Name}, nil
}
```

```sh
cactus deploy . --name my-project
cactus invoke prod "Hello?name=ada"      # {"hello":"ada"}
```

## 2. Declaring functions

A function is an exported function with a `//cactus:function` comment, in any package but `main`. It
is served below its name: `/Hello`. Options follow on the same line:

```go
package shop

import "context"

type Item struct {
	ID string `json:"id"`
}

//cactus:function method=GET path=/{id} memory=128Mi cpu=500m timeout=5s max_concurrency=10 warm=1 network=full
func Get(ctx context.Context, in Item) (Item, error) { return in, nil }
```

| Option | Meaning | Default |
|---|---|---|
| `method`, `path` | the HTTP route | `GET`, `/` |
| `memory`, `cpu`, `timeout`, `max_concurrency` | limits | platform limits, 30s |
| `warm` | instances kept alive per environment, 16 at most | `0` |
| `cache`, `vary` | how long a reply to `GET` is kept (`5m`), and the request headers it depends on, with commas | none |
| `websocket`, `stateful` | serves a [WebSocket](#websockets); `stateful=true` gives each connection an instance | off |
| `network` | `isolated`, `cactus` to call other functions and Cactus, or `full` for the internet as well | `isolated` |
| `visibility` | who may call it: `public`, `project`, `private`, a pattern such as `shop/prod/*`, or a list | `public` |
| `scopes` | what it may do on Cactus, such as `cactus.v1.project.list@*` | none |
| `id`, `renamed_from` | keep a function's history through a rename | |

## 3. Inputs

The second parameter is decoded from the JSON body, or from the query string without a body. A path
parameter wins over a field of the same name. Input that does not fit is a 400. A function without
input takes only the context.

## 4. Outputs, status codes and errors

The first result is sent as JSON with status 200. The optional
[cactuskit package](../go/README.md) chooses another:

```go
package shop

import (
	"context"
	"errors"

	cactuskit "github.com/qerdinger/cactuskit/go"
)

type NewItem struct {
	Name string `json:"name"`
}

//cactus:function method=POST
func Create(ctx context.Context, in NewItem) (cactuskit.Result[NewItem], error) {
	if in.Name == "" {
		return cactuskit.Result[NewItem]{}, cactuskit.Error(422, errors.New("a name is required"))
	}
	return cactuskit.WithStatus(201, in), nil
}
```

Any value or error with a `StatusCode() int` method does the same. Another error is a 500 with a
generic message; the details go to the logs. So does a panic.

## 5. Raw HTTP

A function with the signature of an `http.HandlerFunc` receives the request. It serves every method
and path below its name, so a whole router fits:

```go
package web

import (
	"fmt"
	"net/http"
)

var mux = routes()

func routes() http.Handler {
	m := http.NewServeMux()
	m.HandleFunc("GET /items/{id}", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprintln(w, r.PathValue("id"))
	})
	return requireKey(m)
}

func requireKey(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("X-Api-Key") == "" {
			http.Error(w, "unauthorized", http.StatusUnauthorized)
			return
		}
		next.ServeHTTP(w, r)
	})
}

//cactus:function
func Web(w http.ResponseWriter, r *http.Request) { mux.ServeHTTP(w, r) }
```

Middlewares are those of `net/http`, as above. Functions with decoded input have none yet. Responses
are not streamed and hold 6 MiB at most, and `Set-Cookie` is not forwarded.

## 6. Logs and debug

Everything written to standard output or error is a log line of its call:
`cactus logs --function Hello`. Outside production, `cactus invoke --debug` shows the error.

## 7. Dependencies and versions

Dependencies come from `go.mod`, and are downloaded while the image is built. The `go` line chooses
the Go version. Functions are static binaries built with `CGO_ENABLED=0`. See
[versions](versions.md).

## 8. Environment variables and secrets

They are ordinary variables, read with `os.Getenv` and declared per environment in `cactus.yaml`:

```yaml
env:
  prod:
    GREETING: hello
    API_KEY: { secret: true }
```

`cactus env set API_KEY --env prod` stores the secret, read from standard input. A deploy fails while
one is missing. A changed secret reaches new instances within about a minute.

## 9. Cold starts, `warm` and concurrency

The first call starts an instance; it then stays for five minutes. Package variables and `init` run
once per instance, not per call. `warm=N` keeps N instances ready.

An instance serves one call at a time, so ten calls at once need ten instances. The context ends with
the call: goroutines left running after it are not supported.

## 10. Testing locally

They are ordinary functions: call them from a `_test.go` file. Use `net/http/httptest` for raw ones.

## 11. Limits and error codes

`auth`, controllers, middlewares for decoded input and several routes on one function are not
available in Go yet. `isolation` is accepted and has no effect yet.

| Code | Problem | Fix |
|---|---|---|
| `GO001` | syntax error | fix the line given |
| `GO002` | the function is in package `main` | move it to another package |
| `GO003` | it is in an `internal` package the build cannot import | move it |
| `GO004` | it is a method | declare a function that calls it |
| `GO005` | it is not exported | capitalise its name |
| `GO006` | it is generic | declare one function per type |
| `GO007` | unsupported signature | see sections 3 and 5 |
| `GO008` | two functions have the same name, ignoring case | rename one |
| `GO009` | unknown or invalid option | check the table above |

## Sending events and other streams

A raw handler that flushes is sent in parts, as with any Go server. Browsers read an event stream
(Server-Sent Events) with `EventSource`.

```go
package app

import (
	"fmt"
	"net/http"
	"time"
)

//cactus:function timeout=15m
func Progress(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "text/event-stream")
	for percent := 0; percent <= 100; percent += 10 {
		fmt.Fprintf(w, "event: progress\ndata: {\"percent\":%d}\n\n", percent)
		w.(http.Flusher).Flush()
		time.Sleep(time.Second)
	}
}
```

The function's `timeout` limits the whole stream, so set one that is long enough. An open stream holds an
instance, and a function has 20 of them at most per environment by default (`stream.max_open`). When
the client leaves, the instance is stopped. With `cache`, a reply is never sent in parts.

## WebSockets

With `websocket=true`, connect, every message and disconnect are calls of the function. The `Message` it
returns is sent to the client: a string or `[]byte` as it is, other values as JSON, nothing for `nil`.
`Session` replaces what the connection remembers, until the client leaves.

```go
package app

import (
	"context"
	"errors"
	"net/http"

	cactuskit "github.com/qerdinger/cactuskit/go"
)

type member struct{ Name string }

//cactus:function websocket=true path=/{room} network=cactus
func Chat(ctx context.Context, event cactuskit.SocketEvent) (cactuskit.SocketReply, error) {
	var reply cactuskit.SocketReply
	var me member
	if err := event.Remember(&me); err != nil {
		return reply, err
	}
	switch event.Type {
	case "connect":
		me.Name = event.Query["name"]
		if me.Name == "" {
			return reply, cactuskit.Error(http.StatusBadRequest, errors.New("who are you?")) // refuses the client
		}
		reply.Session = me
	case "message":
		line := me.Name + ": " + event.String()
		others, err := cactuskit.Connections(ctx, "Chat")
		if err != nil {
			return reply, err
		}
		for _, c := range others {
			if c.ID != event.Connection {
				_ = cactuskit.Send(ctx, c.ID, line) // that client may have left
			}
		}
		reply.Message = line
	}
	return reply, nil
}
```

Between two messages no instance is held, so an idle client costs no container. Calls of one
connection never overlap. The session is saved before the reply is sent, and only when the call
succeeds. A failed call sends the client `{"error": {"code": ..., "message": ...}}` and the connection
stays open.

`Connections`, `Send` and `Disconnect` reach the open connections of the same project and environment, from
any function with `network=cactus`. Sending to a client that left is a `CallError` with status 404.

With `stateful=true` one call has the whole connection, in an instance of its own. Use it when the state
does not fit in a session, or when the function sends several messages at a time.

```go
package app

import (
	"context"
	"fmt"

	cactuskit "github.com/qerdinger/cactuskit/go"
)

//cactus:function websocket=true stateful=true timeout=1h
func Counter(ctx context.Context, socket cactuskit.Socket) error {
	for count := 1; ; count++ {
		message, _, err := socket.Receive()
		if err != nil {
			return nil // the client left
		}
		if err := socket.Send(fmt.Sprintf("%d: %s", count, message)); err != nil {
			return err
		}
	}
}
```

The function's `timeout` limits the whole connection, so set one that is long enough. A function has 20
stateful connections at most per environment by default (`websocket.max_stateful`).

A browser cannot send a token when it opens a WebSocket, so it only reaches functions with
`visibility` `public`. Every connection ends when Cactus restarts, so clients have to reconnect. The [platform's guide](https://github.com/cactus-platform/cactus/blob/main/docs/realtime.md)
has the limits and close codes.

## Calling other functions

```go
package reports

import (
	"context"

	cactuskit "github.com/qerdinger/cactuskit/go"
)

type Text struct {
	Text string `json:"text"`
}

type Counts struct {
	Words int `json:"words"`
}

//cactus:function network=cactus
func Report(ctx context.Context, in Text) (Counts, error) {
	var out Counts
	err := cactuskit.Call(ctx, "text-tools/prod/count", in, &out)
	return out, err
}
```

A name without `/` is a function of the same project and environment. The other function has to accept
the caller in its `visibility`. If it is in another project, the caller also needs the scope
`cactus.v1.function.invoke@text-tools/prod/count`.

## Attributes

Marks for other projects, one per line. A value may contain spaces.

```go
package texts

import (
	"context"
	"strings"
)

type Text struct {
	Text string `json:"text"`
}

type Counts struct {
	Words int `json:"words"`
}

//cactus:function
//cactus:attribute example.v1.title=Counts words
func Count(ctx context.Context, in Text) (Counts, error) {
	return Counts{Words: len(strings.Fields(in.Text))}, nil
}
```
