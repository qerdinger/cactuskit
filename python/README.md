# cactuskit for Python

Declares Python functions for the [Cactus platform](https://github.com/cactus-platform/cactus), which
builds each one into a container image and runs it on Kubernetes. Needs Python 3.10 or later.

```sh
pip install cactuskit
```

```python
from cactuskit import ApiMethod, HttpStatus, cactuize

@cactuize()
def hello(name: str = "world"):
    return {"hello": name}

@cactuize(method=ApiMethod.POST)
async def create(order: dict):
    return HttpStatus.HTTP_CUSTOM(201), {"created": order}
```

Middlewares run around a function, in order or at the same time:

```python
from cactuskit import Response, context, parallel

def load_user(request):
    name = request.headers.get("x-user")
    return {"name": name} if name else Response({"error": "who are you?"}, status=401)

def check_quota(request):
    return 10

def logged(request, next):
    print(request.method, request.path)
    return next(request)

@cactuize(middlewares=[parallel(load_user, check_quota), logged])
def me():
    return context().state["load_user"]
```

Everything else, from raw HTTP to testing, is in the
[Python guide](https://github.com/qerdinger/cactuskit/blob/main/docs/python.md).

## Development

```sh
cd python
python -m unittest
```

[MIT](https://github.com/qerdinger/cactuskit/blob/main/LICENSE)
