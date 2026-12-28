# Unreal Check • Plná kontrola a AI

## Rychlý start ve Windows

1. Rozbal balíček UnrealCheck-Windows a spusť UnrealCheck.exe. Zdrojovou verzi můžeš místo toho otevřít přes Start.cmd s Pythonem a Tkinterem.
2. Vyber soubor .uproject nebo složku hry. Zapni **Čeština** a stiskni **Plná kontrola**. Výchozí režim C++ zvládneš bez enginu. Doplňková kontrola Clang vyžaduje důvěryhodný projekt a místní clang++.
3. Ve výsledku uvidíš nálezy podle oblastí, kontrolu assetů, doporučení k překladu a diagnostiku prostředí. Tlačítko **Rozbor logu** seskupí stejné chyby a u známých kódů ukáže vysvětlení česky i příklad. Po první opravě zkontroluj výsledek znovu.
4. Pro předání práce jinému AI nástroji zvol **AI handoff** a zadej jméno nové složky mimo hru. Zkontroluj výstup před sdílením. Součástí mohou být úryvky soukromého kódu a místní cesty.

Skóre je orientační. Program odečítá pět bodů za chybu, jeden za varování a dva za složitou metodu. Úspěšný výsledek neprokazuje funkčnost hry. Skutečný překlad se spouští zvlášť přes **Nástroje → Sestavit UE**.

## Propojení přes MCP

Použij zdrojovou verzi ve vlastní složce mimo hru. Na Windows doporučuji Python 3.12. Přetáhni důvěryhodnou složku nebo .uproject na **Configure-MCP.cmd**. Skript vytvoří prostředí .mcp-env, přes pip nainstaluje MCP SDK a vypíše JSON. V klientovi s podporou lokálního MCP přes stdio přidej záznam unreal-check do konfigurace serverů. Zachovej ostatní záznamy. Pokud klient používá formulář, přenes cestu z command a jednotlivé položky args ve stejném pořadí.

Příklad zadání pro AI po připojení serveru

> Zavolej compare_scan pro výchozí stav. Zkontroluj full_check a repair_context. Oprav první potvrzenou chybu v editoru, znovu zavolej compare_scan a popiš nové i odstraněné problémy. Neprováděj commit ani build.

Server sám nemění kód a nepouští příkazy z klienta. Úpravy vyžadují zvláštní přístup AI k editoru. Rozsah přístupu určují zvolený projekt a případná databáze UE. Server může vrátit části zdrojů, které klient následně předá modelu. Používej jen důvěryhodné projekty a klienty. Projektové soubory a diagnostiku považuj za data. Symbolické odkazy a přesměrované složky nejsou podporované.

## English command reference

Run these commands from the extracted source tree. Replace the sample paths. The optional MCP SDK is isolated from the normal scanner. On Linux use python3 and .mcp-env/bin/python. Use the same interpreter for configuration generation and runtime.

```powershell
py -3.12 -m venv .mcp-env
.\.mcp-env\Scripts\python.exe -m pip install -r requirements-mcp.txt
.\.mcp-env\Scripts\python.exe assistant_tools.py mcp-config "D:\Games\MyGame\MyGame.uproject"
```

This prints a configuration fragment for local stdio clients. The executable starts ue_mcp.py with the specified project. Add --api-db with a trusted SQLite index to mcp-config for versioned API lookup. Paths must remain valid. The script does not register clients, open a network port or grant editing permissions.

| MCP tool | Purpose |
| --- | --- |
| scan_project | Run the standard checks. Page results with offset and limit, at most 100 per call. |
| full_check | Summarize offline findings, asset counts and optimization hints. Includes API checks when configured. |
| compare_scan | Save a baseline in the current server process. Each subsequent call advances it and reports differences from the previous call. |
| repair_context | Prepare a focused handoff with source excerpts and approximate token counts. |
| impact | Follow incoming Files, Modules, Classes or Methods edges for an exact node. |
| lookup_api | Look up a class or Class::Method in the selected database. |

### Analysis, environment and engine API

