package cactuskit_test

import (
	"encoding/json"
	"errors"
	"fmt"

	cactuskit "github.com/qerdinger/cactuskit/go"
)

func ExampleWithStatus() {
	res := cactuskit.WithStatus(201, map[string]string{"id": "7"})
	body, _ := json.Marshal(res)
	fmt.Println(res.StatusCode(), string(body))
	// Output: 201 {"id":"7"}
}

func ExampleError() {
	err := cactuskit.Error(404, errors.New("no such order"))
	fmt.Println(err)
	// Output: no such order
}
