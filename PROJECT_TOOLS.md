# Project tools

Select a project, scan it, then open **Tools**. The lightweight browser edition still reads individual headers. Desktop and terminal tools use local Python or the portable Windows build. The optional build command also needs a trusted engine installation. Keep the checker and exported data outside your game.

## First run

1. Open **Start.cmd**, or extract the **UnrealCheck-Windows** artifact and run **UnrealCheck.exe**. The Windows artifact includes drag and drop. For Python installations, install the optional tkinterdnd2 package to enable dropping files onto the project path field. The drop-down shows up to eight recent paths.
2. Select the included tests/Fine folder and choose **Scan**, then **Tools → Map**. Save to a new HTML file and open it locally. Select Door.h under Files to see Door.cpp in the impact list. Switch to Methods and search for Slam.
3. Try your own project. Choose **Docs** for a Markdown report, **AI packs** for related source excerpts or **Assets** for a JSON inventory. Exports require a new destination. **Settings** changes apply to the next scan in this session.

## Command line

Use Python 3.9 or later from the tool folder. Replace ../Game with the game directory or .uproject. On Windows, use py -3 instead of python3.

```sh
python3 project_tools.py map tests/Fine --output map.html
python3 project_tools.py docs tests/Fine --output overview.md
python3 project_tools.py impact tests/Fine Files Source/Fine/Door.h
python3 project_tools.py pack tests/Fine ADoor::Slam ./context --budget 4000
python3 project_tools.py assets ../Game --output inventory.json
python3 project_tools.py network 64 30 3 --seconds 60
```

- **Map** indexes quoted or angle-bracket includes, module relationships inferred from local headers, class inheritance and inferred method calls. Select a node to explore its direct users and dependencies. Potential impact follows incoming edges through cycles. The search list shows the first 100 matches. The CLI accepts Files, Modules, Classes or Methods.
- **Docs** counts source lines and out-of-class method definitions. Complexity starts at one, then adds decisions and boolean operators. Nesting counts braces inside methods. The score starts at 100 and subtracts five per error, one per warning and two per method above complexity 10 or depth 4. It is an uncalibrated review aid. Overloads can merge, and macros, templates, dynamic dispatch and generated code can create missing or extra edges. Large projects have more opportunities to lose points.
- **Network** multiplies bytes per call, calls per second and receiving clients. The example produces 5,760 bytes/s of payload. It excludes transport overhead, compression, relevance and retransmission. This calculation and the code checks do not simulate actual clients.
- **Assets** hashes same-size files in Content, totals folder sizes and flags unusual names and PNG/BMP source dimensions over 4096 pixels. Literal /Game paths in C++ and INI files are compared with local .uasset and .umap paths. A package without a text reference might still be loaded through a Blueprint, redirect, plugin or generated path. Never remove it based only on the report. Cooked texture metadata is outside this check.

## AI review

**AI packs** writes full selected sources plus direct local includes and users, split into Markdown files. Passing a method to the CLI also includes directly related methods' files. Budgets use three characters per estimated token. Check model-specific limits and remove sensitive data before sharing. Neither export nor review contacts an AI service.

```sh
python3 project_tools.py review ../Game Source/Game/Door.cpp ../proposed.cpp
python3 project_tools.py review ../Game Source/Game/Door.cpp ../proposed.cpp --apply
python3 unreal_check.py ../Game --undo
```

**Review file** takes an existing source and a proposed full replacement. It scans a temporary mirror using the default offline rules, prints a diff and lists new findings. Newly reported errors block application. Read the entire change before accepting, especially if the original already had errors. No compiler or build scripts run in the preview. Application requires confirmation, saves a local backup and refuses a changed original. Review one file at a time and run a real build afterward.

## Optional engine builds

```sh
python3 project_tools.py engines
python3 project_tools.py build ../Game --engine /opt/UE_5.6
python3 project_tools.py build ../Game --engine /opt/UE_5.6 --target GameEditor --run
python3 project_tools.py history ../Game
```

Discovery checks UE_ROOT, common installation folders and the Windows launcher manifest. Select the installation containing the Engine folder. The default editor target is the project name plus Editor. The command without --run prints the planned arguments. **UE build** asks before launching Build.bat on Windows or Linux/Build.sh on Linux. Only use trusted engine and project directories. UnrealBuildTool handles header generation as needed. The first recognized diagnostic is a candidate for the root cause. The process exit code determines build success. Full logs and a JSONL history are stored under ~/.unreal-check in the project's builds directory.

## Rules and resources

The additional checks are advisory. LINK-MISSING looks for a call to a declared method within the same class without a matching indexed definition. LINK-DUP checks matching signatures. INIT and LIFETIME-CALL examine simple constructors and member pointers across direct calls. Check conditional compilation, inline implementations, external libraries and actual control flow. THREAD, TIMER, DELEGATE, WIDGET and NARROW flag specific worker, timer, binding, widget and literal conversion patterns. LATE-JOIN, RPC-OWNER, OWNER and NET-SIZE highlight networking and lifetime questions for playtesting.

```sh
python3 unreal_check.py ../Game --workers 2 --max-source-mb 128 --ram-mb 2048
python3 unreal_check.py ../Game --rules integrations/example-rules.json --ignore TIMER
python3 unreal_check.py ../Game --no-cache
```

- Reader threads load and preprocess files. Zero chooses up to eight threads. A process-local cache holds up to 256 comment-stripped inputs of at most 32,768 characters each. Source reads and cross-file checks still run. CLI runs do not share the cache.
- The source budget limits input bytes. The separate CLI memory ceiling limits Linux virtual address space or Windows process commit. It is not a combined system RAM quota. Use it with read-only checks. Some managed Windows environments disallow assigning a job object.
- Copy the [JSON example](integrations/example-rules.json) to create a community rule pack. Use an uppercase ID, a literal contains string, a message and an optional case-sensitive project-relative glob. Matches use comment-stripped text, including string literals, and report the first occurrence per file. Each pack allows 100 rules and 256 KiB. Repeat --rules for additional packs. Repeat --ignore for tagged warnings such as EXT-DEBUG-PAUSE. Errors cannot be ignored. Rule packs contain data only.

## VS Code and updates

Download **UnrealCheck-VSCode** from a successful Actions run, extract the VSIX and use **Extensions → Install from VSIX**. Install Python and run **Unreal Check: Scan Project** from the Command Palette in a trusted local folder. See the [extension instructions](integrations/vscode/README.md).

Startup downloads are disabled by default. Enabling the desktop checkbox contacts GitHub immediately and at startup, and saves the main branch source archive by commit under ~/.unreal-check/updates. It sends no project contents. Inspect and extract the ZIP separately. It never replaces a running executable or starts downloaded code. For a newer Windows executable use an Actions artifact. Scan history, backups, logs, recent paths and downloaded ZIPs are local data.
