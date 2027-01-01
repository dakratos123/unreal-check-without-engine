![Unreal Check: UE5 C++ preflight checks](docs/media/banner.jpg)

[![Tests](https://github.com/dakratos123/unreal-check-without-engine/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/dakratos123/unreal-check-without-engine/actions/workflows/tests.yml) [![Release](https://img.shields.io/github/v/release/dakratos123/unreal-check-without-engine)](https://github.com/dakratos123/unreal-check-without-engine/releases/latest) [![MIT license](https://img.shields.io/github/license/dakratos123/unreal-check-without-engine)](LICENSE)

# Unreal Check

**Find common Unreal Engine 5 C++ mistakes before you start a full build. No engine, no account and no AI needed.**

One wrong include or RPC specifier can cost a whole build. A forgotten replication line is worse: the code compiles, and the bug only shows up once two players are connected. Unreal Check reads your source files and points to the line first.

It is made for people who learn Unreal or build multiplayer games in small teams, for weak computers that struggle with UE5, and for build servers where nobody wants to install the engine.

**[Download for Windows](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Windows-x64.zip)** · **[Offline browser edition](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Browser.zip)** · **[Add it to GitHub Actions](#check-every-commit)** · [Česky](#česky)

![A header with typical mistakes and the real output of the checker: a misplaced generated include, a replicated field without DOREPLIFETIME, two RPC targets and a missing implementation](docs/media/report-1.png)

## Tested on real projects

Version 0.2.2 was run on **49 public Unreal projects by other people, about 5,600 source files**.

| | v0.2.1 | v0.2.2 |
| --- | --- | --- |
| Errors reported in the published code | 82 | **0** |
| Mistakes planted on purpose and found | 1,413 of 1,465 | **1,459 of 1,465** |

Most of the 82 were false alarms, and removing them was the main work of this version. A checker that cries wolf gets ignored.

What these numbers do not say: the projects were not compiled here, and planted mistakes are simpler than real ones. Expect some misses and false alarms in your own code. Details are in the [release notes](RELEASE.md).

## Try it

You need Python 3.9 or newer and nothing else.

```sh
git clone https://github.com/dakratos123/unreal-check-without-engine
cd unreal-check-without-engine
python3 unreal_check.py tests/Broken            # one small class, 15 mistakes
python3 unreal_check.py "/path/to/MyGame"       # your project, only reads files
```

On Windows use `py -3` instead of `python3`, or download the app and open **UnrealCheck.exe**. The app is not signed, so Windows may warn you.

## What it catches

| Mistake | When you would find out without it |
| --- | --- |
| `.generated.h` is not the last include | The build stops |
| `UPROPERTY(Replicated)` without `DOREPLIFETIME` | In a multiplayer test, the value does not reach other players |
| RPC without `Reliable` or `Unreliable`, or with two targets | The build stops |
| Server function declared, `_Implementation` missing | At the very end of the build, as a linker error |
| `ReplicatedUsing` points to a function that is not a `UFUNCTION` | The build stops |
| Private Blueprint property, `std::string` in a `UPROPERTY` | The build stops |

Simple include mistakes can be repaired automatically. `--preview` shows the change, `--fix` writes it and keeps a backup, `--undo` takes it back. [All rules](REFERENCE.md#what-gets-checked)

UnrealHeaderTool and a real build always have the last word. Unreal Check is the quick look before them. [Known limitations](REFERENCE.md#known-limitations)

## Check every commit

Unreal Check runs as a GitHub Action, without Unreal on the build machine. Errors fail the job.

```yaml
- uses: actions/checkout@v6
- uses: actions/setup-python@v6
  with:
    python-version: '3.12'
- uses: dakratos123/unreal-check-without-engine@v0.2.2
  with:
    project: '.'
```

A [complete workflow](integrations/unreal-check.yml) also saves a SARIF report. [Options and Git hooks](REFERENCE.md#optional-integration-for-a-game-repository)

## Pick your edition

| Edition | Good for |
| --- | --- |
| [Windows app](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Windows-x64.zip) | Whole projects with clicks instead of commands. Python is included. |
| [Browser](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Browser.zip) | One header at a time, offline, also on a low-memory laptop or a Chromebook. Your code stays on your device. |
| [Command line, Linux and source](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Source.zip) | Scripts, servers and everything else. Text, JSON, HTML and SARIF reports. |
| [VS Code extension](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck.vsix) | Findings right in the editor. Needs Python. |
| [Editor plugin](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-EditorPlugin.zip) | Experimental. Not yet verified in a live UE5 session. |

There is more in the box: [Blueprint, performance, packaging and multiplayer log tools](GAME_TOOLS.md), [project maps and custom rules](PROJECT_TOOLS.md) and an [optional MCP server for AI assistants](ASSISTANT.md).

## How it is maintained

- Every push is tested on Linux and Windows, including the desktop app, the browser edition, the VS Code extension and the MCP server.
- Releases are built by CI from the tested commit and come with SHA-256 checksums.
- Confirmed false alarms become tests, so they do not come back.
- A changed rule needs one example that must pass and one that must fail.

**Next:** verify the editor plugin in a real engine build, test on macOS, cover more replication and Blueprint mistakes, and run every release on a larger set of public projects.

## Help make it better

The most useful thing you can send is **valid code that gets flagged** or **a mistake that was missed**. A few lines with made-up names are enough.

[Report a check](https://github.com/dakratos123/unreal-check-without-engine/issues/new?template=check.yml) · [Contribute](CONTRIBUTING.md) · [Four broken doors, a test you can repeat](docs/door-demo.md) · [Full reference](REFERENCE.md)

## Česky

Unreal Check najde časté chyby v C++ kódu pro UE5 dřív, než spustíš dlouhý build. Nepotřebuje Unreal, účet ani AI. Stáhni [aplikaci pro Windows](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Windows-x64.zip), rozbal ji, spusť **UnrealCheck.exe** a zapni **Čeština**. Návody: [vývoj hry](GAME_TOOLS.md) · [plná kontrola a propojení s AI](ASSISTANT.md)

## License and credits

[MIT](LICENSE). Unreal Check started as a helper for the author's own co-op horror game. Written with the help of Claude. No Unreal Engine source is included. Unreal Engine is a trademark of Epic Games. This project is independent of Epic Games.
