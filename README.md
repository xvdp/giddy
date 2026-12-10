# giddy

`git diff` wrap to static `.md` with simple options and filters. Outputs static `.md` with fenced diff including extents of the functional unit. Omits docstring and formatting changes.



## Install

```bash
pip install .
giddy --help          # or: python -m giddy --help
```

Requires Python >= 3.9 and git. Python parsed by running interpreter: newer syntax falls back to a plain line diff.

## Usage

```bash
giddy   # Defaults: diff HEAD vs its parent, all files, under '.' cwd, write to:
        # git_root/.baggy/giddy/`<branch>_<commitindex>_<previndex>_<folder>_<filters>.md`
giddy -10 HEAD  # 2 entries: HEAD vs 10 commits back
        # -<int> | ~<int>   Nth ancestor
giddy S # one commit entry for (S | U) compares to HEAD
        # 'S' | staged | cached | index       'git add' staged changes

# filter by path
giddy U 0042 -p src/ops    # unstaged files vs 42nd commit, files under src/ops
        # U | unstaged | worktree | wt  unstaged files
        # 0042 | 42                     commit index
        # -p | -path                    diff files under path

# file type filters
giddy a1b2c3 -e py,rs   # commit a1b2c3 vs parent, .py and .rs files
        # SHA-1             commit by SHA-1 hash against parent
        # -e | --ext        filter by extension ( default 'all')
    giidy -e py,rs      # only python and rust
    giddy -e all        # files and .md fences for every supported language
    giddy -e css,json   # line diff for types without parser

# Ouptut control
giddy 1 --stdout    # commit 1 vs commit 0
                    # --stdout  # print only
giddy -o `<path>.md`
        # -o | --out    overrides default dir [git root/.baggy/giddy/] and .md file
giddy -C 5          # show 5 context lines on non-Python files (default: 3)
        # -C | --context
giddy --open 10     # fold output on functions > 10 lines (default: 40)

# Call trees (gaffy, VS Code extension), any commit
giddy -n                     # omit the call trees section
        # -n | --no-call
giddy --graph-depth 3        # 3 caller levels (default 0: every level up to gaffy.maxNodes)
giddy --wait 600             # gaffy answer wait in seconds (default: 300)
giddy 0214 -s scripts docs   # own call trees (callgraph.py; not part of current report)
        # -s | --scripts        nargs+
```


**Commit entry options**
```bash
U | unstaged | worktree | wt        # unstaged files
S | staged | cached | index         # files staged with `git add`
HEAD | HEAD~<int> | <-int> | <~int> # <int>th ancestor of HEAD 
<SHA-1 hash>                        # short or long hash
<int>                               # commit index starting with 0

hash, partial hash, branch, tag, HEAD~<int> # processed with git rev-parse
```

## Outputs

Default output_dir: `<git project root>/.baggy/giddy/`. Can be overridden `-o <path>/<name>`

<samp>
Writes 2 documents per call (1. commit table update, 2. filtered git diff with call trees).


### 1. commit table

`<output dir>/commits.md`, a commit table listed by a `(commit_index)%04d_<SHA-1 hash>`. Serves as index to (2)

| commit | date | subject | reports |
|---|---|---|---|
| `0207_ec5ea73` | YY-MM-DD | ... | `links to diff .md` |


### 2. filtered git diff

`<output dir>/<branch>_<commitindex>_<oldercommitindex>_<folder>_<filters>.md`.

Changes to code (no docstrings or lints) including the function of class containing the change Folds by function and file. Tags changed files and functions with `ADD`, `MOD`, `REMOVE`.

</samp>

<details open>
<summary>Foldable list of <b>func()</b> · modified · lines · +N −M</summary>

```diff

def func():
    all unchanged code up to def, class, trait, etc...
    ...
-    removed code
+    added code
    ...
    return
```

</details>


### 2.1 call graph

