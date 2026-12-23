# cactuskit for Node.js

Declares JavaScript and TypeScript functions for the
[Cactus platform](https://github.com/cactus-platform/cactus), which builds each one into a container
image and runs it on Kubernetes. Needs Node.js 22.18 or later. ES modules only, no dependencies.

```sh
npm install cactuskit
```

```ts
import { cactuize, parallel, type Check, type Middleware } from "cactuskit";

export const hello = cactuize({}, ({ name = "world" }: { name?: string }) => ({ hello: name }));

const loadUser: Check = (request) => {
  const name = request.headers.get("x-user");
  return name ? { name } : Response.json({ error: "who are you?" }, { status: 401 });
};
const checkQuota: Check = () => 10;
const logged: Middleware = (request, next) => {
  console.log(request.method, request.url);
  return next(request);
};

export const me = cactuize(
  { middlewares: [parallel(loadUser, checkQuota), logged] },
  (_input, { state }) => state.loadUser,
);
```

Everything else, from raw HTTP to testing, is in the
[Node.js guide](https://github.com/qerdinger/cactuskit/blob/main/docs/node.md).

## Development

```sh
cd node
npm ci
npm run check && npm test
```

[MIT](https://github.com/qerdinger/cactuskit/blob/main/LICENSE)
