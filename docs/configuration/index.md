# Configuration

A weevr project is the folder that holds `weevr.yaml` (`kind: project`); every command
uses the nearest `weevr.yaml` at or above the folder it runs in. The folder's name doesn't
matter — the `.weevr` suffix `weevr init` adds is a convention.

The CLI's own settings live in the `.weevr/` directory at the project root. Both files are
optional.

## `.weevr/cli.yaml`

This is the CLI's settings file, created by `weevr init` (with its settings commented out).
It defines deploy targets. A file with no settings counts as no file. Without
it, `weevr status` and `weevr deploy` take the target from `--workspace-id` with
`--lakehouse-id` or `--lakehouse-name`; with neither, they exit with the error code
`no_target`.

### Targets

Each target maps a name to a Fabric Lakehouse destination. Identify the lakehouse with **either** `lakehouse_id` (a GUID — recommended) **or** `lakehouse_name` (the friendly display name). Exactly one of the two is required per target.

```yaml
targets:
  dev:
    workspace_id: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
    lakehouse_id: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
    path_prefix: "weevr"
  prod:
    workspace_id: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
    lakehouse_name: "MyLakehouse"
```

| Field | Required | Description |
|---|---|---|
| `workspace_id` | Yes | Fabric workspace GUID |
| `lakehouse_id` | One of | Fabric Lakehouse GUID. Mutually exclusive with `lakehouse_name`. |
| `lakehouse_name` | One of | Fabric Lakehouse friendly display name. The `.Lakehouse` suffix is appended automatically if you omit it. Mutually exclusive with `lakehouse_id`. |
| `path_prefix` | No | Optional namespace prepended before the project folder in remote paths (e.g., `weevr`) |

!!! note "When to use `lakehouse_name`"
    Prefer `lakehouse_id` (GUID). Use `lakehouse_name` only if your tenant supports friendly-name lookup for the target workspace. Some tenants reject GUID-style identifiers carrying the `.Lakehouse` suffix with `FriendlyNameSupportDisabled`; the CLI handles this by sending bare GUIDs and only attaching `.Lakehouse` to friendly names.

### Remote Path Structure

The CLI automatically includes the project folder name (e.g., `my-project.weevr`) in all remote paths. The full remote base path is:

```
Files/{path_prefix}/{project_folder}/
```

For example, with `path_prefix: "weevr"` and a project directory named `my-project.weevr`, the file `staging/stg_customers.thread` deploys to:

```
Files/weevr/my-project.weevr/staging/stg_customers.thread
```

If `path_prefix` is omitted, the project folder sits directly under `Files/`:

```
Files/my-project.weevr/staging/stg_customers.thread
```

The remote folder is named after your local project folder, so a project in a folder named
`demo` deploys to `Files/demo/`. The weevr engine finds the project on the Lakehouse by its
`weevr.yaml`, not by the folder name.

### Default Target

Set a default so you don't need `--target` on every command:

```yaml
default_target: dev
```

When no `--target` flag is provided and no `default_target` is set, `weevr status` and `weevr deploy` exit with the error code `no_target`. Pass `--target`, set `default_target` in `cli.yaml`, or give the target with `--workspace-id` and `--lakehouse-id` (or `--lakehouse-name`).

### Schema Settings (removed)

The `schema:` section is no longer used. Validation comes from the installed `weevr-core`
package; to validate against a newer weevr release, upgrade it:

```bash
pip install --upgrade weevr-core
```

A `cli.yaml` that still has a `schema:` section loads as before, and the section is
ignored. You can delete it.

### Complete Example

```yaml
# weevr CLI configuration

targets:
  dev:
    workspace_id: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
    lakehouse_id: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
    path_prefix: "weevr"
  staging:
    workspace_id: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
    lakehouse_id: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
    path_prefix: "weevr"
  prod:
    # This target uses a friendly name instead of a GUID.
    workspace_id: "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
    lakehouse_name: "MyProdLakehouse"

default_target: dev
```

## Flag Override Precedence

CLI flags override config file values. The resolution order (highest to lowest priority):

1. **CLI flags** — `--workspace-id` together with **either** `--lakehouse-id` (GUID) **or** `--lakehouse-name` (friendly display name). The two lakehouse flags are mutually exclusive.
2. **Named or default target** — `--target <name>` selects a target from config; if omitted, `default_target` is used

The `--path-prefix` flag can be combined with either approach to override just the path prefix. The project folder name is always appended after the prefix automatically.

This makes CI/CD pipelines straightforward — inject identifiers from pipeline variables:

```bash
# GUID-based (recommended)
weevr deploy --workspace-id "$WORKSPACE_ID" --lakehouse-id "$LAKEHOUSE_ID"

# Or, on tenants where friendly-name lookup is enabled
weevr deploy --workspace-id "$WORKSPACE_ID" --lakehouse-name "$LAKEHOUSE_NAME"
```

## Ignore files

Project-wide ignore patterns control which files weevr considers part of the project. Ignored files are skipped by `weevr validate`, `weevr list`, `weevr status`, and `weevr deploy` alike — useful for scratch folders, drafts, and editor backups that should never be validated or deployed.

Two locations are supported. Both are optional, both use gitignore-style pattern syntax, and patterns from both are unioned:

| Location | Notes |
|---|---|
| `.weevr/ignore` | Lives alongside other weevr config (`cli.yaml`). Recommended primary location. |
| `.weevrignore` (project root) | Familiar gitignore-style location. Use whichever you prefer — or both. |

### Format

- One pattern per line
- Lines starting with `#` are comments
- Blank lines are ignored
- Patterns follow gitignore glob syntax (directory suffix `/`, wildcards, `!` for re-include, etc.)

### Example

```gitignore
# Scratch folder for in-progress work
scratch/

# Drafts
*.draft.thread
*.draft.weave

# Editor backups
*~
.DS_Store
```

If neither file exists, nothing is excluded.

### Explicit-path bypass

When you pass a specific file or directory to `weevr validate <path>`, the ignore filter is bypassed for that target. The reasoning: if you asked for a file by name, you meant it. The full-project scan (no path argument) honors the ignore filter.

### `.weevr/deploy-ignore` (removed)

`.weevr/deploy-ignore` was a deploy-only ignore file. It is no longer read. While it
exists, `weevr deploy` and `weevr status` refuse to run and exit 1 with the error code
`deploy_ignore_removed`, so files it used to exclude are never uploaded without notice.
They refuse before resolving the target or authenticating, also with `--dry-run`.

To fix it, move the file's patterns into `.weevr/ignore` (or `.weevrignore`) and delete
the file. Patterns there apply to every command, so `weevr validate` and `weevr list` skip
those files too.

`weevr validate` and `weevr list` print a one-line notice while the file exists, and their
exit codes don't change. The notice is not printed in `--json` mode. The file itself is
never uploaded.
