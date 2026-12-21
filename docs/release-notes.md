# Release Notes

## 3.0.0-alpha.5 (pre-release)

- **Requires weevr-core 2.0.0a4.** weevr-core 2.0.0a4 applies the `telemetry:` block, so a
  `telemetry.level` or `telemetry.spans` that `weevr migrate` wrote now takes effect when the
  project runs.
- **Info diagnostics and connection codes.** An info diagnostic from weevr-core is now shown as
  `info`, not as a warning: it is counted under `info` in the summary and in `--json` (a new
  `info` key), and never fails `validate`, `--strict` or pre-deploy validation. Connection
  problems from weevr-core's connection registry show with their codes, such as `R201`,
  `R206` and `R207`; a thread no weave loads now reports `R206` too. See
  [Connection codes](cli/diagnostics.md#connection-codes).
- **Telemetry blocks are checked.** `validate` warns with `C494` when a thread or weave sets a
  telemetry option that only the run's root applies, and accepts the `eventhouse` and `otlp`
  sink types. See [Telemetry settings](cli/diagnostics.md#telemetry-settings).

## 3.0.0-alpha.4 (pre-release)

- **Breaking: `.weevr/deploy-ignore` is no longer read.** While the file exists,
  `weevr deploy` and `weevr status` exit 1 with `deploy_ignore_removed`; move its patterns
  into `.weevr/ignore` or `.weevrignore` and delete it. `validate` and `list` print a
  notice and pass as before. See
  [`.weevr/deploy-ignore` (removed)](configuration/index.md#weevrdeploy-ignore-removed).
- **`schema:` in `cli.yaml` is ignored without a warning**, and a plugin may now be named
  `schema`. `migrate` is now a reserved plugin name, like the other built-in commands.
- **Threads no weave loads show their load warnings.** A thread that `validate` checks
  without a weave or loom around it (an orphan, a thread you validate on its own, or one
  whose weave fails to load) now reports its load warnings, such as `C483`, `C484` and
  `C491`, on its file. Only the thread's own configuration warnings (`C` codes) show this
  way; params and lookups it gets from a weave are not checked on a thread loaded alone.
  Threads under a weave report their warnings once, as before. With `--strict`
  these warnings are errors, so a project that passed `validate --strict` can now fail.

## 3.0.0-alpha.3 (pre-release)

- **`weevr migrate` converts a weevr 1.x project to weevr 2.0.** It rewrites the project in
  place following weevr's migration rules, line by line, so comments, key order and quoting
  stay and the change reviews as a small diff. `--diff` previews, `--check` exits 1 while
  anything is left to migrate, and it writes only in a git work tree with nothing
  uncommitted unless you pass `--force`. The report lists each reference it gave a
  namespace and each document it left as 1.x (codes `CLI201`–`CLI207`); it exits 1 when a
  document was left as 1.x. A weevr 1.x project's `v1_project` error now points to it. See
  [Migrating from weevr 1.x](guides/migrating-from-v1.md).
- **Load warnings land on the file that holds the thread.** `validate` reports a warning
  about one thread, such as `C484` (inclusive watermark with `write.mode: append`) or
  `C491` (thread-level `execution:`), once, on that thread's file. Before, `C484` also
  appeared on each weave that references the thread, and `C491` appeared only on the
  weave. A thread defined inline in a weave keeps its warnings on the weave file.
- **A required param with no value no longer hides the rest of the project.** Before, a
  required param in `weevr.yaml` without a default stopped every file at load, so
  `validate` passed without checking anything else. Now `validate` warns once per param
  and checks the files with a placeholder value. A project that passed before may now
  report errors that were hidden. Template threads whose params a weave supplies are
  checked the same way, and `list --format dag` plans these projects too.
- **`validate --param NAME=VALUE`.** Gives a param a value for the check. A name no
  checked file uses is reported as `CLI104`. A value is shown as `<value>` wherever a
  message would include it.
- **`list --format params`.** Lists the params each thread, weave and loom takes, with
  type, default, where each is declared, and which ones a caller must supply.

## 3.0.0-alpha.2 (pre-release)

weevr 2.0 projects, from the project root to new files.

- **`weevr.yaml` marks a project.** Every command uses the nearest folder holding
  `weevr.yaml`, whatever it is named; the `.weevr` suffix is now only `weevr init`'s
  default. `.weevr/cli.yaml` is optional and holds only CLI settings.
- **weevr 1.x projects stop with a pointer.** In a `.weevr` folder with `.weevr/cli.yaml`
  and no `weevr.yaml`, `validate`, `list`, `status`, `deploy` and `init .` exit with the
  error code `v1_project`. Use weevr-cli 2.0.x for those projects until `weevr migrate`
  ships.
- **`weevr init`** writes `weevr.yaml` (a new project `id` and a `name` made from the folder
  name, e.g. `my-project` → `my_project`). `--project-name` sets the name; a name that isn't
  a valid schema name fails with `invalid_project_name`. `weevr init .` works in any folder.
- **New files are weevr 2.0 documents.** `weevr new` templates and the `--examples` files
  declare `kind:` and `config_version: "2.0"`.
- **Documents are found by `kind`.** `validate` and `list` read what each file declares, so
  a `.yaml` file with a known `kind` counts, and `weevr.yaml` is checked too. Folders whose
  name starts with `.` are skipped.
- **Deploy without `cli.yaml`.** `status` and `deploy` accept `--workspace-id` with
  `--lakehouse-id` or `--lakehouse-name` when the project has no `cli.yaml`; with neither
  they fail with `no_target`. The remote folder is still named after the local project
  folder.
- **`cli.yaml` with no settings counts as none.** The file `weevr init` writes has its
  settings commented out; it no longer fails `status` and `deploy` with `config_invalid`.
  `weevr init` keeps an existing `.weevr/cli.yaml` and adds only `weevr.yaml`.
- **Loading a project from a plain folder.** weevr finds a project by name only in a
  `.weevr` folder. When the project folder has no `.weevr` suffix, `deploy` and `status`
  now print a note with the path to load it by in a Fabric notebook.
- **No stray warning on fresh projects.** `validate` (and `deploy`'s pre-deploy check) no
  longer warns that a `fabric` runtime parameter is unused. `${fabric.workspace_id}`,
  `${fabric.lakehouse_id}` and `${fabric.workspace_name}` resolve to placeholders again.
- **`validate` reports coded diagnostics.** Every problem has a stable code (weevr-core's,
  such as `C103`, or the CLI's own `CLI101`–`CLI103`), with its line, column and a hint when
  weevr-core gives one. `--json` issues gain `code`, `name`, `line`, `column`, `pointer`,
  `hint` and `docs_url`; the existing keys are unchanged. The text output is one line per
  issue instead of a table. See [Validation Output](cli/diagnostics.md).
- **`validate`, pre-deploy validation and `weevr list --format dag` work with weevr 2.0
  documents.**

## 3.0.0-alpha.1 (pre-release)

The first pre-release of weevr-cli 3.0, built on the weevr 2.0 pre-release
(weevr-core `2.0.0a3`). It is published so weevr 2.0 can be tried with the CLI
early; it is not ready for production projects.

- **Python 3.12 or later.** Python 3.11 is no longer supported on this line.
- **Install explicitly:** `pip install --pre weevr-cli`, or pin
  `weevr-cli==3.0.0a1`. Without `--pre`, pip on Python 3.12+ picks an old 1.x
  release instead.
- **Known not to work yet** with weevr 2.0 documents: `weevr validate`, the
  plan checks it runs, `weevr list --format dag`, the templates `weevr init`
  and `weevr new` write (they are 1.x documents), and pre-deploy validation in
  `weevr deploy` (use `--skip-validation`). The example files from
  `weevr init --examples` are 1.x documents too. Support lands in later alphas.

weevr-cli 2.0.x continues for weevr 1.x on Python 3.11, released from the
`2.x` branch.

## 2.0.4 — Validation with weevr-core 1.21

The CLI now requires weevr-core 1.21.2 or later. weevr-core 1.21 checks more
at load time, so `weevr validate` may report errors it didn't before:

- A `row_count_delta` quality gate in `pre_steps`. It compares against the row
  count taken before the threads run, so it only ever worked in `post_steps`.
  Move it there, or use `check: row_count` for absolute bounds in a pre-step.
- A rename step that uses a column set no visible scope defines.

Messages from these checks no longer start with `Value error, `.

A project that defines a column set on its loom no longer fails validation.
weevr-core loads each weave on its own, so the weave can't see the loom's set;
when a loom that references the weave defines the set, `weevr validate`
reports a **warning** on the weave naming the loom. With no such loom it stays
an error. `--strict` (and `weevr deploy --strict-validation`) turns this
warning into an error, so CI runs that use it fail on a project that keeps
column sets on a loom. Move the set to the weave to keep them passing.

## 2.0.3 — Stricter validation with weevr-core 1.20.5

The CLI now requires weevr-core 1.20.5 or later. Rules added in weevr-core
1.20.4 make these configs fail to load, so a project that passed
`weevr validate` before may now report errors:

- `target.warp` names an explicit warp that can't be found.
- `load.mode: incremental_watermark` has a `dedup` on the primary source whose
  `order_by` isn't `<watermark_column> DESC`.
- `source.dedup` is set on a primary source with `load.mode: cdc`.
- `target.dimension` is used with `load.mode: cdc`.
- `foreach` appears inside `with.<name>.steps`.
- A thread loaded through a weave or loom has a source `lookup` that no visible
  scope defines.

`write.mode: merge` under `target.dimension` was already rejected; it now gets
the same message as the other write modes.

Validating a thread file on its own doesn't check its source lookups, because
the lookup may come from a weave or loom. Validate the weave or loom, or run
`weevr validate` with no path, to check them.

## Upgrading to 2.0

Version 2.0 replaces the CLI's own validation with
[weevr-core](https://pypi.org/project/weevr-core/), the loader and planner the
weevr engine runs in Fabric. `weevr validate` now accepts exactly what the
engine accepts.

### Breaking changes

- **Python 3.11 only.** weevr-core targets Fabric Runtime 1.3, so Python 3.12
  is no longer supported.
- **`weevr schema` is removed.** There are no bundled schemas to show or
  update; validation follows the installed weevr-core version.
- **Local schema overrides in `.weevr/schemas/` are no longer used.**
- **`schema.version` in `cli.yaml` is ignored** and prints a deprecation
  warning. It will be removed in 3.0.
- **Validation is stricter.** Files are now checked for parameters,
  variables, inheritance, model rules, and the engine's plan-time rules
  (dependency cycles, unordered writers of one target, incremental load
  conflicts). Projects that passed 1.x validation may now report errors the
  engine would have raised in Fabric.
- **Leading-slash refs are rejected.** `ref: /staging.weave` resolves outside
  the project root in the engine; write `ref: staging.weave`.
- **Validation messages have changed.** They now come from weevr-core. The
  `--json` output keeps the same fields.

### Migration steps

1. Use a Python 3.11 environment and reinstall the CLI:
   `uv tool install --python 3.11 weevr-cli`.
2. Delete the `schema:` section from `.weevr/cli.yaml`, and any
   `.weevr/schemas/` directory.
3. Replace `weevr schema version` in scripts with `weevr --version`, which
   shows the weevr-core version. Upgrade weevr-core to validate against a
   newer weevr release.
4. Remove any leading `/` from `ref:` values.
5. Run `weevr validate` and fix what it reports. Missing runtime parameters
   are warnings; use `--strict` in CI if you want them to fail the build.

--8<-- "CHANGELOG.md:2"
