<div align="center">

# Provenance Browser

Fast, low-token browser tool for AI agents — CLI, MCP server, Python API, and Chrome extension.

[![CI](https://github.com/yufanwang07/provenance-browser/actions/workflows/ci.yml/badge.svg)](https://github.com/yufanwang07/provenance-browser/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/provenance-browser?color=f07a1a&cacheSeconds=3600)](https://pypi.org/project/provenance-browser/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776ab)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-stdio-1d2330)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-8a94a6)](LICENSE)

</div>

Drives your own logged-in Chrome (in a dedicated tab group) or a private headless Chromium over one warm daemon. Pages become short text snapshots with element refs (`e12`), actions return only what changed, and cropped screenshots are sent only when text isn't enough.

```console
$ provenance-browser batch "open en.wikipedia.org" "type 'find=search box' 'Ada Lovelace' --submit" "text --grep 'Born|Died'"
1. tab 1 · Wikipedia, the free encyclopedia · https://en.wikipedia.org/wiki/Main_Page
2. typed 12 chars into e4 (searchbox "Search Wikipedia") + Enter
   → tab 1 · Ada Lovelace - Wikipedia · https://en.wikipedia.org/wiki/Ada_Lovelace
3. tab 1 · Ada Lovelace - Wikipedia · https://en.wikipedia.org/wiki/Ada_Lovelace
Born Augusta Ada Byron
10 December 1815
London, England
Died 27 November 1852 (aged 36)
```

## Quick start

```sh
pip install "provenance-browser[own]" && playwright install chromium
provenance-browser setup all --prefer  # Claude Code, Codex, Provenance, agy, Gemini CLI, Cursor
provenance-browser setup chrome        # optional: connect to your Chrome
```

See [SETUP.md](SETUP.md) for CLI/MCP/Python usage, Chrome extension setup, safety details, and environment variables.

## Benchmarks

<p align="center"><img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks-overview.svg" alt="Provenance Browser vs Claude in Chrome and Codex in Chrome across everyday tasks, Online-Mind2Web, Odysseys, and WebGames" width="100%"></p>

<p align="center"><img src="https://raw.githubusercontent.com/yufanwang07/provenance-browser/main/.github/assets/benchmarks-abb.svg" alt="agent-browser-benchmark comparison across browser harnesses" width="100%"></p>

Full tables, methodology, and raw logs are on the [`benchmarks`](https://github.com/yufanwang07/provenance-browser/tree/benchmarks) branch ([RESULTS.md](https://github.com/yufanwang07/provenance-browser/blob/benchmarks/bench/RESULTS.md)).

MIT.
