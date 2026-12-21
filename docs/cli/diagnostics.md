# Validation Output

`weevr validate` reports every problem as an **issue** with a stable code. Problems weevr-core
finds while loading a file keep weevr-core's code (for example `C103` or `P101`), listed in
weevr's [diagnostics reference](https://ardent-data.github.io/weevr/latest/reference/diagnostics/).
Checks only the CLI makes have codes of their own, starting with `CLI`. A code never changes
meaning; the message text may.

## Text output

Issues are grouped by file, one line each: line and column (`-:-` when unknown), severity,
code and name, and the message. A hint, when there is one, follows on its own line.

```
staging/orphan.thread
  3:10  warning  P101 missing-required-parameter  Required parameter 'd' is missing (no runtime value and no default)
        hint: Pass a value for 'd' at run time, or give it a default.
   -:-  warning  CLI101 orphaned-file  Orphaned file: not referenced by any weave or loom

staging/stg_customers.thread
  31:3  error    C103 invalid-value  Input should be 'auto' or 'explicit'

5 files checked, 1 errors, 2 warnings
```

The summary adds an info count (`, 1 info`) when there are info issues.

## JSON output

`weevr --json validate` prints a summary and the issues:

```json
{
  "valid": false,
  "errors": 1,
  "warnings": 0,
  "info": 0,
  "files_checked": 5,
  "issues": [
    {
      "severity": "error",
      "file": "staging/stg_customers.thread",
      "message": "Input should be 'auto' or 'explicit'",
      "location": "target.mapping_mode",
      "code": "C103",
      "name": "invalid-value",
      "line": 31,
      "column": 3,
      "pointer": "/target/mapping_mode",
      "hint": null,
      "docs_url": "https://ardent-data.github.io/weevr/latest/reference/diagnostics/#c103"
    }
  ]
}
```

| Key | Meaning |
|---|---|
| `severity` | `error`, `warning` or `info`. Only errors fail `validate`; `--strict` turns warnings into errors and leaves `info` as it is. |
| `file` | The file the problem is in, relative to the project root. |
| `message` | What is wrong. Wording may change between releases; match on `code`. |
| `location` | The value's path in the file, dotted (`target.mapping_mode`), or `null`. |
| `code` | The stable code. |
| `name` | The code's kebab-case name. |
| `line`, `column` | 1-based position in `file`, or `null` when unknown. |
| `pointer` | The value's JSON pointer in `file` (`/target/mapping_mode`), or `null`. |
| `hint` | What to change, or `null`. |
| `docs_url` | Where the code is documented. |

To list only one kind of problem, filter on the code:

```bash
weevr --json validate | jq '.issues[] | select(.code == "P101")'
```

The top-level `errors`, `warnings` and `info` keys count the issues of each severity.

## Connection codes

weevr-core reports connection problems with `R2xx` codes, for example `R201` (a source or target
names a connection no scope declares), `R206` (a target or export path in `/lakehouse/` mount
form) and `R207` (a connection mixes a name and a GUID). For now they come with their file but
no line or pointer, so the text output shows `-:-` for them. A thread no weave or loom loads
reports `R206` from its own file; `R202` (a connection the thread doesn't declare) is not shown
for it, since the weave it runs under may declare that connection.

## Telemetry settings

A run applies telemetry settings only from the config it runs (and the project), so weevr-core
warns with `C494` (`telemetry-setting-ignored`) when a config below the run's root sets one: a
thread's `telemetry.level` under a weave, a weave's `telemetry.redact` under a loom, or
`telemetry.sinks` anywhere but the root. The warning is on the thread or weave that sets it,
without a line. A thread or weave validated on its own is the run's root, so it gets none.

The `execution.log_level` and `execution.trace` keys of weevr 1.x fail with `C112`
(`renamed-key`), which names the `telemetry:` key each became (`telemetry.level`,
`telemetry.spans`). `weevr migrate` moves them for a 1.x project.

## Warnings that are errors at run time

Validation runs without a Fabric run context, so two of weevr-core's errors are reported as
warnings: `P101` (a declared parameter has no value and no default) and `P110` (a variable
nothing resolves yet). Use `--strict` to fail on them.

Neither warning stops the check. `validate` reports it and loads the file again with a
placeholder value for that param (`<param.region>` for a string, `0` for an int, and so on),
so the rest of the file and the plan-time checks for its weave or loom still run. Each
missing param is reported once, on the file that declares it (`weevr.yaml` for a project
param) or, for `P110`, at the reference. Give real values with `--param NAME=VALUE`; a
value of the wrong type is a `P102` error.

## CLI codes

### CLI101

`orphaned-file` · warning. A thread or weave that no weave or loom references. It is still
validated; nothing will run it.

### CLI102

`column-set-from-loom` · warning. A weave's thread uses a column set that only a loom running
the weave defines. The weave is valid in that loom but fails on its own (weevr-core reports
`R124` for it). The message names the looms.

### CLI103

`file-not-loadable` · error. weevr-core could not load the file and gave no diagnostic for it,
for example an internal error while reading it. The message has the details.


### CLI104

`unused-param` · warning. A value given with `--param` that no checked file declares or uses,
often a misspelled name. The message names the param, never its value.

### CLI201

`left-as-version-one` · error. `weevr migrate` found a weevr 1.x document it could not convert safely, so
the file is left exactly as it was. The message says why: for example a root written in flow
style (`{...}`) or JSON, a key the rules edit written in quotes, a `config_version` somewhere
the rules don't update, or an alias that refers to itself. weevr 2 won't load the file until it is converted by hand; the hint
says what to change. `migrate` exits 1 while any document is left as v1.

### CLI202

`fallback-param` · warning. A bare reference such as `${run_date}` matched no param declared in
its scope chain (the file, then the weaves and looms above it), no `defaults:` key, and no
Fabric key, so migrate made it `${param.run_date}`. In weevr 1.x only a run's parameters could
fill it, and a run that supplies it still does. Declare it in a `params:` block so the load
knows about it; until then weevr 2 warns `P120`.

### CLI203

`weave-not-found` · warning. A loom names a weave (`- dims`, or `- name: dims` with nothing but
a `condition`) and there is no `dims.weave` at the project root, so migrate can't turn the
entry into `ref: dims.weave`. weevr 1.x couldn't load it either. Fix the name, or add
`ref:` with the weave's path.

### CLI204

`flow-style-entry` · warning. A loom's weave entry is written in flow style (`weaves: [dims]` or
`- {name: dims}`), which migrate doesn't edit. weevr 2 needs `ref:` for a weave in its own
file: write the entry in block style and run migrate again, or change it to `ref: dims.weave`.

### CLI205

`inline-weave-shadows-file` · warning. An inline weave in a loom has the same name as a weave
file at the project root. weevr 1.x loaded the file instead of the inline body; weevr 2 always
uses the inline body. Check which one you mean, and remove the other or use `ref:`.

### CLI206

`root-type-param` · warning. A migrated document has a root `type:` whose value names no
document kind, so migrate kept it (in a params file it is an ordinary parameter). weevr 2
rejects a root `type` key in every kind: rename it.

### CLI207

`undetected-yaml` · warning. A `.yaml` or `.yml` file is a weevr 1.x document, but its root
keys don't say which kind it is, so migrate left it as it was. weevr 1.x couldn't load it
either; add a `kind:` or remove the file.
