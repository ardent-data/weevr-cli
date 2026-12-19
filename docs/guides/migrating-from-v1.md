# Migrating from weevr 1.x

`weevr migrate` converts a weevr 1.x project to weevr 2.0 in place. It follows
weevr's [migration rules](https://github.com/ardent-data/weevr/blob/main/docs/reference/migration-rules.md)
and edits files line by line instead of writing the YAML back out. Comments, blank lines, key
order, indentation, quoting and line endings stay as they are, so the result reviews as a
small diff.

## Before you start

Commit the project to git. `migrate` rewrites files in place, and it writes only when git
could undo the change:

- A folder outside any git repository is refused with `not_in_git`.
- A folder with uncommitted or untracked files is refused with `uncommitted_changes`. The
  message lists the files.

`--force` skips this check. Use it only when you have another copy of the project.
`--diff` and `--check` never write, so they work without git.

## Workflow

Run these from inside the weevr 1.x project folder (a `*.weevr` folder holding
`.weevr/cli.yaml`), or from any folder below it:

```bash
weevr migrate --diff     # 1. preview: print the changes, write nothing
weevr migrate            # 2. rewrite the project in place
git diff                 # 3. review what changed
weevr validate           # 4. check the result loads
git commit -am "Migrate to weevr 2.0"   # 5. commit
```

Any other folder, including a 1.x project without `.weevr/cli.yaml`, has to be passed:
`weevr migrate path/to/sales`. A path inside a 1.x project folder stands for the whole
project, as it does when you run `migrate` from there: `weevr migrate sales.weevr/threads`
migrates `sales.weevr`. With no path and no project found, `migrate` stops with
`no_v1_project`; a path that isn't a folder stops with `not_a_folder`. In a weevr 2.0 project
with nothing left to migrate, it prints `Nothing to migrate in <project>.`

The folder becomes the weevr 2.0 project root. `migrate` adds `weevr.yaml` to it with a new
project `id` and a `name` made from the folder name (`sales.weevr` → `sales`). An existing
`weevr.yaml` is kept as it is. `.weevr/cli.yaml` is not changed; weevr-cli 3.0 reads it
for CLI settings only.

Running `migrate` again changes nothing: migrated documents are weevr 2.0 documents, and
`migrate` only edits 1.x ones. A document `migrate` left as 1.x can be fixed and migrated on
a later run, and the files already migrated stay as they are.

In CI, `weevr migrate --check` exits 1 while anything is left to migrate.

If a file can't be written (a full disk, a read-only file), `migrate` stops with
`write_failed`. The message names that file, which is unchanged, and the files written before
it, which are already weevr 2.0. Fix the cause and run `migrate` again to finish.

## What changes

Each `.thread`, `.weave`, `.loom` and `.warp` file is migrated when it is a weevr 1.x
document (its `config_version` is `1.x`). So is a `.yaml` or `.yml` file whose kind
`migrate` can tell from its keys. Everything else, and any `.platform` file, is left alone.
Folders whose name starts with `.` (such as `.git` and `.weevr`) aren't searched and don't
appear in the report. A symlinked file is reported `unchanged` and never read or replaced, and a
symlinked folder isn't followed, since either may point outside the project.

| Rule | Change |
|------|--------|
| 1 | `kind:` is added before the first key: `thread`, `weave`, `loom`, `warp` or `params` |
| 2 | `config_version` becomes `"2.0"`, at the root and in inline weaves and threads |
| 3 | A root `type:` whose value is a document kind is removed |
| 4 | A loom weave named by name (`- dims`, `- name: dims`) becomes `- ref: dims.weave`, when `dims.weave` is at the project root |
| 5 | `weevr.yaml` is created |
| 6–10 | A reference without a namespace, `${x}`, gets one: `${param.x}` or `${fabric.x}` |
| 8 | A `defaults:` key that a reference uses becomes a param, declared in `params:` |
| 11 | `defaults.audit_columns` moves under `defaults.target.audit_columns`; keys already there win |
| 12 | `execution.log_level` and `execution.trace` become `telemetry.level` and `telemetry.spans` |

A reference is looked up in the file, then in the weaves and looms above it: a declared
param becomes `${param.x}`, a `defaults:` key becomes a param, and `workspace_id`,
`lakehouse_id` and `workspace_name` become `${fabric.x}`. Any other name could only have
come from a run's parameters. It becomes `${param.x}` and is reported as a fallback
(`CLI202`). A dotted name, `${storage.container}`, is looked up by its first part, and never
becomes `${fabric.x}`. A reference that already has a namespace (`param`, `fabric`, `var`,
`run`, `thread`, `weave` or `loom`) is left alone.

A `defaults:` key becomes a param only when its value is a single-line scalar or a single-line
list of strings, its key isn't quoted, and the file's `params:` is absent or in block style.
A reference to any other `defaults:` key is a fallback.

Rules 8, 11 and 12 read only a file's root blocks; the `defaults:` and `execution:` of an
inline weave or thread stay as they are.

