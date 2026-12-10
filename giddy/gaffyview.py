"""gaffy call trees of a report's changed definitions.

gaffy (VS Code extension, https://github.com/xvdp/gaffy) answers request `<root>/.baggy/gaffy/requests/<id>.json`.
Answer: one call tree per component of seeds joined by call paths. Tree content: component seeds and every caller.
Snapshot: new side of the comparison. Root for files on disk: repository folder.
Root for a past commit or the staging area: temporary git worktree in `<repo>/.baggy/worktrees/`.
Data folder: `<root>/.baggy/` for giddy reports and gaffy requests, answers and call cache.
Window choice: registered gaffy window holding root (gaffy presence.ts), else new VS Code window on root.
New window: closed after the answer. Worktree removal: after the answer.
Report: embedded tree markdown. Request and answer files: deleted after embedding.
"""
from __future__ import annotations

import getpass
import json
import os
import re
import shutil
import subprocess
import stat
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .git import GiddyError, Repo
from .lang import MARKDOWN
from .snapshots import Snapshot

EXTENSION = "xvdp.gaffy"
GITHUB = "https://github.com/xvdp/gaffy"
ENV_CODE = "GIDDY_CODE"         # VS Code command line, default `code`
REQUESTS = Path(".baggy") / "gaffy" / "requests"
WORKTREES = Path(".baggy") / "worktrees"
PAGE = 100                      # page columns: gaffy draws wider grouped trees ungrouped
CLAIM_S = 10.0                  # claim wait of a registered VS Code window
OPEN_S = 60.0                   # claim wait of a new VS Code window
REGISTRY_S = 60.0               # age of live registry entries (gaffy refresh: 20 s)
WAIT_S = 300.0                  # answer wait
POLL_S = 0.2
STALE_S = 3600.0                # age of request files removed as stale
TREE_MD = re.compile(r"tree-\d{1,4}\.md")


@dataclass
class Trees:
    seeds: list[str]
    root: Path                  # folder gaffy reads
    temporary: bool             # root: temporary worktree
    source: str                 # report text for root
    status: str = "answered"    # answered | no-cli | not-installed | unclaimed | timeout | error
    error: str = ""
    trees: list[dict] = field(default_factory=list)     # manifest entries; "text": tree markdown
    missing: list[str] = field(default_factory=list)
    unresolved: int = 0
    capped: int = 0
    seconds: float = 0.0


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


# -- snapshot folder --------------------------------------------------------------------------------

