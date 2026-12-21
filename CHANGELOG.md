# Changelog

## [3.0.0-alpha.5](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v3.0.0-alpha.4...weevr-cli-v3.0.0-alpha.5) (2026-12-21)


### Features

* **validate:** report info diagnostics and connection codes ([#103](https://github.com/ardent-data/weevr-cli/issues/103)) ([0cc79f4](https://github.com/ardent-data/weevr-cli/commit/0cc79f4b5ac46f3f1791cb68867fea4bdf1244a9))


### Bug Fixes

* **deps:** require weevr-core 2.0.0a4 ([#101](https://github.com/ardent-data/weevr-cli/issues/101)) ([d56ea33](https://github.com/ardent-data/weevr-cli/commit/d56ea3396447fbf193a2b0ef04b610b3a431cff0))

## [3.0.0-alpha.4](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v3.0.0-alpha.3...weevr-cli-v3.0.0-alpha.4) (2026-12-19)


### ⚠ BREAKING CHANGES

* **cli:** remove deprecated deploy-ignore and schema settings ([#98](https://github.com/ardent-data/weevr-cli/issues/98))

### Features

* **cli:** remove deprecated deploy-ignore and schema settings ([#98](https://github.com/ardent-data/weevr-cli/issues/98)) ([4f62c5b](https://github.com/ardent-data/weevr-cli/commit/4f62c5be63ec061b47f049691a15f6812cdbbb2a))


### Bug Fixes

* **validate:** report load warnings for threads no weave loads ([#96](https://github.com/ardent-data/weevr-cli/issues/96)) ([90ebacb](https://github.com/ardent-data/weevr-cli/commit/90ebacb797979b46f40bb7cf300937a93f7e5119))

## [3.0.0-alpha.3](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v3.0.0-alpha.2...weevr-cli-v3.0.0-alpha.3) (2026-12-19)


### Features

* **migrate:** convert weevr 1.x projects to 2.0 ([#95](https://github.com/ardent-data/weevr-cli/issues/95)) ([b8e234c](https://github.com/ardent-data/weevr-cli/commit/b8e234c8dec11131a2a5a9f22b37106fe9e721a2))
* **validate:** check projects whose params have no value ([#94](https://github.com/ardent-data/weevr-cli/issues/94)) ([f475acc](https://github.com/ardent-data/weevr-cli/commit/f475accc4e8ba08ad59f6fd84ed4396406cea7c5))


### Bug Fixes

* **validate:** report load warnings once, on the file that holds them ([#92](https://github.com/ardent-data/weevr-cli/issues/92)) ([661392b](https://github.com/ardent-data/weevr-cli/commit/661392bcf031f9956b60e049e3fb280f7f1b64c4))

## [3.0.0-alpha.2](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v3.0.0-alpha.1...weevr-cli-v3.0.0-alpha.2) (2026-12-17)


### ⚠ BREAKING CHANGES

* **cli:** root projects at weevr.yaml and write v2 documents ([#85](https://github.com/ardent-data/weevr-cli/issues/85))

### Features

* **cli:** root projects at weevr.yaml and write v2 documents ([#85](https://github.com/ardent-data/weevr-cli/issues/85)) ([c06a6f6](https://github.com/ardent-data/weevr-cli/commit/c06a6f61e4c3bb43a2d8472029d1dff4c996d5fc))
* **validate:** report weevr-core diagnostics with codes and locations ([#91](https://github.com/ardent-data/weevr-cli/issues/91)) ([ad8b922](https://github.com/ardent-data/weevr-cli/commit/ad8b92228b3eafcc3a3295d423491891bbb6bce4))


### Bug Fixes

* **deploy:** say how to load a project whose folder lacks .weevr ([#89](https://github.com/ardent-data/weevr-cli/issues/89)) ([959a98e](https://github.com/ardent-data/weevr-cli/commit/959a98e00081482635144398486417c3b4077b31))
* **validate:** pass Fabric placeholders as the Fabric context ([#88](https://github.com/ardent-data/weevr-cli/issues/88)) ([e26e9c3](https://github.com/ardent-data/weevr-cli/commit/e26e9c3a9e4fd80da01396a967cf9e4564d48315))

## [3.0.0-alpha.1](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v2.0.4...weevr-cli-v3.0.0-alpha.1) (2026-12-10)


### ⚠ BREAKING CHANGES

* **deps:** move to weevr-core 2.x and Python 3.12 ([#78](https://github.com/ardent-data/weevr-cli/issues/78))

### Features

* **deps:** move to weevr-core 2.x and Python 3.12 ([#78](https://github.com/ardent-data/weevr-cli/issues/78)) ([eef8d63](https://github.com/ardent-data/weevr-cli/commit/eef8d6324525a4ca431301c3da55d5dcd029525d))

## [2.0.4](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v2.0.3...weevr-cli-v2.0.4) (2026-12-10)


### Bug Fixes

* **validate:** handle weevr-core 1.21 column sets and messages ([#75](https://github.com/ardent-data/weevr-cli/issues/75)) ([067f372](https://github.com/ardent-data/weevr-cli/commit/067f37260edef8b0ed35f5b9d7beac1e9c95fdb4))

## [2.0.3](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v2.0.2...weevr-cli-v2.0.3) (2026-11-01)


### Bug Fixes

* **deps:** require weevr-core 1.20.5 ([#66](https://github.com/ardent-data/weevr-cli/issues/66)) ([02f7279](https://github.com/ardent-data/weevr-cli/commit/02f727922f2968090e3e28e35126803db85e6287))

## [2.0.2](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v2.0.1...weevr-cli-v2.0.2) (2026-10-26)


### Bug Fixes

* **deps:** require weevr-core 1.20.2 ([#63](https://github.com/ardent-data/weevr-cli/issues/63)) ([fd53556](https://github.com/ardent-data/weevr-cli/commit/fd53556320abda4e7aeac12796e8e1afbf7628b5))

## [2.0.1](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v2.0.0...weevr-cli-v2.0.1) (2026-10-23)


### Bug Fixes

* **build:** update package status and license metadata ([#61](https://github.com/ardent-data/weevr-cli/issues/61)) ([32f701d](https://github.com/ardent-data/weevr-cli/commit/32f701df69ec660266f985d8b17f3a628914e96b))

## [2.0.0](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.2.4...weevr-cli-v2.0.0) (2026-10-23)


### ⚠ BREAKING CHANGES

* **validate:** drops Python 3.12; removes weevr schema and .weevr/schemas overrides; ignores schema.version in cli.yaml; validation is stricter and messages come from weevr-core.

### Features

* **validate:** replace validation engine with weevr-core ([#59](https://github.com/ardent-data/weevr-cli/issues/59)) ([7e7db88](https://github.com/ardent-data/weevr-cli/commit/7e7db88bc8ab5e5c2ce452223ecafa4e5f4fc6af))

## [1.2.4](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.2.3...weevr-cli-v1.2.4) (2026-05-28)


### Bug Fixes

* **deploy:** detect same-size content changes via content_md5 ([#49](https://github.com/ardent-data/weevr-cli/issues/49)) ([3dff4e7](https://github.com/ardent-data/weevr-cli/commit/3dff4e736f46b870bd01053d7c1f2c1470a5cabe))

## [1.2.3](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.2.2...weevr-cli-v1.2.3) (2026-04-08)


### Bug Fixes

* **deploy:** bootstrap first deploy on empty Lakehouse ([#44](https://github.com/ardent-data/weevr-cli/issues/44)) ([443dc32](https://github.com/ardent-data/weevr-cli/commit/443dc32fab0e46e0dd0534ebc5a5d1946e7d9904))

## [1.2.2](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.2.1...weevr-cli-v1.2.2) (2026-04-08)


### Bug Fixes

* **deploy:** handle GUID lakehouses without friendly-name lookup ([#42](https://github.com/ardent-data/weevr-cli/issues/42)) ([cb9388b](https://github.com/ardent-data/weevr-cli/commit/cb9388bb40b6970ab29c4f1c0aadba43d03db0d1))

## [1.2.1](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.2.0...weevr-cli-v1.2.1) (2026-04-07)


### Bug Fixes

* **schema:** update bundled schemas to weevr engine v1.16 ([#40](https://github.com/ardent-data/weevr-cli/issues/40)) ([1415ffe](https://github.com/ardent-data/weevr-cli/commit/1415ffe8e59462db00240b0d820835c73b02841c))

## [1.2.0](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.1.4...weevr-cli-v1.2.0) (2026-04-07)

This release introduces **project-wide ignore files**. A new `.weevr/ignore`
file — or equivalently a `.weevrignore` at the project root — lets you exclude
scratch folders, drafts, editor backups, and anything else you don't want the
CLI to treat as part of your project. The patterns apply to every command that
walks the project tree: `weevr validate`, `weevr list`, `weevr deploy`, and
`weevr status`. Both files use gitignore-style syntax and are optional; when
both exist, their patterns are unioned with no precedence ordering.

The problem this solves is small but sharp. Until now, the only ignore
mechanism was `.weevr/deploy-ignore`, which only affected `deploy` and
`status`. A `scratch/` folder with half-finished drafts or deliberately broken
YAML would be picked up by `weevr validate`, flagged as orphans by
`weevr list`, and could even fail validation outright — and there was no way
to say "this folder is not part of the project" without literally deleting
the files. Now you can:

```gitignore
# .weevr/ignore

# Scratch folder for in-progress work
scratch/

# Drafts and experiments
*.draft.thread
*.draft.weave

# Editor backups
*~
.DS_Store
```

Or, if you prefer the convention familiar from `.gitignore` and
`.dockerignore`, the same file can live at the project root as
`.weevrignore`. Use whichever location you prefer — or both, if you want to
keep personal patterns separate from shared ones.

**Explicit target paths bypass the ignore filter.** If you pass a specific
file or directory to `weevr validate` on the command line, it is validated
regardless of ignore patterns:

```bash
# Full-project scan — scratch/ is excluded by the ignore file
weevr validate

# Explicit path — bypasses the ignore filter, validates scratch/draft.thread
weevr validate scratch/draft.thread

# Same rule applies to directory targets
weevr validate scratch/
```

The rule is simple: if you named it on the command line, you meant it. The
ignore filter applies only to the implicit full-project scan.

**`.weevr/deploy-ignore` is deprecated** and scheduled for removal in **v1.3.0**.
It is still honored by `weevr deploy` and `weevr status` during the deprecation
window, but every command that encounters it (`validate`, `list`, `deploy`,
`status`) prints a one-line deprecation warning on stderr directing you to
migrate. The warning is suppressed in `--json` mode so automation remains
clean. To migrate, move the patterns from `.weevr/deploy-ignore` into
`.weevr/ignore` (or `.weevrignore`) and delete the old file — the contents
are identical, only the filename and scope differ.

See [Configuration › Ignore files](https://ardent-data.github.io/weevr-cli/latest/configuration/#ignore-files)
for the full reference.

### Features

* **cli:** add project-wide ignore files ([#37](https://github.com/ardent-data/weevr-cli/issues/37)) ([f69ba29](https://github.com/ardent-data/weevr-cli/commit/f69ba294124b5fd70473f73ba74be2d2a206953c))

## [1.1.4](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.1.3...weevr-cli-v1.1.4) (2026-04-07)


### Bug Fixes

* **validate:** normalize ref paths for cross-platform compatibility ([#35](https://github.com/ardent-data/weevr-cli/issues/35)) ([7b650dc](https://github.com/ardent-data/weevr-cli/commit/7b650dc129068ce4fc83dae2d131fba1ba326052))

## [1.1.3](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.1.2...weevr-cli-v1.1.3) (2026-04-07)


### Bug Fixes

* **schema:** update bundled schemas to weevr engine v1.15 ([#31](https://github.com/ardent-data/weevr-cli/issues/31)) ([0a0aa42](https://github.com/ardent-data/weevr-cli/commit/0a0aa42f43bbd0682a54c55fa8ce92a6c7d34b58))

## [1.1.2](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.1.1...weevr-cli-v1.1.2) (2026-04-07)


### Bug Fixes

* **schema:** update bundled schemas to weevr engine v1.14 ([#29](https://github.com/ardent-data/weevr-cli/issues/29)) ([2aefb30](https://github.com/ardent-data/weevr-cli/commit/2aefb30900d631c9bcc833b9cb9589e8d35107cf))

## [1.1.1](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.1.0...weevr-cli-v1.1.1) (2026-04-06)


### Bug Fixes

* **deploy:** preserve project root folder in remote paths ([#27](https://github.com/ardent-data/weevr-cli/issues/27)) ([68a65a3](https://github.com/ardent-data/weevr-cli/commit/68a65a381000370219f7cb0efa4adec6eeb6854e))

## [1.1.0](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v1.0.0...weevr-cli-v1.1.0) (2026-04-06)

This release aligns the CLI with the weevr engine v1.13 release. The headline
addition is **warp** — a new artifact type for declaring target table schema
contracts. Warp files (`.warp`) define the intended shape of a target table:
columns, types, nullability, and key metadata. They're now a first-class citizen
across the CLI: `weevr new warp` scaffolds from a template, `weevr validate`
checks them against the bundled schema, and `weevr deploy`, `weevr status`, and
`weevr list` all recognize them.

The bundled thread and weave schemas have been updated to v1.13, picking up
support for **thread parameterization** (`params` on weave thread entries) and
**instance aliasing** (`as` for reusing the same thread ref multiple times in a
weave). The default schema version in new projects is now `1.13`.

This release also fixes a validation issue where parameterized thread files
using `${param.*}` or `${env.*}` variable references in non-string fields (like
`match_keys`) were incorrectly rejected. The validator now recognizes bare
`${...}` references and skips static type checks on them, since those values are
resolved at runtime by the engine.

### Features

* **schema:** add warp artifact type and update schemas to v1.13 ([#23](https://github.com/ardent-data/weevr-cli/issues/23)) ([909b076](https://github.com/ardent-data/weevr-cli/commit/909b0762cdc5da3137fdcdc86c6f25737652b28d))


### Bug Fixes

* **validate:** skip schema type checks for bare variable references ([#25](https://github.com/ardent-data/weevr-cli/issues/25)) ([ecbb4a5](https://github.com/ardent-data/weevr-cli/commit/ecbb4a52417a672056c7708371cc3ed649b84610))

## [1.0.0](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v0.1.8...weevr-cli-v1.0.0) (2026-04-03)


### ⚠ BREAKING CHANGES

* add documentation site and prepare v1.0 release ([#19](https://github.com/ardent-data/weevr-cli/issues/19))

### Features

* add documentation site and prepare v1.0 release ([#19](https://github.com/ardent-data/weevr-cli/issues/19)) ([651ba79](https://github.com/ardent-data/weevr-cli/commit/651ba796ff945de5ba08d902ee50638656f24f71))

## [0.1.8](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v0.1.7...weevr-cli-v0.1.8) (2026-04-03)


### Features

* **cli:** add plugin system with entry-point discovery and management commands ([#18](https://github.com/ardent-data/weevr-cli/issues/18)) ([b4d84ee](https://github.com/ardent-data/weevr-cli/commit/b4d84ee3f187248fa16b69f00cfb76b2194f5a78))

## [0.1.7](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v0.1.6...weevr-cli-v0.1.7) (2026-04-03)


### Features

* add status and list commands ([#15](https://github.com/ardent-data/weevr-cli/issues/15)) ([f03cba8](https://github.com/ardent-data/weevr-cli/commit/f03cba87d65f0163b3f632960bbe0325662415d2))

## [0.1.6](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v0.1.5...weevr-cli-v0.1.6) (2026-04-03)


### Features

* **deploy:** add deploy command with OneLake sync ([#13](https://github.com/ardent-data/weevr-cli/issues/13)) ([601a63b](https://github.com/ardent-data/weevr-cli/commit/601a63bc52b4f07aaf965800e792921adcda595b))

## [0.1.5](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v0.1.4...weevr-cli-v0.1.5) (2026-04-03)


### Features

* **cli:** add validate and schema commands with JSON schema validation and ref checking ([#12](https://github.com/ardent-data/weevr-cli/issues/12)) ([8a9c94a](https://github.com/ardent-data/weevr-cli/commit/8a9c94ab41d9a9d1b47668bb1355c02de0cf0254))


### Bug Fixes

* **ci:** use frozen lockfile to tolerate Release Please version bumps ([#10](https://github.com/ardent-data/weevr-cli/issues/10)) ([d2efed5](https://github.com/ardent-data/weevr-cli/commit/d2efed529560d0aca4b23b1e32a21e32368dcab4))

## [0.1.4](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v0.1.3...weevr-cli-v0.1.4) (2026-04-03)


### Bug Fixes

* **init:** adopt .weevr project root model matching engine conventions ([#8](https://github.com/ardent-data/weevr-cli/issues/8)) ([5f089c5](https://github.com/ardent-data/weevr-cli/commit/5f089c5456cfc85e9401f3c20b803b732a7c0610))

## [0.1.3](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v0.1.2...weevr-cli-v0.1.3) (2026-04-02)


### Bug Fixes

* **templates:** align YAML with engine format and remove opinionated init structure ([#6](https://github.com/ardent-data/weevr-cli/issues/6)) ([8b651b0](https://github.com/ardent-data/weevr-cli/commit/8b651b099b3679b6120445e0d04f2205fb86c832))

## [0.1.2](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v0.1.1...weevr-cli-v0.1.2) (2026-04-02)


### Features

* add embedded YAML templates for thread, weave, and loom files ([c6803d6](https://github.com/ardent-data/weevr-cli/commit/c6803d6792ece7f7d6b06e8c0e146c096f8ca502))
* add interactive wizard to init command ([9db6cc9](https://github.com/ardent-data/weevr-cli/commit/9db6cc99fbd611ee71924e56c9e668cf84de87a7))
* **cli:** implement init and new commands with templates and interactive wizard ([b71b16b](https://github.com/ardent-data/weevr-cli/commit/b71b16b13eeaa96467c3e210f6288b5d10ff7bcb))
* implement init command with project scaffolding ([43c2ca4](https://github.com/ardent-data/weevr-cli/commit/43c2ca48dfa23d4e2c6dd4ef400672f4ad4d2a75))
* implement new command for generating weevr files ([8330864](https://github.com/ardent-data/weevr-cli/commit/83308644c985a649508fc1920ac11d27f646f126))

## [0.1.1](https://github.com/ardent-data/weevr-cli/compare/weevr-cli-v0.1.0...weevr-cli-v0.1.1) (2026-04-02)


### Features

* add AppState dataclass for Typer context ([c533363](https://github.com/ardent-data/weevr-cli/commit/c533363fcbf38b132802f10fb0b47cc704f8ace7))
* add config dataclasses and YAML loading ([dfd95a3](https://github.com/ardent-data/weevr-cli/commit/dfd95a37b9f9917bdf818e44201bc6b66b153423))
* add global --json flag, config loading, and AppState to root callback ([2273bd0](https://github.com/ardent-data/weevr-cli/commit/2273bd03bbcba15818952220d6b7150be902cc28))
* add output helpers for Rich and JSON modes ([921ee11](https://github.com/ardent-data/weevr-cli/commit/921ee1126638b9e73b17d72fb32dcac22dce3b99))
* **cli:** add CLI foundation with config loading, JSON output, and Rich diagnostics ([1c3373f](https://github.com/ardent-data/weevr-cli/commit/1c3373f3c63e1030b7c864e59999dfbec7e514cd))
* **project:** scaffold weevr-cli repository ([35d4fcd](https://github.com/ardent-data/weevr-cli/commit/35d4fcda4580454e54407a55462319015dc9eb9f))
* read version from package metadata instead of hardcoded string ([831f9f4](https://github.com/ardent-data/weevr-cli/commit/831f9f4e0d9b67960f70aea782d831da805f29e9))


### Bug Fixes

* **ci:** add contents read permission to CodeQL workflow ([a9a8707](https://github.com/ardent-data/weevr-cli/commit/a9a8707d0c4458bcc28456a8d820f4b1fa904bca))
* **ci:** commit uv.lock for reproducible CI builds ([edef632](https://github.com/ardent-data/weevr-cli/commit/edef632b4ccdd2e52b19db535f3d9e7e388004d9))


### Documentation

* recommend uv over pipx for installation ([bac8b41](https://github.com/ardent-data/weevr-cli/commit/bac8b411d06fa75836ac7e586da224863f5fad44))
