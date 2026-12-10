"""Fake gaffy: answers giddy requests in `<root>/.baggy/gaffy/requests/` like gaffy (src/host/requests.ts).
Tree text: seed and source of its file. Log lines: command line arguments, then one line per answered request."""
from __future__ import annotations

import json
import pathlib
import sys


def answer_all(root: pathlib.Path, log: str) -> int:
    """Answers every request under root. Returns count."""
    n = 0
    for req in sorted((root / ".baggy/gaffy/requests").glob("*.json")):
        doc = json.loads(req.read_text())
        try:
            req.rename(req.with_name(req.stem + ".claimed"))
        except OSError:
            continue
        out = req.with_name(req.stem + ".out")
        out.mkdir()
        trees = []
        for i, seed in enumerate(doc["trees"]["seeds"], 1):
            text = (root / seed.split("#")[0]).read_text()
            (out / f"tree-{i}.md").write_text("<pre>\n" + seed + "\n" + text + "</pre>\n")
            trees.append({"seeds": [seed], "names": [seed.split("#")[1]], "functions": 2,
                          "layout": "stacked" if i == 1 else "grouped", "width": 10, "height": 2, "md": f"tree-{i}.md"})
        (out / "trees.json").write_text(json.dumps({"gaffy": 1, "trees": trees, "missing": ["x.py#gone"],
                                                    "unresolved": 0, "capped": 0}))
        with open(log, "a") as f:
            f.write(f"answer exact={doc['exact']} close={doc['close']} cache={doc['cache']}\n")
        n += 1
    return n


def main(log: str) -> None:
    args = sys.argv[1:]
    if args == ["--list-extensions"]:
        print("xvdp.gaffy")
        return
    with open(log, "a") as f:
        f.write(" ".join(args) + "\n")
    answer_all(pathlib.Path(args[-1]), log)
