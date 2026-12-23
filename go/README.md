# cactuskit for Go

Optional helpers for Go functions on [Cactus](https://github.com/cactus-platform/cactus). A function
is declared with a comment and needs no library:

```go
package shop

import "context"

type Order struct {
	ID string `json:"id"`
}

//cactus:function method=GET path=/{id}
func Get(ctx context.Context, in Order) (Order, error) { return in, nil }
```

This package saves writing a type to answer with another status than 200:

```go
package shop

import (
	"context"
	"errors"

	cactuskit "github.com/qerdinger/cactuskit/go"
)

type NewOrder struct {
	Quantity int `json:"quantity"`
}

//cactus:function method=POST
func Create(ctx context.Context, in NewOrder) (cactuskit.Result[NewOrder], error) {
	if in.Quantity < 1 {
		return cactuskit.Result[NewOrder]{}, cactuskit.Error(422, errors.New("no quantity"))
	}
	return cactuskit.WithStatus(201, in), nil
}
```

```sh
go get github.com/qerdinger/cactuskit/go
```

Everything else is in the [Go guide](https://github.com/qerdinger/cactuskit/blob/main/docs/go.md).
