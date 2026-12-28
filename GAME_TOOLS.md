# Unreal Check • Vývoj hry / Game tools

## Rychlý start ve Windows

Rozbal **UnrealCheck-Windows-x64.zip** do vlastní složky mimo hru. Spusť **UnrealCheck.exe**, zaškrtni **Čeština** a otevři **Vývoj hry**. Pro práci s ukázkami nepotřebuješ Unreal Engine ani vlastní projekt. EXE není digitálně podepsané.

| Co chceš vyzkoušet | Postup | Očekávaný výsledek |
| --- | --- | --- |
| Výkon | V nabídce **Výkon ze záznamu** vyber examples/after.csv a pak examples/before.csv. | Graf FPS a o jeden snímek nad 50 ms méně. |
| Synchronizace | V **Porovnat logy** označ examples/server.log a examples/client.log. | Při sebrání předmětu je shoda. U zamčených dveří se klient a server liší. |
| Blueprint | Zkopíruj celý obsah examples/blueprint.txt a klikni na **Blueprint ze schránky**. | Dva uzly a upozornění na Tick. |
| Správa her | Přes **Najít projekty** vyber složku s projekty. Klikni na hru a pak **Oblíbené**. | Projekt se při dalším hledání posune mezi oblíbené. |

Ukázky jsou umělá data. Pro vlastní Blueprint vyber uzly v editoru a stiskni Ctrl+C. K porovnání zdrojů vyber aktuální .uproject, klikni na AI Code Guardian a zvol složku se starší kopií projektu. Nástroj porovná čitelné C++ zdroje, názvy deklarací a nové nálezy. Změnu herního chování je třeba ověřit ve hře.

### Co vyžaduje Unreal Engine

- **Spustit UE** otevře vybraný projekt v instalaci, kterou vybereš. Spouštěj jen důvěryhodné projekty a pluginy.
- **Vytvořit testy** vygeneruje návrh do nové složky. Před kopírováním do modulu zkontroluj kód. Po překladu vyber **Spustit testy UE**. Výsledek bez potvrzených testů se nepočítá jako úspěch.
- **Multiplayer Test Lab** spouští samostatný server a klienty na stejném PC. Na slabším počítači začni jedním klientem. Vlastní stav hry musíš zapisovat do logu podle příkladu níže.
- **Kontrola assetů** načítá JSON z experimentálního pluginu. Pro samostatný přehled velikostí a duplicit souborů použij také **Nástroje → Assety** v hlavním okně.

Plugin, běh testů a místní multiplayer zatím nebyly ověřeny na skutečné instalaci Unreal Engine. Podpora macOS se zatím netestuje.

## Desktop reference

Open **Game tools**. The project list searches only the directory you select. The independent clipboard, frame CSV, asset JSON and log tools can be used without a selected project. Save a full report with **Save report**. For large reports the preview shows the first 120,000 characters.

### Project Manager

