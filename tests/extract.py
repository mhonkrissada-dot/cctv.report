"""Copy the inline <script> blocks of index.html into build/app.js for linting and type checking.

Line numbers in build/app.js map back to index.html through the '// @line N' comment
written before each block (N = first line of the block in index.html).
"""
import pathlib
import re

root = pathlib.Path(__file__).resolve().parent.parent
html = (root / "index.html").read_text(encoding="utf-8")
out = []
for m in re.finditer(r"<script(?:\s[^>]*)?>([\s\S]*?)</script>", html):
    line = html.count("\n", 0, m.start(1)) + 1
    out.append(f"// @line {line}\n;(function(){{\n{m.group(1)}\n}})();")
(root / "build").mkdir(exist_ok=True)
(root / "build" / "app.js").write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"build/app.js: {len(out)} script blocks")
