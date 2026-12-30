![Unreal Check — UE5 C++ preflight checks](docs/media/banner.jpg)

[![Tests](https://github.com/dakratos123/unreal-check-without-engine/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/dakratos123/unreal-check-without-engine/actions/workflows/tests.yml) · [MIT license](LICENSE) · [Release notes](https://github.com/dakratos123/unreal-check-without-engine/releases/latest)

# Unreal Check

**Catch UE5 C++ mistakes before a full build.** Find misplaced `.generated.h` includes, invalid RPC declarations and missing replication registrations. Run the basic checks locally, even on a machine without Unreal Engine.

**[Try the four-case Door test](docs/door-demo.md)** · See which RPC and replication mistakes the CLI catches, compare the preview with the earlier build, and reproduce the results without UE5.

**[Download for Windows x64](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Windows-x64.zip)** · **[Try the offline browser edition](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Browser.zip)** · [All editions](#downloads)

- **Windows** — Extract the ZIP and open **UnrealCheck.exe**. Choose **Game tools** for examples. The portable app is unsigned.
- **Browser** — Extract the ZIP, open **index.html** and click **Try example**. See four findings without sharing any code. [View screenshot](docs/media/browser.jpg). For cross-file replication checks, use the desktop app or CLI.
- **Česky** — Rozbal ZIP, spusť **UnrealCheck.exe**, zapni **Čeština** a otevři **Vývoj hry**. [Český návod a ukázky](GAME_TOOLS.md) · [Plná kontrola a propojení s AI](ASSISTANT.md)

## Try a fix in 30 seconds

The following features are in the **source preview**. Published ZIPs may be older. Download [this branch](https://github.com/dakratos123/unreal-check-without-engine/archive/refs/heads/codex/preflight-upgrades.zip), extract it and open `index.html`. Choose **Paste C++ code**, leave the filename as `Example.h`, and paste this deliberately broken header.

```cpp
#include "CoreMinimal.h"
#include "Example.generated.h"
#include "Example.generated.h"
UCLASS()
class AExample : public AActor {
    GENERATED_BODY()
public:
    UFUNCTION(Server, Client, Reliable)
    void OpenDoor();
};
```

Choose **Check header**. Expect two findings. Review the include changes, then select **Apply to pasted code and recheck**. The repeated include disappears. The RPC still needs a decision about which machine should run it. Change the target to `Server` for this example and recheck. The browser only edits the text box. It cannot verify the implementation or write to the original file.

- **C++ and networking** — Find conflicting RPC targets or reliability, conflicting Blueprint access and incompatible Edit/Visible flags.
- **Blueprint Analyzer** — Review branches with an explicit constant condition and no visible link in copied graph text. A partial selection can omit a connection.
- **Desktop** — Press Ctrl+F to search paths and messages. Escape clears the text filter. Copy for AI and bulk fixes use the visible findings. Export keeps the full report.
- **Browser** — Filter the displayed findings. Save report retains the unfiltered list up to the display limit. Diagnostic messages are in English.
- **CI** — [Run the checker on game commits](#optional-integration-for-a-game-repository).

Found a valid declaration that triggers an error? [Send a minimal example](https://github.com/dakratos123/unreal-check-without-engine/issues/new?template=check.yml). Please omit proprietary code.

## Why does this header fail?

In a reflected header, `Door.generated.h` must be the last include. The CLI flags the exact line. Review the diff with `--preview` before using `--fix` to write the change and rescan.

![CLI walkthrough showing a misplaced Door.generated.h, the proposed diff and a clean rescan](docs/media/demo.gif)

[Watch the 15-second walkthrough](https://github.com/dakratos123/unreal-check-without-engine/raw/refs/heads/main/docs/media/demo.mp4) · [Reproduce it](CONTRIBUTING.md#reproduce-the-include-order-demo) · [Report a missed check or false positive](https://github.com/dakratos123/unreal-check-without-engine/issues/new?template=check.yml)

Static analysis can miss issues. Confirm results with UnrealHeaderTool and a real build. If the checker helps, **star this repository** to find it again.

## Downloads

| Edition | Start here |
| --- | --- |
| [Windows x64](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Windows-x64.zip) | Extract and open **UnrealCheck.exe**. No separate Python install. Unsigned executable. |
| [Offline browser](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Browser.zip) | Extract and open **index.html** for quick header checks. |
| [VS Code](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck.vsix) | Install from VSIX. Requires Python 3.9+. |
| [Editor plugin preview](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-EditorPlugin.zip) | Optional UE5 C++ source plugin. Requires compilation. [Installation](GAME_TOOLS.md#editor-plugin-and-asset-optimizer-preview). |
| [Source, Linux, CLI and MCP](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Source.zip) | Extract outside the game and follow [Quick start](#quick-start). |

[Release notes and checksums](https://github.com/dakratos123/unreal-check-without-engine/releases/latest) · [Český návod a MCP](ASSISTANT.md) · [Known limitations](#known-limitations) · [MIT license](LICENSE)

## What you can do in v0.2.2

| Tool | What it checks | Required input |
| --- | --- | --- |
| Project Manager | Find games, mark favorites, review size, Git branch, recent checks, builds and backups | A folder you choose. Optional public GitHub lookup |
| AI Code Guardian | Compare removed files, public signatures, dependencies and regressions. Prepare a repair prompt | Two versions of a C++ project |
| Blueprint Analyzer | Inspect execution links, Tick, custom events, orphaned pins and cycles | Copied graph text |
| Frame profiler | Chart FPS, frame-time spikes, memory, CPU/GPU timings and before/after differences | Frame CSV exports |
| Packaging Doctor | Review maps, GameMode, Shipping flags, debug files and runtime dependencies | Project settings, optional staged build and log |
| Editor plugin | Inspect loaded Blueprints before play, open affected assets and export metadata before packaging | UE5 editor and C++ toolchain |
| Asset Optimizer | Review collision, LODs, Nanite, textures, material families and registry references | Plugin JSON export |
| Multiplayer Test Lab | Launch a local server with up to four clients, request lag and packet loss, restart a client and compare state markers | UE5 and instrumented game logs, or existing log files |
| Test generator | Create reflection and RPC automation test drafts and suggested gameplay scenarios | C++ headers. UE5 required to run tests |

[Open the guide and examples](GAME_TOOLS.md). The editor plugin and live UE sessions are experimental. The release checks cover offline analysis, packaging and simulated process control. An installed UE build, a live game session and macOS remain unverified. A clean static report still needs confirmation with UnrealHeaderTool and a real build.

## Full project check and AI

Choose **Full check** in the desktop app or run `python3 assistant_tools.py full tests/Fine`. The [Czech quick start and English reference](ASSISTANT.md) cover local MCP setup, the engine API index, prioritized error explanations, handoff generation, source snapshots and automatic rescans. MCP is an optional dependency. Use a separate checker folder outside the game.

## Project tools

[Open the guide](PROJECT_TOOLS.md) for the interactive dependency and impact map, Markdown documentation, AI context packs, replacement review, asset inventory, trusted engine builds, VS Code extension and custom rule packs.

Try `python3 project_tools.py map tests/Fine --output map.html` and open the resulting file, or scan a project in the desktop app and choose **Tools**. The browser header checker remains a lightweight edition. All network downloads are opt-in.

## Review a project

Use the portable Windows download above. From source, open **Start.cmd** on Windows or run `python3 desktop.py`. The [Actions runs](https://github.com/dakratos123/unreal-check-without-engine/actions/workflows/tests.yml) also provide a Windows executable in **UnrealCheck-Windows** for successful builds. Extract the artifact before running. The source ZIP uses Python. Keep the entire tool directory together.

1. Choose a project or folder. Leave **C++** selected for an offline rules scan. Select **Čeština** for Czech controls. Technical messages stay in English.
2. Select **Scan**. Expand a file and pick a finding to see the source. Double-click to launch the selected editor. Its command (`code`, `rider` or `devenv`) must be available on PATH.
3. Enable **Scan on save** to poll sources and descriptors roughly every two seconds after the first scan. Disable it for expensive checks. The **New** filter compares the last run with matching settings. The first run establishes the baseline. The history view compares the current report against up to ten local reports. A plus counts new messages and a minus counts resolved messages.
4. **Copy for AI** copies visible findings with short source excerpts to the clipboard. Review the text for private data before sharing. The scanner makes no AI calls. **Export** saves the full scan, including findings hidden by the view filter.
5. For eligible headers, choose **Fix** or **Fix All Safe Issues** and read the diff before confirming. The latter covers the visible list. Undo restores the latest batch if files still match. Backups and desktop history live under `~/.unreal-check/<project-path-hash>/`. Backups contain source, so protect this directory. Removing it also removes undo history.

### What the additional warnings mean

| Area | Scope and next step |
| --- | --- |
| Modules | Check literal module names in Build.cs, local includes, cyclic includes and a small set of engine header mappings. Check module-qualified and explicit relative paths for missing headers. Review visibility and conditional dependencies manually. |
| Plugins | Inspect descriptor JSON, repeated entries, disabled plugin dependencies and enabled plugins without a local descriptor. External engine plugins can be valid. |
| C++ | Compare simple method parameters, const and return types with declarations. Review unreferenced private methods and matching long method bodies before removing anything. |
| Lifetime | Check raw Unreal references, direct null use, immediate reuse after delete, unused allocations and suspicious array indices. Verify ownership and bounds along the actual execution path. |
| Multiplayer | Inspect replication setup, reliable calls in Tick, direct implementation calls, multicast authority and client changes to replicated fields. Verify server and client behavior in multiplayer tests. |
| Performance | Look for blocking calls, repeated casts, actor queries, allocation in Tick and loops with no visible exit. Measure the actual cost in the engine. |
| Engine version | Automatically read numeric EngineAssociation from a .uproject or set --ue 5.6. Custom GUIDs need a manual selection. Initial migration checks cover ANY_PACKAGE for 5.1+ and boolean shrinking arguments in SetNum variants for 5.5+. |

These checks flag patterns for review. They do not reconstruct every C++ control path or engine version. The optional **Clang + AST** mode adds a second pass for successfully parsed .cpp files containing Tick. It checks Clang syntax trees for heap allocation and dynamic casts in Tick methods. It uses the same mock headers as --types. Only use Clang on trusted code. No engine installation is required.

### Command examples

Run from the tool folder. Replace the game path and keep output files separate from the sources.

```sh
python3 unreal_check.py ../Game --ue 5.6 --ast
python3 unreal_check.py ../Game --format json --output before.json
python3 unreal_check.py ../Game --baseline before.json
python3 unreal_check.py ../Game --changed HEAD
python3 unreal_check.py ../Game --format ai
python3 unreal_check.py ../Game --format sarif --output results.sarif
python3 unreal_check.py ../Game --preview
python3 unreal_check.py ../Game --fix
python3 unreal_check.py ../Game --undo
```

- **--changed REF** retains project-wide context and filters findings to modified, staged and untracked paths relative to a Git commit. It still parses the project. Removed files have no lines to report. Use a full scan to see indirect effects in unchanged files.
- **--baseline** compares by relative path, severity and message, ignoring line movement and preserving duplicates. Compare reports made with the same settings. **--output** replaces the target file. Use **--sarif-prefix Source/** if the scanned root is the repository's Source directory.
- **--preview** is read-only. **--fix** writes immediately and scans again. Both support adding, deduplicating or moving a generated include in simple headers with an unconditional include block. Conditional includes, complex comments and ambiguous headers are skipped. Always review the diff and run a real build.
- **--undo** restores the latest batch for this path. If a file changed afterward, use the backup path printed in the error to compare manually.

### Optional integration for a game repository

Run `python3 integrations/install_hooks.py /path/to/Game` once from a stable installation. The script refuses to overwrite existing hooks. The pre-commit hook scans a temporary copy of the staged snapshot. The pre-push hook checks each outgoing tip. These checks require Git and a trusted repository, may be expensive on large asset trees and can block commits or pushes on errors. To uninstall, remove only the two installed files printed by the script after verifying their Unreal Check marker.

Copy [the example workflow](integrations/unreal-check.yml) to `.github/workflows/unreal-check.yml` in your game repository. The example pins the composite action to a specific revision. It runs on pushes, pull requests and manual dispatch, with read-only repository permission. Use a Linux runner and Python 3.9 or later.

- Set `project` to a directory such as `Games/MyGame` if the game is in a subfolder. Include at least one C++ module with a Build.cs file.
- Errors fail the job. Set `warnings-as-errors: 'true'` to block warnings too. An incomplete scan also fails.
- Read the counts in the job summary. The workflow retains a downloadable SARIF report for seven days, including on findings. Anyone who can access that artifact may see paths and messages.
- For optional GitHub Code Scanning, enable it for the repository, grant `security-events: write` on trusted runs and use `github/codeql-action/upload-sarif@v4` with `sarif_file: ${{ steps.preflight.outputs.report }}`. Keep the artifact step for read-only runs.

## Choose your edition

| Device or requirement | Start here | Requirements |
| --- | --- | --- |
| Lightweight offline check, including low-memory laptops and Chromebooks | Extract the ZIP and open **index.html** in a browser | Modern JavaScript and local file access |
| Phone or tablet | Open **index.html** in a browser that runs local HTML, then choose files or paste a header | Folder access varies. File previews on some devices block scripts. |
| Windows desktop | Open **Start.cmd** or drop a project onto it | Python 3.9+ with Tkinter |
| Linux or macOS desktop | Run `python3 desktop.py` | Python 3.9+ with Tkinter |
| Terminal, CI or a computer without a desktop | Run `python3 unreal_check.py /path/to/project` | Standard Python 3.9+ |
| Experimental C++ type checks | Add `--types` | Compatible clang++ and C++ standard library |

### Browser quick start

Open **index.html** after extracting the archive. Choose **Try example** to see four findings. Select your game's Source folder or choose individual .h or .hpp files. You can also paste code and set its filename. Choose **Save report** to download a text report. The page has no external scripts and works offline. If your device only previews HTML, use a browser that supports running local HTML.

The browser checks generated includes, missing generated bodies and common RPC declaration errors. It reads one header at a time, skips files over 4 MiB and shows at most 500 findings. Select smaller folders on low-memory devices. No GPU or Unreal installation is required. For cross-file replication, inheritance, implementation checks and log summaries use the Python tools.

## Quick start

1. Install [Python](https://www.python.org/downloads/) 3.9 or newer if needed.
2. Download and extract the ZIP. Keep the tool in its own folder **outside your game** so its deliberately broken test project stays out of your scan.
3. Open a terminal in the extracted folder containing `unreal_check.py`. Run the sample first, then replace the example game folder with yours. Keep the quotes around paths with spaces.

### Desktop window

On Windows, double-click **Start.cmd** or drop a .uproject file, .uplugin file or folder onto it. Choose **Scan** to see findings and **Export** to keep an HTML, JSON, SARIF or text copy. On macOS or Linux run `python3 desktop.py`. The desktop window requires Tkinter. If your Python distribution omits Tk, the command line still works.

Keep the experimental type check off for your first run. First try the tests/Fine folder, then tests/Broken, then your own project. Keep the tool outside your project.

### Windows (PowerShell)

```powershell
py -3 --version
py -3 .\unreal_check.py .\tests\Fine
py -3 .\unreal_check.py "D:\Unreal Projects\MyGame"
```

If your Python installation provides `python` instead of `py`, use `python` in place of `py -3`.

### macOS and Linux

```sh
python3 --version
python3 unreal_check.py tests/Fine
python3 unreal_check.py "$HOME/Unreal Projects/MyGame"
```

The sample should print `1 modules, 2 files, 0 errors, 0 warnings.` To see errors on purpose, run the same command with `tests/Broken`.

### Which folder should I select?

Pass a **.uproject file, .uplugin file or folder**. File selection scans the containing directory. For example, if the file is `D:\Games\MyGame\MyGame.uproject`, pass `"D:\Games\MyGame"`. You can also check an individual C++ plugin or module by passing its folder. A smaller scan may miss declarations from other modules.

The scanner looks recursively for `*.Build.cs` and reads `.h`, `.hpp`, `.inl` and `.cpp` files below those module directories. It skips paths containing `Intermediate`, `Binaries`, `Saved`, `DerivedDataCache`, `ThirdParty` or `.git`. It can include plugin modules even when they are disabled in your project.

If you see `No *.Build.cs found`, check the path and make sure the C++ sources are present. A Blueprint-only project without C++ modules has nothing for this scanner to check.

## What gets checked?

| Area | Examples of findings |
| --- | --- |
| Reflection | Missing or misplaced generated header, missing `GENERATED_BODY()`, unexpected class or struct prefix |
| Replication | A replicated field without a matching `DOREPLIFETIME` registration, missing RepNotify `UFUNCTION` |
| Networking | RPC without a reliability specifier, non-void RPC, output parameter, missing implementation, also in interfaces, or missing validation body for RPCs marked WithValidation |
| Blueprints | Private Blueprint properties without access metadata, unsupported integer types, overloaded reflected functions |
| Naming and includes | A field hiding an inherited property, a parameter repeating a property name, an unexpected first include in a .cpp file |

The rules were tried on 49 public Unreal projects, about 5,600 files. Version 0.2.2 reported no errors in them and found 1,459 of 1,465 planted mistakes. The projects were not compiled here, and planted mistakes are simpler than real ones, so expect both misses and false alarms in your code. See the [release notes](RELEASE.md) for the comparison with v0.2.1.

Reflection declarations are parsed in `.h` files. The rules use text patterns and a short list of common engine properties. Review each finding in context.

## Examples

```sh
python3 unreal_check.py tests/Broken
```

Two findings from the sample are shown below.

```text
Source/Broken/Lamp.h:11: error: ALamp::bLit: replicated, but there is no DOREPLIFETIME for it
Source/Broken/Lamp.h:13: error: ALamp::Watts: OnRep_Watts is not a UFUNCTION
```

Open the indicated file relative to the folder you scanned. For the first finding, check whether the field should replicate and whether the class registers it in `GetLifetimeReplicatedProps`. For the second, check the callback declaration and its spelling. Compare the working [Door header](tests/Fine/Source/Fine/Door.h) and [implementation](tests/Fine/Source/Fine/Door.cpp).

### Command options and exit codes

| Option | Effect |
| --- | --- |
| `--no-warnings` | Hide individual warnings. The summary still counts them. |
| `--types` | Also run the experimental Clang check described below. |
| `--format text`, `json` or `html` | Select the report format. Text is the default. |
| `--help` | Show command syntax. |

The checker returns **0** when it reports no errors, **1** for reported errors, and **2** for invalid arguments or incomplete checks, including missing modules, empty projects or unavailable Clang when requested. Warnings alone do not fail a run. Check the module and file counts before relying on a successful result.

### Optional type checking

On Windows, match Clang to your Visual Studio headers. If you see STL1000, install the compiler version listed in the error and check which clang++ is first on PATH. The VS 2026 headers used in CI require Clang 22 or newer.

Install Clang with C++20 support and make sure `clang++` is on your PATH. Keep [ue_mock.h](ue_mock.h) next to the script.

```sh
clang++ --version
python3 unreal_check.py tests/Fine --types
python3 unreal_check.py "/path/to/MyGame" --types
```

This mode runs a syntax check on temporary copies of the .cpp files using a small, hand-written substitute for engine declarations. It can catch typos and incorrect arguments. A missing type or method may simply be absent from the substitute. Check the real API before changing working game code. Only use this mode with trusted projects.

If Clang is missing, a required type check exits with code 2. A compiler failure without a recognized diagnostic or a timeout (120 seconds per translation unit) also stops the check.

### Export reports

Run these commands from the extracted directory. The report goes to standard output. Setup errors go to standard error. Use distinct output filenames because redirection replaces existing files.

    python3 unreal_check.py tests/Broken --format html > findings.html
    python3 unreal_check.py tests/Fine --format json > findings.json

JSON includes module, file, error and warning counts, a types flag and a findings array. Each finding has a level, location and message. Use the exit code to distinguish findings from incomplete checks.

### Summarize a build or game log

```sh
python3 log_summary.py "/path/to/MyGame/Saved/Logs"
python3 log_summary.py "/path/to/Build.log" 20
```

Pass a file or a directory. Directory scans include .log and .txt files recursively. The script reads UTF-8 and UTF-16 with a byte order mark, shows context around the first detected error and groups repeated messages. The optional number limits distinct error groups per file (default 40). Warning groups get one quarter of that limit. Use the original log to confirm details. This command can exit successfully even when the log contains errors.

## Continuous integration

For a project with a separate checkout of the tool, run the following from the tool folder in a job with Python installed.

```sh
python3 unreal_check.py "/path/to/MyGame" --no-warnings
```

Replace the example path with the actual game checkout. Pin the tool to a reviewed commit for reproducible checks. Keep your Unreal build as a separate job.

### Building a Windows executable

This ZIP contains source code. The GitHub Actions workflow runs tests on Linux and Windows. macOS verification is deferred. It also checks the offline browser interface and builds a Windows artifact after the Windows tests pass. For a local Windows build, run these commands from the extracted folder with Python 3.12 and Tkinter installed.

    py -3.12 -m venv .venv
    .venv\Scripts\python.exe -m pip install pyinstaller tkinterdnd2
    .venv\Scripts\python.exe -m PyInstaller --collect-all tkinterdnd2 --onefile --windowed --name UnrealCheck --add-data "ue_mock.h:." desktop.py

The result is dist/UnrealCheck.exe. The basic packaged scan bundles Python. Experimental type checking still needs a local clang++ installation.

## Changes in this package

- Preserves relative paths across modules and reports ambiguous quoted includes.
- Detects indented and multiline class and struct macros. Looks up RepNotify in the class hierarchy and scopes ThisClass registrations.
- Checks validation bodies for WithValidation RPCs and reports incomplete checks separately.
- Accepts project and plugin files. Adds a desktop window and export formats.
- Preserves compiler codes such as C2039 and C2065 when grouping log messages.

## Known limitations

- The default parser uses patterns. Macros, conditional compilation, nested declarations and metadata may be misread. The tool cannot validate runtime behavior or linking.
- Descriptor files select a directory. The scanner reads literal dependencies and descriptors without executing Build.cs or resolving target-specific settings.
- Quoted includes use local paths, module preference and then unique suffix or filename matches. Missing quoted headers can fall back to the mock API. This cannot reproduce all Unreal include rules.
- Log grouping normalizes addresses and long standalone numbers. Check the original log for precise details.

## Tests and contributions

```sh
python3 tests/test_all.py
python3 -m unittest discover -s tests -p 'test_extended*.py'
# Requires a display on Linux
xvfb-run -a python3 tests/gui_smoke.py
# Requires Playwright and its matching Chromium shell
python3 tests/browser_smoke.py
```

The suite covers clean and broken examples, duplicate source names, inheritance, validation, compiler failures, descriptor paths, exports and log grouping. Clang tests run only when `clang++` is available. The included fixtures are scanner inputs, not complete games.

For a missed error or a false alarm, include your OS, Python and UE versions, the exact command, a minimal source example and the expected and actual output. Remove private code and credentials from examples and logs.

## License and credits

[MIT](LICENSE). Written with the help of Claude. No Unreal Engine source is included. Unreal Engine is a trademark of Epic Games. This project is independent of Epic Games.
