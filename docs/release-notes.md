# Release Notes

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
