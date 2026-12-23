"""Runs the Python examples of the documentation."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).parents[2]


class DocsTest(unittest.TestCase):
    def test_examples(self):
        for name in ("docs/python.md", "python/README.md"):
            namespace = {}
            text = (ROOT / name).read_text(encoding="utf-8")
            blocks = list(re.finditer(r"^```python\n(.*?)^```", text, re.M | re.S))
            self.assertTrue(blocks, name)
            for block in blocks:
                line = text[:block.start()].count("\n") + 1
                with self.subTest(f"{name}:{line}"):  # later blocks may use earlier ones
                    exec(compile("\n" * line + block[1], name, "exec"), namespace)