Select a .uproject or search a parent folder. The overview reads EngineAssociation, file sizes, local Git HEAD and recent Unreal Check scans, builds and backup counts. **GitHub** queries the public GitHub API only for the owner/repository you explicitly enter. It shows the default branch and recent Actions runs. It sends no project contents or login credentials. Snapshot creation, comparison and restoration are described in [Recovery](ASSISTANT.md#recovery).

### AI Code Guardian

Compare your selected C++ project against a separate baseline directory. The report lists deleted files, changed public declarations, new Build.cs dependencies, unusually large rewrites and newly reported diagnostics. It produces a repair prompt for review. The comparison is local and works for manual or AI edits. It cannot determine developer intent or prove behavior is unchanged. The parser normalizes comments and can miss templates, inline bodies, overrides or generated declarations.

### Blueprint Analyzer

Copy one graph selection as text from the editor, then click **Blueprint clipboard**. Review isolated nodes, missing execution inputs, orphaned pins, Tick events, replicated custom events, branch counts and a possible execution cycle. A link outside a partial selection may be valid. A cycle can be intentional. The tool does not read binary Blueprint packages.

### Frame profiler

Select a CSV, then optionally a baseline CSV. Use one sample per frame, a header on the first row and positive FrameMs, FrameTime in milliseconds or FPS. Optional columns include GPUms, CPUms, RAM_MB, VRAM_MB and Fn:FunctionName in milliseconds. Use [the example format](examples/after.csv) when converting trace data. Native .utrace files are not parsed. The timeline groups long captures into at most 60 intervals. Average FPS uses elapsed frame time. Hitch counts use a fixed threshold of 50 ms. Compare equal-length runs under the same conditions. Timing columns measure durations, not utilization. Missing metrics are omitted.

### Editor plugin and Asset Optimizer preview

The optional source plugin targets UE5 editor builds. It is disabled by default and has not been compiled against an installed UE SDK. Try it in a disposable copy first.

1. Close the editor. Extract **UnrealCheck-EditorPlugin.zip** under the game's Plugins folder so the descriptor is at Plugins/UnrealCheck/UnrealCheck.uplugin.
2. Regenerate project files, build the editor target with a compatible C++ toolchain, enable Unreal Check under Edit → Plugins and restart. Remove the plugin and its enabled entry if the test project cannot open.
3. Before packaging, run **Tools → Unreal Check — Scan Project**. This manual scan loads supported assets below /Game. Large projects can consume significant RAM. Cancel between assets if necessary. Before PIE the plugin checks loaded project Blueprints for compiler errors, orphaned pins and isolated execution nodes. Message Log actions open affected assets.
4. In the desktop app, open **Game tools → Asset report** and select Saved/UnrealCheck/assets.json. A completed editor scan replaces this generated report.

The report highlights packages with no registered package referencers, large textures, collision settings, flat bounds and dense static meshes without Nanite or additional LODs. Check imported models regardless of authoring tool. The texture estimate assumes one uncompressed RGBA8 base level. Actual resident memory depends on compression, mipmaps, streaming and platform. Material instances with a common parent may have different overrides. A zero reference count does not prove an asset can be deleted. No game assets are rewritten or removed.

### Packaging Doctor

Select the .uproject, then optionally select a staged build and a packaging log. Inspect project defaults, explicit cook maps, GameMode asset paths, Shipping settings and debugging calls. Staged analysis reports large files, developer files and unresolved runtime dependency basenames from available .target receipts. Packaging diagnostics use the error resolver. Inherited settings, command-line overrides, platform libraries and cooked archives need separate checks. Test the final package on a clean target machine.

### Automation test generator

Choose **Generate tests** and a new folder. Inspect UnrealCheckTests.cpp and scenarios.json. The C++ tests check reflected classes, UFUNCTION registration and RPC flags. The JSON file suggests behavior tests, including inventory boundaries where relevant. It does not assert game-specific rules. Work in a test branch, copy the reviewed C++ file to a suitable editor test module, add the required module dependencies and compile. Use **Run UE tests** to run the UnrealCheck group in a trusted project with NullRHI. The runner waits up to 15 minutes. It records the process output and checks the exported index.json for explicit test results.

### Multiplayer Test Lab

Choose your UE installation and an existing map such as /Game/Maps/Level. Set 1–4 clients, outgoing packet lag in ms, packet loss percentage, session duration in seconds, server startup delay and an unused UDP port. The suggested starting settings are 2, 0, 0, 60, 12, 7777. The launch plan binds the server to loopback and uses windowed local clients. Use a game configuration compatible with local networking. Verify network emulation in the engine logs. A delay is not a readiness handshake.

The optional reconnect drill stops the first client and starts another halfway through. It does not guarantee identity or session persistence. Pre-restart output is kept separately. The tool terminates processes it started when the time expires. Keep the application open until cleanup completes. Logs and report.json live under ~/.unreal-check in the project's sessions folder.

For synchronization comparisons, emit the same phase-specific key on each expected peer after state has settled. Use distinct keys for successive observations.

```cpp
UE_LOG(LogTemp, Display, TEXT("UE_CHECK hunt.01.exitLocked=%s"),
    bExitLocked ? TEXT("true") : TEXT("false"));
```

The last value of each key per log is compared. Missing peers, divergent values and runtime errors require review. Do not compare intentionally private events such as one player's hallucination as global state. A match confirms only the selected observations. **Compare logs** also accepts previously saved local log files.