!!! note "Telemetry with weevr-core 2.0.0a3"
    Rule 12 writes the `telemetry:` block of the weevr 2.0 schema. weevr-core 2.0.0a3, the
    version weevr-cli 3.0.0-alpha.3 validates with, accepts the block but doesn't act on it
    yet: until a later weevr-core alpha, a migrated `telemetry.level` or `telemetry.spans`
    has no effect when the project runs.

## Reading the report

The report lists each file `migrate` changed and why, then any issues by file:

```text
Migrated sales.weevr
  migrated   dims.weave  (rules 1, 2, 11)
  migrated   facts.weave  (rules 1, 2, 11, 12)
  migrated   sales.loom  (rules 1, 2, 4, 12)
  left as v1 legacy.thread
  created    weevr.yaml  (rules 5)

legacy.thread
  -:-  error    CLI201 left-as-version-one  Left as a weevr 1.x document: its root is not a
                block mapping at column 0 (flow style, JSON, or indented)
       hint: Convert this file by hand ...

3 files migrated, 9 unchanged, 1 left as v1, 0 warnings
Next: review the changes (git diff), then run weevr validate.
```

| Status | Meaning |
|--------|---------|
| `migrated` | The file was a weevr 1.x document and is now a weevr 2.0 one |
| `unchanged` | Not a weevr 1.x document, not a weevr document at all, a symlink, or a `.yaml` file whose kind can't be told (`CLI207`) |
| `left as v1` | A weevr 1.x document `migrate` couldn't convert safely; weevr 2.0 rejects it. In JSON: `left_v1` |
| `created` | `weevr.yaml` |

Each issue has a code. [Validation Output](../cli/diagnostics.md) describes each one:

| Code | Severity | What to do |
|------|----------|------------|
| `CLI201` | error | Fix the part the message names and run `migrate` again ([below](#a-document-left-as-v1)) |
| `CLI202` | warning | Declare the param in a `params:` block, or the load warns `P120` |
| `CLI203` | warning | A loom names a weave with no `.weave` file at the project root; fix the name or write its `ref:` |
| `CLI204` | warning | A loom's weave entry is in flow style; write it in block style and run again |
| `CLI205` | warning | An inline weave has the name of a weave file; keep one of them |
| `CLI206` | warning | A root `type:` key isn't a document kind; rename it |
| `CLI207` | warning | A `.yaml` file's kind can't be told; add a `kind:` line |

`migrate` exits 1 when any weevr document was left as v1, and the documents it could convert
are still written. Warnings don't change the exit code. They are review signals: the
project loads, but check what they name.

`weevr --json migrate` prints the same report as JSON:

- `project`: the folder's name; `written`: whether files were written (false with `--diff`
  or `--check`); `created`: files added; `exit_code`: the exit code.
- `files`: each file's `status` and the `rules` applied.
- `rewrites`: each reference given a namespace, with `file`, `line`, `from`, `to`, `rule`,
  `dotted` and `fallback`.
- `issues`: the issues, in the format `weevr --json validate` uses.

With `--diff`, the JSON also holds the unified diff under `diff`.

## A document left as v1

`migrate` leaves a document as it is when its edits might not have exactly the effect the
rules describe. Each case has its reason in the `CLI201` message:

- **The root, or a block a rule edits, is in flow style** (`{config_version: "1.0", ...}`,
  JSON, `execution: {log_level: debug}`). Rewrite that part in block style.
- **A key a rule edits is quoted** (`"config_version": "1.0"`). Remove the quotes.
- **A `config_version` sits where the rules don't look.** Rule 2 updates the root and
  inline weaves and threads; set any other one by hand.
- **A reference sits in a mapping key** (`${x}: 1`), **or is split across lines.** Rewrite
  it by hand with its namespace.
- **The file doesn't parse as YAML, or isn't UTF-8 text.** Fix the file.
- **A `telemetry:` block already exists next to `execution.log_level`.** Merge them by hand.
- **`defaults.audit_columns`, `execution.log_level` or `execution.trace` isn't made of
  single-line entries** (a block scalar, a nested block). Write each entry on one line.
- **A value a rule edits spans lines, or two rules would edit the same line.** Split the
  line by hand.
- **A line break other than `\n`, `\r\n` or `\r`** (such as U+2028). Replace it.
- **An alias refers to the node it sits in** (`x: &a [*a]`). Write the value out.
- **A `defaults:` key that a reference uses is written twice.** Keep one of them.
- **The result wouldn't parse to what the rules intend.** `migrate` checks each converted
  file before writing it; the message says what differed. Convert the file by hand.
- **The rules failed on it.** The message names the error; convert the file by hand, and
  please report the file's shape as a weevr-cli issue.

After fixing the file, run `weevr migrate` again. Only that file changes.

A reference nested in another's default, `${x:-${y}}`, is not supported by the rules: the
outer reference is rewritten (`${param.x:-${y}}`) and the inner one stays bare. `weevr
validate` reports it; give it its namespace by hand.
