# weevr-cli

[![PyPI version](https://img.shields.io/pypi/v/weevr-cli)](https://pypi.org/project/weevr-cli/)
[![Python](https://img.shields.io/pypi/pyversions/weevr-cli)](https://pypi.org/project/weevr-cli/)
[![License](https://img.shields.io/github/license/ardent-data/weevr-cli)](LICENSE)
[![CI](https://img.shields.io/github/actions/workflow/status/ardent-data/weevr-cli/code-quality.yaml?label=CI)](https://github.com/ardent-data/weevr-cli/actions)

CLI for managing [weevr](https://github.com/ardent-data/weevr) projects — scaffolding, validation, and deployment to Microsoft Fabric.

**[Documentation](https://ardent-data.github.io/weevr-cli/)** · **[Getting Started](https://ardent-data.github.io/weevr-cli/getting-started/)** · **[CLI Reference](https://ardent-data.github.io/weevr-cli/cli/)**

## What it does

The weevr engine runs inside Fabric notebooks; the CLI runs on your workstation and in CI/CD pipelines.

- **`weevr init`** — scaffold a new project
- **`weevr new`** — generate thread, weave, loom, and warp files from templates
- **`weevr validate`** — check files with the weevr engine's own loader and planner
- **`weevr deploy`** — sync files to a Fabric Lakehouse via the OneLake API
- **`weevr status`** — diff local files against deployed state
- **`weevr list`** — view project structure, dependencies, and execution plans
- **`weevr plugins`** — manage CLI plugins

## Installation

```bash
# With uv (recommended)
uv tool install weevr-cli

# With pipx
pipx install weevr-cli

# With pip
pip install weevr-cli
```

The stable release is weevr-cli 2.0.x, for weevr 1.x on Python 3.11. weevr-cli 3.0 is in
pre-release for weevr 2.0 and needs Python 3.12 or later; install it with
`pip install --pre weevr-cli` (or `uv tool install --prerelease allow weevr-cli`). See the
[release notes](https://github.com/ardent-data/weevr-cli/blob/main/docs/release-notes.md) for what works in the current alpha.

## Quick Start

```bash
weevr init my-project --examples
cd my-project.weevr

weevr new thread orders
weevr validate
weevr deploy --target dev
```

See the [Getting Started guide](https://ardent-data.github.io/weevr-cli/getting-started/) for a full walkthrough.

## Configuration

A project is the folder holding `weevr.yaml`, which `weevr init` writes. The CLI reads `.weevr/cli.yaml` for deploy targets, or takes them from command-line flags. See the [Configuration Reference](https://ardent-data.github.io/weevr-cli/configuration/) for details.

## Requirements

- Python 3.11 for weevr-cli 2.0.x (matches Fabric Runtime 1.3); Python 3.12 or later for the 3.0
  pre-releases
- Azure CLI (`az login`) or equivalent credential for deploy/status commands

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full development guide.

## License

Apache 2.0 — see [LICENSE](LICENSE) for details.
