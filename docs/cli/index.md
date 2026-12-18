# CLI Reference

Complete reference for all weevr commands and flags.

**Global flags** available on every command:

- `--json` — output in JSON format for machine consumption
- `--version` / `-v` — show version and exit

`weevr validate` reports each problem with a stable code; see
[Validation Output](diagnostics.md) for the text and JSON formats and the CLI's own codes.

Params with no value get a placeholder at validate time, so the whole project is still
checked. Give real values with `--param`, repeated once per param:

```bash
weevr validate --param region=eu --param batch=7
```

A value is used only by the files that declare or use that param. A name no checked file
knows is reported as `CLI104`. Where a message would include a value, such as a date that
doesn't parse, it shows `<value>` instead. Masking matches the value anywhere in the text, so
`--param env=dev` also masks the `dev` in "device"; values shorter than three characters are
not masked.

To see which params each thread, weave and loom takes, where each is declared, and which
ones a caller must supply:

```bash
weevr list --format params
weevr --json list --format params
```

`weevr migrate` converts a weevr 1.x project to weevr 2.0 in place; see
[Migrating from weevr 1.x](../guides/migrating-from-v1.md) for the workflow and the report:

```bash
weevr migrate --diff                    # print the changes, write nothing
weevr migrate                           # rewrite the project you are in
weevr migrate --check                   # exit 1 while anything is left to migrate
weevr migrate path/to/old.weevr --force # write even outside git or with uncommitted changes
```

::: mkdocs-click
    :module: weevr_cli._cli_click
    :command: click_app
    :prog_name: weevr
    :depth: 2
