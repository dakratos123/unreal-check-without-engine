# Unreal Check v0.2.0

Open **Game tools** in the portable application to compare code changes, inspect Blueprint clipboard exports, graph frame performance and review packaging settings. The download includes sample captures and multiplayer logs. The new project manager, automation test generator, local multiplayer launcher and optional editor plugin are described in the [game tools guide](https://github.com/dakratos123/unreal-check-without-engine/blob/v0.2.0/GAME_TOOLS.md).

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

[Documentation](https://github.com/dakratos123/unreal-check-without-engine/blob/v0.2.0/README.md) · [Český návod a MCP](https://github.com/dakratos123/unreal-check-without-engine/blob/v0.2.0/ASSISTANT.md) · [Report a problem](https://github.com/dakratos123/unreal-check-without-engine/issues)
