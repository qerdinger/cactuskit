import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

const root = join(import.meta.dirname, "..");

test("the examples of the documentation compile", () => {
  const dir = mkdtempSync(join(root, "test", "docs-")); // inside, to find @types/node
  try {
    for (const file of ["../docs/node.md", "README.md"]) {
      const text = readFileSync(join(root, file), "utf8");
      const blocks = [...text.matchAll(/^```ts\n(.*?)^```/gms)];
      assert.ok(blocks.length > 0, file);
      for (const [i, block] of blocks.entries()) {
        const name = file.replaceAll(/\W+/g, "-");
        writeFileSync(join(dir, `${name}-example-${i + 1}.ts`), block[1]!);
      }
    }
    writeFileSync(join(dir, "tsconfig.json"), JSON.stringify({ extends: "../../tsconfig.json", include: ["*.ts"] }));
    const tsc = spawnSync(process.execPath, [join(root, "node_modules/typescript/bin/tsc"), "-p", dir], { encoding: "utf8" });
    assert.equal(tsc.status, 0, tsc.stdout);
  } finally {
    rmSync(dir, { recursive: true });
  }
});
