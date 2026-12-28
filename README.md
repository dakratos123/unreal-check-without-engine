# unreal-check-without-engine

Check Unreal Engine 5 C++ projects for common reflection, replication and RPC mistakes before you start a full build. Run a quick offline scan in your browser or use Python 3.9+ for the full reflection checks. It needs no Unreal installation, project generation or Python packages.

**[Download the latest source ZIP](https://github.com/dakratos123/unreal-check-without-engine/archive/refs/heads/main.zip)** · [Quick start](#quick-start) · [Examples](#examples) · [Known limitations](#known-limitations) · [MIT license](LICENSE)

Use this for quick feedback during development, code review or continuous integration. It reads your source files and prints findings to the terminal. A clean report still needs confirmation with UnrealHeaderTool and a real build.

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

On Windows, double-click **Start.cmd** or drop a .uproject file, .uplugin file or folder onto it. Choose **Scan** to see findings and **Save report** to keep an HTML, JSON or text copy. On macOS or Linux run `python3 desktop.py`. The desktop window requires Tkinter. If your Python distribution omits Tk, the command line still works.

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
| Networking | RPC without a reliability specifier, non-void RPC, output parameter, missing implementation or missing validation body for RPCs marked WithValidation |
| Blueprints | Private Blueprint properties without access metadata, unsupported integer types, overloaded reflected functions |
| Naming and includes | A field hiding an inherited property, a parameter repeating a property name, an unexpected first include in a .cpp file |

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

The checker returns **0** when it reports no errors, **1** for reported errors, and **2** for invalid arguments or incomplete checks, including missing modules, empty modules or unavailable Clang when requested. Warnings alone do not fail a run. Check the module and file counts before relying on a successful result.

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

This ZIP contains source code. The optional GitHub Actions workflow runs tests on Linux, macOS and Windows and builds a Windows artifact after the Windows tests pass. For a local Windows build, run these commands from the extracted folder with Python 3.12 and Tkinter installed.

    py -3.12 -m venv .venv
    .venv\Scripts\python.exe -m pip install pyinstaller
    .venv\Scripts\python.exe -m PyInstaller --onefile --windowed --name UnrealCheck --add-data "ue_mock.h:." desktop.py

The result is dist/UnrealCheck.exe. The basic packaged scan bundles Python. Experimental type checking still needs a local clang++ installation.

## Changes in this package

- Preserves relative paths across modules and reports ambiguous quoted includes.
- Detects indented and multiline class and struct macros. Looks up RepNotify in the class hierarchy and scopes ThisClass registrations.
- Checks validation bodies for WithValidation RPCs and reports incomplete checks separately.
- Accepts project and plugin files. Adds a desktop window and export formats.
- Preserves compiler codes such as C2039 and C2065 when grouping log messages.

## Known limitations

- The parser uses patterns. Interfaces, macros, conditional compilation, nested declarations and metadata may be misread. The tool cannot validate runtime behavior or linking.
- Descriptor files select a directory. The scanner does not evaluate Build.cs, target settings or enabled plugins.
- Quoted includes use local paths, module preference and then unique suffix or filename matches. Missing quoted headers can fall back to the mock API. This cannot reproduce all Unreal include rules.
- Log grouping normalizes addresses and long standalone numbers. Check the original log for precise details.

## Tests and contributions

```sh
python3 tests/test_all.py
```

The suite covers clean and broken examples, duplicate source names, inheritance, validation, compiler failures, descriptor paths, exports and log grouping. Clang tests run only when `clang++` is available. The included fixtures are scanner inputs, not complete games.

For a missed error or a false alarm, include your OS, Python and UE versions, the exact command, a minimal source example and the expected and actual output. Remove private code and credentials from examples and logs.

## License and credits

[MIT](LICENSE). Written with the help of Claude. No Unreal Engine source is included. Unreal Engine is a trademark of Epic Games. This project is independent of Epic Games.
