# Unreal Check v0.2.2

This version was tested on 49 public Unreal projects by other people, about 5,600 source files.

| | v0.2.1 | v0.2.2 |
| --- | --- | --- |
| Errors reported in the published code | 82 | 0 |
| Planted mistakes found | 1,413 of 1,465 | 1,459 of 1,465 |

Most of the 82 were false alarms. Nine about replicated fields in plain objects are now warnings. The projects were not compiled here. They count as correct because their authors publish them. The planted mistakes cover ten or so common kinds, so the second row is not a detection rate for real bugs.

## Fixed since v0.2.1

- No error for a header that holds only `UENUM`, for `uint32 bFlag : 1`, for Blueprint properties after `GENERATED_UCLASS_BODY()` or for overridden engine callbacks such as `OnRep_ReplicatedMovement`.
- No error for a parameter that repeats a property declared later in the class, or for an include in a nested `#if` after the generated one.
- Functions with `UPARAM(...)` or a default such as `TEXT("a, b")` are checked. About one in ten used to be skipped without a message.
- Specifiers are read in any letter case. `DOREPLIFETIME_ACTIVE_OVERRIDE` no longer counts as a registration.
- Fewer false signature and missing-definition warnings, for example for `FVector const&` and constructors with an initializer list.
- Header fixes work in files with block comments. They used to be refused.
- A damaged file no longer slows the check down to minutes.
- File names with unusual letters no longer stop the check in a limited console.

## New since v0.2.1

- An error for an interface function that declares `_Implementation` without a body.
- The browser edition follows the same rules for generated includes.

**Česky** — Vyzkoušeno na 49 cizích projektech. Plané chyby v nich zmizely, kontrolují se i funkce se závorkami v parametrech a rozhraní, opravy includů fungují i v souborech s komentáři.

## Start here

Open **Game tools** in the portable application to compare code changes, inspect Blueprint clipboard exports, graph frame performance and review packaging settings. The download includes sample captures and multiplayer logs. The new project manager, automation test generator, local multiplayer launcher and optional editor plugin are described in the [game tools guide](https://github.com/dakratos123/unreal-check-without-engine/blob/v0.2.2/GAME_TOOLS.md).

**Česky** — Rozbal Windows ZIP a spusť UnrealCheck.exe. Zapni Čeština → Vývoj hry. V přiložené složce examples jsou ukázky výkonu, logů a Blueprintů.

| Download | Getting started |
| --- | --- |
| UnrealCheck-Windows-x64.zip | Extract the ZIP and open UnrealCheck.exe. This portable Windows x64 build includes Python. The executable is unsigned. |
| UnrealCheck-Browser.zip | Extract and open index.html in a modern browser for lightweight header checks. |
| UnrealCheck.vsix | Install from VSIX in VS Code, install Python 3.9+ and run Unreal Check: Scan Project. |
| UnrealCheck-Source.zip | Extract outside your game. Run python3 desktop.py on Linux with Tkinter or Start.cmd on Windows. Includes CLI tools, tests, MCP setup and examples. |
| UnrealCheck-EditorPlugin.zip | Experimental UE5 editor plugin source. Compile in a test project first. |
| SHA256SUMS.txt | SHA-256 digests of the five downloads above. |

**Česky** – Na Windows rozbal UnrealCheck-Windows-x64.zip a spusť UnrealCheck.exe. Zaškrtni Čeština, vyber projekt a klikni na Plná kontrola. Pro MCP stáhni zdrojovou verzi a přečti si ASSISTANT.md.

The desktop edition includes project maps, source history, AI handoffs, asset reports and reversible header fixes. Local MCP support needs the optional Python SDK. Clang and real engine builds require separately installed tools and trusted projects. Static findings are advisory. Review changes and verify them in your engine. Tests cover Windows, Linux, the offline browser, MCP and VSIX packaging. Plugin compilation, live UE sessions and macOS remain unverified.

[Documentation](https://github.com/dakratos123/unreal-check-without-engine/blob/v0.2.2/README.md) · [Český návod a MCP](https://github.com/dakratos123/unreal-check-without-engine/blob/v0.2.2/ASSISTANT.md) · [Report a problem](https://github.com/dakratos123/unreal-check-without-engine/issues)
