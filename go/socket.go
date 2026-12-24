package cactuskit

import (
	"context"
	"encoding/json"
	"net/http"
	"net/url"
	"strconv"
)

// SocketEvent is what happened on a WebSocket, and the input of a function that
// serves one. Connect, every message and disconnect are ordinary calls:
//
//	//cactus:function websocket=true
//	func Chat(ctx context.Context, event cactuskit.SocketEvent) (cactuskit.SocketReply, error) {
//		var session struct{ Count int }
//		if err := event.Remember(&session); err != nil || event.Type != "message" {
//			return cactuskit.SocketReply{}, err
//		}
//		session.Count++
//		return cactuskit.SocketReply{Message: event.String(), Session: session}, nil
//	}
//
// An error with a status, such as that of Error, refuses the client at connect.
type SocketEvent struct {
	// Type is "connect", "message" or "disconnect".
	Type       string `json:"type"`
	Connection string `json:"connection"`
	// Text is nil unless the message is text. Data is that of a binary one.
	Text *string `json:"text"`
	Data []byte  `json:"data"`
	// Params are the path parameters.
	Params map[string]string `json:"params"`
	// Query and Headers are those of the client's request, at connect only. Header
	// names are lower case.
	Query   map[string]string `json:"query"`
	Headers map[string]string `json:"headers"`
	// Session is what the connection remembers, empty at first.
	Session json.RawMessage `json:"session"`
}

// String is the content of the message.
func (e SocketEvent) String() string {
	if e.Text != nil {
		return *e.Text
	}
	return string(e.Data)
}

// Remember decodes the session into v, and leaves v alone when there is none.
func (e SocketEvent) Remember(v any) error {
	if len(e.Session) == 0 {
		return nil
	}
	return json.Unmarshal(e.Session, v)
}

// SocketReply is what a WebSocket function may return. Any other value is sent to
// the client the way Message is.
type SocketReply struct {
	// Message is sent to the client: a string or []byte as it is, any other value as
	// JSON, and nothing for nil.
	Message any
	// Session replaces what the connection remembers, unless it is nil.
	Session any
	// Close ends the connection after Message, with this code, unless it is 0.
	Close  int
	Reason string
}

// SocketReply is how the platform reads it without importing this package.
func (r SocketReply) SocketReply() (message, session any, closeCode int, reason string) {
	return r.Message, r.Session, r.Close, r.Reason
}

// Socket is the connection of a stateful function, which serves it from its
// beginning to its end in an instance of its own:
//
//	//cactus:function websocket=true stateful=true timeout=1h
//	func Chat(ctx context.Context, socket cactuskit.Socket) error {
//		for {
//			message, _, err := socket.Receive()
//			if err != nil {
//				return nil // io.EOF: the client left
//			}
//			if err := socket.Send(string(message)); err != nil {
//				return err
//			}
//		}
//	}
//
// The client is only accepted at the first Accept, Send or Receive: until then an
// error with a status refuses it. An interface of your own with some of these
// methods works just as well.
type Socket interface {
	Connection() string
	Param(name string) string
	Query(name string) string
	Header(name string) string
	Accept() error
	// Send sends a text message, SendBytes a binary one.
	Send(text string) error
	SendBytes(data []byte) error
	// Receive waits for a message. It returns io.EOF once the client left.
	Receive() (data []byte, binary bool, err error)
	// Close ends the connection when the function returns. Nothing is received any more.
	Close(code int, reason string)
}

// Connection is an open WebSocket.
type Connection struct {
	ID       string `json:"id"`
	Function string `json:"function"`
}

// Connections returns the open WebSockets of the caller's own project and
// environment, of one function if it is named. The caller needs network=cactus.
func Connections(ctx context.Context, function string) ([]Connection, error) {
	path := "/connections"
	if function != "" {
		path += "?function=" + url.QueryEscape(function)
	}
	var out struct{ Connections []Connection }
	err := Request(ctx, http.MethodGet, path, nil, &out)
	return out.Connections, err
}

// Send sends a message on a WebSocket: a string or []byte as it is, any other value
// as JSON. For a connection that is gone it returns a CallError with status 404.
func Send(ctx context.Context, connection string, message any) error {
	body := map[string]any{}
	switch m := message.(type) {
	case string:
		body["text"] = m
	case []byte:
		body["data"] = append([]byte{}, m...)
	default:
		b, err := json.Marshal(m)
		if err != nil {
			return err
		}
		body["text"] = string(b)
	}
	return Request(ctx, http.MethodPost, "/connections/"+url.PathEscape(connection), body, nil)
}

// Disconnect closes a WebSocket with a code such as 1000.
func Disconnect(ctx context.Context, connection string, code int, reason string) error {
	q := url.Values{"code": {strconv.Itoa(code)}, "reason": {reason}}
	return Request(ctx, http.MethodDelete, "/connections/"+url.PathEscape(connection)+"?"+q.Encode(), nil, nil)
}
