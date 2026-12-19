# Reference Syntax

Weaves and looms point at other weevr files. This page covers how those
references resolve, what forms are valid, and what `weevr validate` reports
when one is wrong. The CLI validates with weevr-core, the same loader the
engine uses in Fabric, so a reference that passes here resolves the same way
at run time.

## What is a ref?

A ref is a pointer from one weevr file to another:

- A **weave** references one or more **threads** via `threads[].ref`.
- A **loom** references one or more **weaves** via `weaves[].ref`.

Refs always resolve **relative to the project root** — the directory that holds
`weevr.yaml` (e.g. `my-project.weevr/`). They never reach outside the
project.

## Valid forms

### Path refs

Write the path to the target file relative to the project root, with forward
slashes and the file's typed extension:

```yaml
# staging.weave
kind: weave
config_version: "2.0"
threads:
  - ref: staging/stg_customers.thread
  - ref: staging/stg_orders.thread
```

```yaml
# daily.loom
kind: loom
config_version: "2.0"
weaves:
  - ref: staging.weave
  - ref: curated/customer_dim.weave
```

Do not start a ref with `/` or use backslashes. A leading `/` is treated as an
absolute path, which resolves outside the project and is rejected; a
backslash is taken literally, so the file is not found.

### Loom weaves by name (weevr 1.x only)

weevr 1.x let a loom name a weave (`- staging` or `- name: curated`) and
resolved it to `{name}.weave`. weevr 2.0 loads nothing by naming convention:
a loom entry is either a `ref:` or an inline weave body, and a bare name fails
at load (`C313`). Write `ref: staging.weave` instead; `weevr migrate` rewrites
these entries when `{name}.weave` is at the project root (see [Migrating from weevr 1.x](migrating-from-v1.md)).

In a weave, a thread entry with only a `name` is an inline thread definition,
not a reference to `{name}.thread`.

## Error messages

When a ref is wrong, `weevr validate` reports it on the weave or loom that
contains it. The messages come from weevr-core:

### `Referenced file not found: <ref>`

The ref is well formed but the file does not exist. Usually this is a typo, a
file that was renamed or moved without updating its referrers, or a backslash
in the path.

```yaml
threads:
  - ref: staging/stg_coustomers.thread  # typo — file is stg_customers
```

Fix: correct the path, or create the missing file.

### `Reference '<ref>' resolves outside project root`

The ref would escape the project, through `..` segments or a leading `/`.
Refs are confined to the project — if you need to share data between
projects, publish it through the lakehouse rather than reaching across
filesystems.

```yaml
threads:
  - ref: ../other-project.weevr/shared.thread  # rejected
  - ref: /staging/stg_customers.thread         # rejected — drop the leading /
```

Fix: write the path relative to the project root, or copy the file in if
it's truly shared.

### `Unsupported extension '<ext>'. Expected .thread, .weave, or .loom`

The ref does not end in a typed extension. This includes empty refs such as
`""` or `"/"`, which usually come from a template that was never filled in.

```yaml
threads:
  - ref: staging/stg_customers.yaml  # rejected — use .thread
  - ref: ""                          # rejected
```

Fix: point at the `.thread`, `.weave`, or `.loom` file, or remove the
incomplete entry.

### Errors inside a referenced file

Loading a weave or loom also loads every file it references. A problem inside
a referenced thread is reported against that thread's file, once, even when
several weaves reference it.

## Checks across threads

Loading a weave or loom checks each thread's load and write modes. A mode the
engine rejects at run time, such as `incremental_watermark` with
`write.mode: overwrite`, is an error; a risky one, such as an inclusive
watermark with `write.mode: append`, is a warning. Thread-level `execution:`
blocks, which the engine does not apply, are a warning too.

A thread that no weave or loom in the run loads, such as an orphan or a thread
you validate on its own, is loaded by itself and reports these warnings (for
example `C484` or `C491`) on its file. Loaded alone, it shows only its own
configuration warnings: params and lookups it gets from a weave or loom are
not checked there.

