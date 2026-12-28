# Help improve Unreal Check

The most useful report is a small example of **valid UE5 code flagged by the checker** or **a mistake the checker missed**.

[Report a check](https://github.com/dakratos123/unreal-check-without-engine/issues/new?template=check.yml) · [Suggest a feature](https://github.com/dakratos123/unreal-check-without-engine/issues/new)

Use fictional class names and share only code you can publish. Strip absolute paths, credentials and game data from logs. Please keep private projects out of public issues.

## Reproduce the include-order demo

1. Download the [source archive](https://github.com/dakratos123/unreal-check-without-engine/releases/latest/download/UnrealCheck-Source.zip) and extract it. Open a terminal there.
2. Copy the entire `tests/Fine` folder next to `unreal_check.py` as `Fine`. Work on that copy.
3. In `Fine/Source/Fine/Door.h`, move `#include "Door.generated.h"` **above** `#include "GameFramework/Actor.h"`.
4. Run each command separately. Use `python3` if needed.

```sh
python unreal_check.py Fine
python unreal_check.py Fine --preview
python unreal_check.py Fine --fix
```

The first scan should flag line 3. Preview shows a diff without writing. The final command changes the copy, makes a backup and rescans. Expect zero findings. Confirm gameplay changes with a real Unreal build.

## Submit a change

Add a small passing and failing example for any rule change. Keep the patch focused and describe what you tested. From the repository root, run the relevant checks from [CI](.github/workflows/tests.yml). The browser test requires Playwright and its Chromium shell.

## Priorities for feedback

- Which replication patterns produce false positives in real projects?
- Which diagnostics need a clearer explanation or a safer preview?
- Does the experimental editor plugin compile for your engine version?

These questions guide future work. There is no scheduled release date.
