"""gaffy report call graph in VS Code seeded with the report's changed definitions.

gaffy (VS Code extension, https://github.com/xvdp/gaffy) resolves seeds by name, builds working tree
and saves view to `<repo>/.baggy/gaffy/giddy_<report>.gaffy`, beside giddy's reports.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .lang import MARKDOWN

EXTENSION = "xvdp.gaffy"
GITHUB = "https://github.com/xvdp/gaffy"
ENV_CODE = "GIDDY_CODE"         # VS Code command line, default `code`
VIEW_DIR = Path(".baggy") / "gaffy"


@dataclass
class GaffyView:
    path: Path                  # <repo>/.baggy/gaffy/giddy_<report stem>.gaffy
    text: str                   # view document (JSON)
    seeds: list[str]
    installed: bool | None      # gaffy listed by VS Code; None: no VS Code command line
    fresh: bool                 # snapshot of the working tree or index: rewrite an existing view


def code_cli() -> str | None:
    return shutil.which(os.environ.get(ENV_CODE, "code"))


def installed() -> bool | None:
    """Is gaffy installed? : `code --list-extensions`"""
    exe = code_cli()
    if not exe:
        return None
    try:
        run = subprocess.run([exe, "--list-extensions"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if run.returncode != 0:
        return None
    return EXTENSION in {line.strip().lower() for line in run.stdout.splitlines()}


def qualified(key: str) -> str | None:
    """gaffy unit key name syntax: '.' in place of C++ '::', dropping namespace repeats"""
    name = re.sub(r"\(.*$", "", key).split("#")[0].replace("::", ".")
    return None if not name or "operator" in name.rsplit(".", 1)[-1] else name


def seeds(files) -> list[str]:
    """`<repo path>#<qualified name>` of added and mod functions and classes in parsed source;
    excludes interfaces, structs and markdown fences."""
    out: list[str] = []
    for fc in files:
        if fc.status == "D" or not fc.full_code or fc.path.rsplit(".", 1)[-1].lower() in MARKDOWN:
            continue
        for u in fc.units:
            unit = u.unit
            if u.status not in ("added", "modified"):
                continue
            if unit.kind != "function" and not (unit.kind == "class" and unit.label.startswith("class ")):
                continue
            qual = qualified(u.key)
            seed = f"{fc.path}#{qual}"
            if qual and seed not in out:
                out.append(seed)
    return out


NO_LIMIT = 1000                 # gaffy view depth read as "every level": gaffy.maxNodes bounds the data


def view(repo_root: Path,
         report: Path,
         meta: dict,
         files, depth:
         int = 0,
         between: bool = True) -> GaffyView | None:
    """gaffy view around changed definitions."""
    s = seeds(files)
    if not s:
        return None
    spec = {"seeds": s, "arrange": "grow", "direction": "both", "depth": depth if depth > 0 else NO_LIMIT, "save": True}
    if between and len(s) > 1:
        spec["between"] = True
        spec["pinPaths"] = True
    doc = {"gaffy": 1, "name": f"giddy {meta['new']['label']} <- {meta['old']['label']}", "view": spec}
    path = repo_root / VIEW_DIR / f"giddy_{report.stem}.gaffy"
    fresh = meta["new"]["kind"] in ("worktree", "index")
    return GaffyView(path, json.dumps(doc, indent=1) + "\n", s, installed(), fresh)


def _heading() -> list[str]:
    return ['<a id="calls" name="calls"></a>', "", "## Call graph", ""]


def section(v: GaffyView, outdir: Path) -> str:
    """Report section: link to view, seeds; gaffy repo if not installed."""
    link = Path(os.path.relpath(v.path, outdir)).as_posix()
    spec = json.loads(v.text)["view"]
    d = spec["depth"]
    data = ("every level gaffy.maxNodes allows" if d >= NO_LIMIT
            else f"{d} caller and callee level{'s' if d != 1 else ''}")
    what = (f"call paths between the {len(v.seeds)} changed definitions "
            f"({data} from seeds) " if spec.get("between")
            else f"the {len(v.seeds)} changed definitions (graph data: {data})")
    lines = _heading() + [f"[{v.path.name}]({link}): gaffy view, {what}; built from the working tree when it opens in "
                          "VS Code, then saved.", ""]
    if not v.installed:
        why = ("gaffy not checked: VS Code's command line `code` is missing or failed" if v.installed is None
               else "gaffy is not installed in VS Code")
        lines += [f"{why}: search the VS Code Marketplace for **gaffy** (publisher xvdp), or see {GITHUB}.", ""]
    lines += ["Seeds: " + ", ".join(f"`{x}`" for x in v.seeds)]
    return "\n".join(lines)


def no_view() -> str:
    """Report section when no definition qualifies as a seed."""
    return "\n".join(_heading() + ["No gaffy view: no added or modified functions or classes in parsed source files."])


def save(v: GaffyView) -> bool:
    """Write and open view in VSCode if gaffy installed."""
    if v.fresh or not v.path.exists():
        v.path.parent.mkdir(parents=True, exist_ok=True)
        v.path.write_text(v.text, encoding="utf-8")
    exe = code_cli()
    if not v.installed or not exe:
        return False
    try:
        subprocess.Popen([exe, "-r", str(v.path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True
