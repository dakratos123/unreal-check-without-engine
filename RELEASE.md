# Unreal Check v0.2.1

## Fixed since v0.2.0

- No false signature and missing-definition warnings when a header writes `ns::Type` or `class Type*` and the source file writes `Type`. By-value `const` is ignored too.
- No duplicate-definition warning for two bodies in separate `#if` branches of one file.
- The frame profiler ignores the header and metadata rows that Unreal adds at the end of a CSV capture. Earlier results from such captures were wrong.
- Headers saved as UTF-16 are checked. They used to be skipped without a message.
- One file in another encoding no longer blocks fixes in the rest of the project.
- Clean up works when the game is on a different drive than the user folder.

## New since v0.2.0

- Errors for two RPC targets, for Reliable together with Unreliable, for conflicting property specifiers and for a generated header included twice.
- A Blueprint check for Branch nodes with a constant condition, a results filter, header fixes in the browser edition and a GitHub Action.

**Česky** — Opravená falešná varování, měření výkonu, soubory v UTF-16 a úklid u hry na jiném disku. Nové kontroly RPC, vlastností a dvojitého generated.h.

## Start here

Open **Game tools** in the portable application to compare code changes, inspect Blueprint clipboard exports, graph frame performance and review packaging settings. The download includes sample captures and multiplayer logs. The new project manager, automation test generator, local multiplayer launcher and optional editor plugin are described in the [game tools guide](https://github.com/dakratos123/unreal-check-without-engine/blob/v0.2.1/GAME_TOOLS.md).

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

[Documentation](https://github.com/dakratos123/unreal-check-without-engine/blob/v0.2.1/README.md) · [Český návod a MCP](https://github.com/dakratos123/unreal-check-without-engine/blob/v0.2.1/ASSISTANT.md) · [Report a problem](https://github.com/dakratos123/unreal-check-without-engine/issues)
