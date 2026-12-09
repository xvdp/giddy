"""giddy: write the code-level diff between two repository states to markdown.

comparison points (0, 1 or 2; order does not matter, the older side is detected):
  S | staged                staging area
  U | unstaged              working tree (files on disk)
  -N                        N commits behind HEAD on the first-parent chain
  N                         commit index N (0 = root commit of the branch)
  hash | partial hash | branch | tag | HEAD~n

  none          HEAD against its parent
  one commit    against its parent
  S or U        against HEAD

examples:
  giddy                     HEAD vs HEAD~1
  giddy -10 HEAD            HEAD vs 10 commits back
  giddy S                   staged vs HEAD
  giddy U 0042 -p src/ops   working tree vs commit 42, files under src/ops
  giddy a1b2c3d -e py,rs    commit a1b2c3d vs its parent, .py and .rs files

reports in <repo root>/.baggy/giddy/ (or $GIDDY_DIR, or --out); indexed by commits.md.
Call graph section: gaffy call trees (VS Code extension, https://github.com/xvdp/gaffy) of the new side.
One tree per set of changed definitions joined by call paths, every caller drawn.
Past commits and the staging area: temporary worktree in <repo root>/.baggy/worktrees/, own VS Code window.
"""
from __future__ import annotations

import argparse
import sys

from . import __version__, gaffyview
from .core import Options, compare, nearest_changes, write
from .git import GiddyError
from .history import LIMIT


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="giddy", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("points", nargs="*", metavar="POINT", help="comparison points, at most 2")
    ap.add_argument("-p", "--path", default=".", help="folder or file filter (default: current directory)")
    ap.add_argument("-e", "--ext", default="all", help="comma separated extension list default 'all'"
                    "and the code fences of .md files")
    ap.add_argument("--raw", action="store_true", help="keep docstrings, comments and formatting-only changes")
    ap.add_argument("-C", "--context", type=int, default=3, help="patch context lines (default: 3)")
    ap.add_argument("--open", type=int, default=40, metavar="N", help="fold sections > N lines default: 40")
    ap.add_argument("--untracked", action="store_true", help="include untracked files as added")
    ap.add_argument("-o", "--out", default=None, help="output path: folder or .md file")
    ap.add_argument("--stdout", action="store_true", help="print markdown only")
    ap.add_argument("-s", "--scripts", nargs="+", default=[], metavar="PATH",
                    help="search extra folders for code or .md with fenced code")
    ap.add_argument("-n", "--no-call", action="store_true", help="omit gaffy call trees")
    ap.add_argument("--graph-depth", type=int, default=0, metavar="N", help="gaffy: caller levels, 0: every level")
    ap.add_argument("--wait", type=float, default=300, metavar="S", help="gaffy: answer wait in seconds (default: 300)")
    ap.add_argument("-V", "--version", action="version", version=f"giddy {__version__}")
    args = ap.parse_args(argv)
    if len(args.points) > 2:
        ap.error("at most two comparison points")
    return args


def _scope(meta: dict) -> str:
    exts = f" [{','.join(meta['exts'])}]" if meta["exts"] else ""
    return f"'{meta['path']}'{exts}"


def _nearest(result) -> list[str]:
    repo, scope = result.repo, _scope(result.meta)
    found = nearest_changes(result)
    if "next" in found:
        names = {"previous": "previous code change", "next": "next code change"}
    else:
        names = {"previous": f"last code change under {scope}"}
    lines = []
    for key, title in names.items():
        snap, truncated = found[key]
        if snap is not None:
            short, _, subject = repo.commit_info(snap.commit)
            text = f"{snap.label} {short} {subject}" if snap.index is not None else f"{short} {subject}"
        else:
            text = f"none in the last {LIMIT} candidate commits" if truncated else "none"
        lines.append(f"giddy: {title}: {text}")
    return lines


def _graph(result) -> list[str]:
    """Console lines for gaffy call trees."""
    t = result.trees
    if t is None:
        return ["giddy: call trees: none, no changed functions or classes"] if 'id="calls"' in result.markdown else []
    if t.status == "answered":
        return [f"giddy: call trees: {len(t.trees)} of {len(t.seeds)} seeds, {t.source}, {t.seconds:.1f} s"]
    why = gaffyview.REASON.get(t.status, t.status) + (f": {t.error}" if t.error else "")
    return [f"giddy: call trees: none, {why}"]


def main(argv=None) -> int:
    args = parse_args(argv)
    exts = None if args.ext.strip().lower() in ("all", "*", "") else \
        tuple(e.strip() for e in args.ext.split(",") if e.strip())
    points = args.points + [None] * (2 - len(args.points))
    opts = Options(new=points[0], old=points[1], path=args.path, exts=exts, code_only=not args.raw,
                   context=max(0, args.context), untracked=args.untracked, open_max=args.open, out=args.out,
                   calls=not args.no_call, scripts=tuple(args.scripts), graph_depth=args.graph_depth,
                   wait=max(0.0, args.wait))
    try:
        result = compare(opts)
        if args.stdout:
            sys.stdout.write(result.markdown)
            return 0
        n = len(result.files)
        new, old = result.meta["new"]["label"], result.meta["old"]["label"]
        if not n:
            print(f"giddy: no code changes {new} <- {old} under {_scope(result.meta)}")
            for line in _nearest(result):
                print(line)
            print(f"git log --oneline <path> lists commits under current <path>")
            return 0
        write(result)
        print(f"giddy: {new} <- {old}: {n} file(s) -> {result.report}")
        for line in _graph(result):
            print(line)
        return 0
    except GiddyError as err:
        print(f"giddy: {err}", file=sys.stderr)
        return 2
    except OSError as err:
        print(f"giddy: cannot write report: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