"Call graph" section: gaffy call trees (VS Code extension, https://github.com/xvdp/gaffy) of the newer side of the comparison, embedded as `<pre>` blocks. No `.gaffy` files.

- Sets: changed functions and classes joined by call paths. A changed function without a call path to another one forms a set of one. Shared callers join nothing.
- Tree: set members in bold, every caller above them. Changed functions without callers: one line, no tree.
- Layout: grouped by module or class within a page (100 columns); else ungrouped; else stacked (callers indented under each function, `↑` drawn above, `↻` call loop).
- Snapshot: files on disk read in place (`U`, or a commit or staging area equal to them). Other commits and the staging area: temporary git worktree in `<repo root>/.baggy/worktrees/`, opened in a new VS Code window, removed after the answer. Trees locked to that commit.
- Request: `<root>/.baggy/gaffy/requests/<id>.json`. Answer: a registered gaffy window holding `<root>` (gaffy 0.2.0 or later, registry in `<tmp>/gaffy-<user>/windows/`). If no window found in 10s: pops a temp VS Code window on `<root>`. Wait: `--wait` seconds.
- Data folder: `<root>/.baggy/` for reports (`giddy/`), requests, answers and call cache (`gaffy/`). Report links: relative to the report folder.
- Submodules: pointer changes listed in the report header. Submodule code: giddy run inside the submodule. Past-commit worktrees: submodule folders empty.

Stacked tree:

<pre>
<b>foo.plenoptic_goo.do()</b>
├── <b>foo.plenoptic_goo.doobie()</b>
│   └── <b>foo.plenoptic_goo.scoobie()</b>
│       ├── aloo.gobi.patata()
│       └── tests/test_goo.test_scoobie()
└── hula.baloo.Baloo.treatments()
    └── <b>foo.plenoptic_goo.scoobie()</b> ↑
</pre>

giddy's own call trees (`giddy/callgraph.py`, `call_stack()` below) stay available; `compare()` no longer appends them. Their earlier report form:

<details open>
<summary><b>foo.plenoptic_goo.scoobie()</b> <i>ADD</i></summary>

<pre>
<b>foo.plenoptic_goo.scoobie()</a></b> <i>ADD</i>           # commited changes
├── <b>foo.plenoptic_goo.doobie()</a></b> <i>MOD</i>
│   └── <b>foo.plenoptic_goo.do()</a></b> <i>ADD</i>
├── <b>aloo.gobi.patata()</a></b> <i>MOD</i>
│   ├── hula.baloo.Baloo.treatments()</a>
│   │   └── ... <i>scripts/ado.about_nothing()</i></a> ~  # -s external italics
</pre>
</details>



### Languages
```
            extensions
python      py pyi          func, classes, mod stm
c           c               func, struct|union, file stm
c++ CUDA    cpp cc cxx h hh hpp hxx ipp inl tpp cu cu
                            func, op, class|struct|union|namespace|extern "C"
rust        rs              fn, impl|trait|mod|extern blocks
typescript  ts tsx mts cts  func, methods, arrow func., class|interface|namespace|mod
javascript  js jsx mjs cjs  func, methods , arrow func., class
glsl        glsl vert frag comp geom tesc tese mesh task rgen rchit rmiss ...
                            func, struct
julia       jl              funct|macro, short form f(x) = ..., struct
markdown    md markdown     code fences for supported languages
mod: `module`: stm: `statements`,op: `operators`.
```
```
Other ext:  only when listed with -e: line diff with `-C` context lines.
Fragments:  a .md fence that does not parse alone (`...`, `>>>`): line diff of its non-blank lines.
Overloads:  keyed with parameter list, e.g. `spacing(g::Grid, i)`.
Non-python: share tokenizer and brace|end matcher in ./giddy/lang/; no dependencies.
Directives  #if | #elif | #else`:  followed along the first branch, include tokens in other.
```
On parsing fail, returns a line diff tagged `parse failed`.

**Adding a language:**

subclass `Adapter` in `giddy/lang/base.py`, or add a `CSpec` entry for a brace language, `giddy/lang/clike.py`, then register its extensions in `giddy/lang/__init__.py`.

## Python API

```python
from giddy import Options, compare, write

result = compare(Options(new="S", path="src", exts=("py",)))
print(result.markdown)
write(result)            # report + commits.md

from giddy import call_stack

rep = call_stack(["foo.plenoptic_goo.scoobie",                  # dotted name
                  "mojool/src/mojoolmojool/phile.py:funkion",   # file:qualname
                  som_funktion],                                # function or class object
                 out="calls", paths=("mojool/src",), scripts=("mojool/scripts",), snapshot="U")
rep.path       # calls/call_foo.plenoptic_goo.scoobie.reference+2.md
rep.markdown   # per function: location `path:line`, signature, call tree
```

## Tests

```bash
python -m pytest tests
```
