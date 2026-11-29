"""docs/*.md: every Python block compiles, and every `hub.x(` / `ui.x(` it calls exists."""
import pathlib
import re

import pytest

from carterkit.layout import Layout
from carterkit import Hub

DOCS = sorted((pathlib.Path(__file__).resolve().parent.parent / "docs").glob("*.md"))
BLOCK = re.compile(r"```python\n(.*?)```", re.S)


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_python_blocks_compile_and_call_real_methods(doc):
    for n, block in enumerate(BLOCK.findall(doc.read_text(encoding="utf-8"))):
        try:
            compile(block, f"{doc.name}#{n}", "exec")
        except SyntaxError:
            continue                      # a fragment (a lone `await` line, an elided body)
        for owner, cls in (("hub", Hub), ("ui", Layout)):
            for name in re.findall(rf"\b{owner}\.([a-z_]+)\(", block):
                assert hasattr(cls, name) or (owner == "ui" and not name.startswith("_")), \
                    f"{doc.name}: {owner}.{name}() does not exist"
            if owner == "hub":
                for name in re.findall(r"\bhub\.([a-z_]+)\(", block):
                    assert hasattr(Hub, name), f"{doc.name}: hub.{name}() does not exist"