def checkout(repo: Repo, snap: Snapshot) -> tuple[Path, bool, str]:
    """Returns snapshot folder, temporary flag and report text.
    Repository folder for files on disk and matching snapshots. Temporary worktree for other snapshots."""
    if snap.kind == "worktree":
        return repo.root, False, "files on disk"
    if snap.kind == "index" and repo.ok("diff", "--quiet"):
        return repo.root, False, "files on disk, equal to the staging area"
    if snap.kind == "commit" and snap.sha == repo.head and not repo.text("status", "--porcelain", "--untracked-files=no"):
        return repo.root, False, "files on disk, equal to HEAD"
    if snap.kind not in ("commit", "index"):
        raise GiddyError(f"no files to read for snapshot {snap.label}")
    name = "S" if snap.kind == "index" else snap.commit[:12]
    path = repo.root / WORKTREES / f"{name}-{os.getpid()}"
    shutil.rmtree(path, ignore_errors=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    repo.git("worktree", "add", "--detach", "--force", str(path), snap.sha or "HEAD")
    if snap.kind == "index":
        repo.git(f"--work-tree={path}", "checkout-index", "--all", "--force")
        gone = repo.git("diff", "--cached", "--name-only", "-z", "--diff-filter=D")
        for p in (os.fsdecode(x) for x in gone.split(b"\x00") if x):
            (path / p).unlink(missing_ok=True)
        return path, True, "staging area, temporary worktree"
    return path, True, f"commit `{snap.commit[:7]}`, temporary worktree"


def remove(repo: Repo, path: Path) -> None:
    """Deletes temporary worktree."""
    if not repo.ok("worktree", "remove", "--force", str(path)):
        shutil.rmtree(path, ignore_errors=True)
        repo.ok("worktree", "prune")


# -- request and answer -----------------------------------------------------------------------------

def _stale(folder: Path) -> None:
    """Deletes giddy request files older than STALE_S."""
    if not folder.is_dir():
        return
    now = time.time()
    for p in folder.glob("giddy-*"):
        try:
            if now - p.stat().st_mtime > STALE_S:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
        except OSError:
            pass


def request(root: Path, rid: str, seeds_: list[str], depth: int, links: Path, link_root: Path, title: str,
            new_window: bool, cache: bool) -> Path:
    """Returns path of written request file. `new_window`: claim and close by a window on root only."""
    folder = root / REQUESTS
    folder.mkdir(parents=True, exist_ok=True)
    _stale(folder)
    doc = {"gaffy": 1, "root": str(root), "exact": new_window, "close": new_window, "cache": cache,
           "trees": {"seeds": seeds_, "depth": depth, "width": PAGE, "links": str(links), "linkRoot": str(link_root),
                     "title": title}}
    path = folder / f"{rid}.json"
    tmp = folder / f"{rid}.tmp"
    tmp.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def registry_dir() -> Path:
    """Returns gaffy window registry folder (gaffy presence.ts)."""
    return Path(tempfile.gettempdir()) / f"gaffy-{getpass.getuser()}" / "windows"


def windows() -> list[dict]:
    """Returns live registry entries: refreshed within REGISTRY_S, running process, folder owned by the user."""
    d = registry_dir()
    try:
        st = d.lstat()
    except OSError:
        return []
    if not stat.S_ISDIR(st.st_mode) or (hasattr(os, "getuid") and st.st_uid != os.getuid()):
        return []
    now = time.time() * 1000
    out = []
    for p in d.glob("*.json"):
        try:
            e = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        pid, at = e.get("pid"), e.get("at")
        if not isinstance(pid, int) or not isinstance(at, (int, float)) or now - at > REGISTRY_S * 1000:
            continue
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            continue
        except OSError:
            pass
        out.append(e)
    return out


def held(root: Path) -> bool:
    """True for root inside a workspace folder of a registered gaffy window."""
    r = root.resolve()
    for e in windows():
        for f in e.get("folders", []):
            p = Path(str(f)).resolve()
            if r == p or p in r.parents:
                return True
    return False


def _launch(exe: str, root: Path) -> bool:
    try:
        subprocess.Popen([exe, "-n", str(root)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True


def _reclaim(req: Path) -> bool:
    """Rewrites an unclaimed request for a new window on root. False when a window claimed the request meanwhile."""
    taken = req.with_name(f"{req.stem}.take")
    try:
        req.rename(taken)
    except OSError:
        return False
    doc = json.loads(taken.read_text(encoding="utf-8"))
    doc["exact"] = doc["close"] = True
    taken.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    taken.replace(req)
    return True


def answer(req: Path, root: Path, new_window: bool, wait: float) -> tuple[str, dict | None]:
    """Returns status and manifest of gaffy answer. Opens a new VS Code window on root for an unclaimed request.
    `new_window`: no registered window holds root."""
    rid = req.stem
    claimed = req.with_name(f"{rid}.claimed")
    manifest = req.with_name(f"{rid}.out") / "trees.json"
    start = time.monotonic()
    claim_by = start if new_window else start + CLAIM_S
    launched = False
    print(f"giddy: gaffy call trees: waiting for VS Code, at most {wait:.0f} s", file=sys.stderr)
    while True:
        if manifest.exists():
            try:
                return "answered", json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError) as err:
                return "error", {"error": f"unreadable answer: {err}"}
        now = time.monotonic()
        if now - start > wait:
            return "timeout", None
        if req.exists() and not claimed.exists() and now >= claim_by:
            if launched:
                return ("not-installed" if installed() is False else "unclaimed"), None
            exe = code_cli()
            if not exe:
                return "no-cli", None
            if not new_window and not _reclaim(req):
                continue        # claimed meanwhile
            if not _launch(exe, root):
                return "no-cli", None
            launched = True
            claim_by = time.monotonic() + OPEN_S
        time.sleep(POLL_S)


def _clear(req: Path) -> None:
    rid = req.stem
    for p in (req, req.with_name(f"{rid}.claimed"), req.with_name(f"{rid}.tmp"), req.with_name(f"{rid}.take")):
        p.unlink(missing_ok=True)
    shutil.rmtree(req.with_name(f"{rid}.out"), ignore_errors=True)


def build(repo: Repo, snap: Snapshot, meta: dict, files, outdir: Path, depth: int = 0,
          wait: float = WAIT_S) -> Trees | None:
    """Returns call trees of changed definitions on the new side. None without seeds."""
    s = seeds(files)
    if not s:
        return None
    start = time.monotonic()
    root, temporary, source = checkout(repo, snap)
    t = Trees(s, root, temporary, source)
    rid = f"giddy-{os.getpid()}-{int(time.time() * 1000)}"
    req = None
    try:
        title = f"giddy {meta['new']['label']} <- {meta['old']['label']}"
        new_window = temporary or not held(root)
        req = request(root, rid, s, depth, outdir, repo.root, title, new_window, cache=not temporary)
        t.status, m = answer(req, root, new_window, wait)
        if m and m.get("error"):
            t.status, t.error = "error", str(m["error"])
        elif m:
            out = req.with_name(f"{rid}.out")
            for tree in m.get("trees", []):
                md = str(tree.get("md", ""))
                text = (out / md).read_text(encoding="utf-8") if TREE_MD.fullmatch(md) else ""
                t.trees.append({**tree, "text": text})
            t.missing = [str(x) for x in m.get("missing", [])]
            t.unresolved, t.capped = int(m.get("unresolved", 0)), int(m.get("capped", 0))
    except OSError as err:
        t.status, t.error = "error", str(err)
    finally:
        if req is not None:
            _clear(req)
        if temporary:
            remove(repo, root)
    t.seconds = time.monotonic() - start
    return t


# -- report section ---------------------------------------------------------------------------------

def _heading() -> list[str]:
    return ['<a id="calls" name="calls"></a>', "", "## Call graph", ""]


REASON = {
    "no-cli": "VS Code command line `code` missing ($GIDDY_CODE)",
    "not-installed": "gaffy not installed in VS Code",
    "unclaimed": "no VS Code window took the request",
    "timeout": "no answer in time (--wait)",
    "error": "gaffy error",
}


LAYOUT = {
    "ungrouped": ", ungrouped: grouped drawing wider than a page",
    "stacked": ", stacked: drawing wider than a page. Callers indented under each function. "
               "↑: drawn above. ↻: call loop",
}


def section(t: Trees | None) -> str:
    """Returns report section: call trees, else reason and seeds."""
    if t is None:
        return "\n".join(_heading() + ["No call trees: no added or modified functions or classes in parsed source files."])
    lines = _heading()
    if t.status != "answered":
        why = REASON.get(t.status, t.status) + (f": {t.error}" if t.error else "")
        lines += [f"No call trees: {why}."]
        if t.status in ("no-cli", "not-installed"):
            lines += ["", f"gaffy: VS Code Marketplace, publisher xvdp, or {GITHUB}."]
        lines += ["", "Seeds: " + ", ".join(f"`{x}`" for x in t.seeds)]
        return "\n".join(lines)
    drawn = [x for x in t.trees if x.get("functions", 0) > 1]
    alone = [n for x in t.trees if x.get("functions", 0) <= 1 for n in x.get("names", [])]
    n = len(drawn)
    lines += [f"{n} call tree{'s' if n != 1 else ''} of {len(t.seeds)} changed definitions. "
              f"Tree: changed definitions joined by call paths with every caller. Source: {t.source}. "
              f"Bold: changed definitions."]
    if alone:
        lines += ["", "Without callers: " + ", ".join(f"`{x}`" for x in alone)]
    for i, tree in enumerate(drawn, 1):
        names = ", ".join(f"`{x}`" for x in tree.get("names", []))
        k = tree.get("functions", 0)
        note = f"{k} function{'s' if k != 1 else ''}" + LAYOUT.get(tree.get("layout", ""), "")
        lines += ["", f"### {i}. {names}", "", note, "", tree["text"].rstrip()]
    if t.missing:
        lines += ["", "Seeds unknown to the language server: " + ", ".join(f"`{x}`" for x in t.missing)]
    if t.unresolved:
        lines += ["", f"Callers unresolved: {t.unresolved} definitions without a language-server answer."]
    if t.capped:
        lines += ["", "Callers cut at gaffy.maxNodes."]
    return "\n".join(lines)