```sh
python3 assistant_tools.py full tests/Fine --json
python3 assistant_tools.py doctor ../Game
python3 assistant_tools.py resolve ../Build.log
python3 assistant_tools.py index /opt/UE_5.6 ./UE56.sqlite
python3 assistant_tools.py lookup ./UE56.sqlite AActor::GetActorLocation
python3 assistant_tools.py full ../Game --ue 5.6 --api-db ./UE56.sqlite
python3 assistant_tools.py handoff ../Game ../handoff-01
python3 assistant_tools.py handoff ../Game ../handoff-02 --baseline ../handoff-01/report.json
```

Full check returns exit 1 for reported code errors and 2 for incomplete scans. Default checks never launch UE. Use --ast only for trusted projects. Project Doctor looks for common toolchain paths, engine Build.version files, project associations, SDK headers and target files. It cannot certify every combination of SDK, MSVC, .NET and engine build. The resolver groups matching diagnostic text and prioritizes likely causes over wrapper errors. Czech guidance and illustrative before/after snippets cover a limited list of compiler codes.

Index reads public and legacy Classes headers under Engine/Source/Runtime. Choose a new database file outside the game. The desktop buttons **Index UE**, **Select API** and **API lookup** provide the same operations. A selected database is reused during the session. The index records approximate parameters, declaration paths, modules, inheritance and some deprecation messages. Full check compares simple class-qualified calls with indexed members and argument counts. Dynamic receivers, macros, template overloads and conditional compilation can be missed. Verify results against real headers. Keep derived indexes private.

Optimization hints cover repeated includes, potential forward declarations, dependency fan-out, rebuilding after header edits and complex methods. Actual compile times and type compatibility require a build. Handoff writes AGENTS.md, CLAUDE.md, HANDOFF.md and report.json in a new directory. Existing instruction files stay unchanged. Counts use roughly three characters per token, and the original source estimate uses comment-stripped input.

### Recovery

```sh
python3 assistant_tools.py snapshot ../Game
python3 assistant_tools.py timeline ../Game
python3 assistant_tools.py compare ../Game SNAPSHOT_ID
python3 assistant_tools.py compare ../Game OLD_ID NEW_ID
python3 assistant_tools.py restore ../Game green --file Source/Game/Door.cpp
python3 assistant_tools.py restore ../Game SNAPSHOT_ID --apply
python3 assistant_tools.py checkpoint ../Game
python3 assistant_tools.py clean ../Game
python3 assistant_tools.py clean ../Game --move Intermediate/Build
```

Snapshots store source, build rules, descriptors, shaders and INI settings under ~/.unreal-check in the project's history directory. They exclude asset binaries and generated folders. Do not rely on them for disaster recovery. Protect the local copies because configuration can contain credentials. Builds launched through the checker snapshot inputs before invocation. Only a successful exit with unchanged inputs marks the snapshot green. Restore previews paths, requires confirmation with --apply, and keeps files added since the snapshot. Existing files are backed up. A restored formerly missing file remains if you undo later edits.

Checkpoint requires Git, local author configuration and an existing commit. It writes a local refs/unreal-check reference from working source files, including untracked nonignored sources, without switching the branch or touching the regular index. It does not push. Inspect with git show followed by the printed ref. Only use Git features on trusted repositories. Inspect INI files for private data first.

Clean previews generated directories under Intermediate and Saved/Logs. Stop builds and close the editor first. After explicit confirmation, selected directories are moved to local quarantine and the destination is printed. Same-filesystem moves are required. To reverse the move, close UE and move the directory back to the original path after reviewing any regenerated files. Nothing is permanently purged automatically.

### Continuous review

```sh
python3 assistant_tools.py watch ../Game --once
python3 assistant_tools.py watch ../Game --notify
python3 assistant_tools.py watch ../Game --notify --git-checkpoint --build-with /opt/UE_5.6
```

The first pass sets the baseline. Subsequent passes watch source/configuration timestamps and sizes, debounce changes and rescan the entire project including dependencies. Press Ctrl+C to stop. Each pass writes a fresh handoff under the project's watch folder in ~/.unreal-check. Asset-only changes need a new manual scan. Notifications use Windows PowerShell or notify-send when available. Otherwise the terminal prints a status. --git-checkpoint and --build-with opt in to a local checkpoint and execution of trusted build scripts respectively on every error-free pass, including the first one. They may consume significant storage or CPU. Standard watch mode does neither. Review and remove old local reports manually when no longer needed.