After a weave or loom loads cleanly, `weevr validate` runs the checks the
engine otherwise only runs when it plans the weave:

- **Dependency cycles** — threads that depend on each other in a loop, whether
  through declared `dependencies` or because one reads another's target.
- **Unknown dependencies** — a `dependencies` entry naming a thread that is
  not in the weave.
- **Unordered writers** — two threads writing the same target with no
  dependency between them and no mutually exclusive conditions.

A problem with one thread is reported once, on the file the thread is written
in: its own file, or the weave file for a thread defined inline. Plan problems
are reported on the weave file. `weevr list --format dag` shows the plan the
engine builds when a weave passes.

## Column sets from a loom

A weave is validated on its own, so it can't see a column set defined on the
loom that runs it. When a loom in the project references the weave and
defines the set, `weevr validate` reports a **warning** on the weave naming
that loom: the set comes from the loom, so the weave can't run by itself.
Validate the loom to check the weave with the set in place. When no such loom
defines the set, it is an error, as it is outside a project, where there are
no looms to look in. A loom excluded by `.weevr/ignore` or `.weevrignore`
doesn't count, since it isn't deployed.

`--strict` treats this warning as an error. To validate a project like this
with `--strict`, define the column set on the weave instead.

Validating a thread file on its own doesn't check the column sets or source
lookups it uses, because they may come from a weave or loom. Validate the
weave or loom, or run `weevr validate` with no path, to check them.

## Variables and parameters

References to `${param.x}`, `${env.X}`, and other variables are resolved
during validation. Because validation runs without a Fabric run context:

- A declared parameter with no default and no runtime value is a **warning**
  (`P101`).
- A `${param.x}` that nothing declares, such as a template thread whose
  weave supplies it, is a **warning** (`P110`).
- `${fabric.workspace_id}`, `${fabric.lakehouse_id}`, and
  `${fabric.workspace_name}` resolve to placeholder values, so the rest of
  the file is still checked.

References must name a namespace. A bare `${x}` is an error (`P111`), and so
is an unknown namespace such as `${foo.x}` or a misspelled
`${fabric.workspce_id}` (`P112`).

### Params at validate time

A param with no value doesn't stop validation. `validate` reports the warning,
then checks the file again with a placeholder for that param:
`<param.NAME>` for a string, `0` for an int, and a value of the declared type
for the others. Later problems in the file, and the plan-time checks for its
weave or loom, are still reported.

Pass real values with `--param`:

```bash
weevr validate --param region=eu --param run_date=2024-01-01
```

Each value is checked against the param's declared type. A value goes only to
the files that declare or use that param; a name nothing uses is reported as
`CLI104`, which usually means a typo. A value a message would quote is shown
as `<value>` (values of three characters or more).

`weevr list --format params` shows every param, its type and default, and the
file it's declared in. Use `--strict` in CI to treat the missing-value
warnings as errors.

## Orphan detection

`weevr validate` and `weevr list` also check for **orphans** — thread and
weave files that exist in the project but are not referenced by anything.
Orphan detection is a warning, not an error: it helps you spot dead files
without blocking validation.

- **Threads** are expected to be referenced by at least one weave.
- **Weaves** are expected to be referenced by at least one loom, by path or
  by name.
- **Looms** are top-level entry points and are never considered orphans.
- **Warps** are standalone schema contracts and are never considered orphans.

Orphans are still reported when other files in the project fail validation.
If you intentionally keep scratch or draft files in the project, add them to
a project-wide ignore file so they don't appear as orphans. See
[Configuration › Ignore files](../configuration/index.md#ignore-files).

## Explicit path bypass

When you pass a specific file or directory to `weevr validate` on the
command line, the ignore filter does not apply:

```bash
# Full-project scan — obeys .weevr/ignore
weevr validate

# Explicit path — validates the file regardless of ignore rules
weevr validate scratch/draft.thread
```

This applies only to the ignore filter. Reference rules apply in both cases,
and a targeted weave or loom still loads and checks the files it references.
