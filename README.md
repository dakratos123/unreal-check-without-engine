# unreal-check-without-engine

Find mistakes in Unreal Engine 5 C++ code **without installing Unreal**. Runs in about a second, on any computer, in CI, or in a cloud
workspace of an AI coding agent. Python 3.9+, no packages needed.

I made it for my own co-op horror game, because I often work on the code on a machine that cannot run Unreal.

## Check the reflection rules

```
python unreal_check.py path/to/YourProject
```

It finds every module by its `*.Build.cs` and reports, with file and line, for example:

- a replicated property without `DOREPLIFETIME`, or a RepNotify that is not a `UFUNCTION`
- an RPC without `Reliable`/`Unreliable`, with a return value, or without its `_Implementation`
- a parameter or a property that repeats a property of the parent class
- a missing `GENERATED_BODY()`, a generated include that is not the last one
- types that UnrealHeaderTool does not know, private Blueprint properties, overloaded `UFUNCTION`s

```
Source/Broken/Lamp.h:11: error: ALamp::bLit: replicated, but there is no DOREPLIFETIME for it
Source/Broken/Lamp.h:22: error: ALamp::ServerSwitch: an RPC must be Reliable or Unreliable
```

Tried on four public Unreal projects with about 1000 source files together: no false errors.

## Check the types too (experimental)

```
python unreal_check.py path/to/YourProject --types
```

Runs every `.cpp` through `clang++` against `ue_mock.h`, a small hand-written stand-in for the engine API. It catches misspelled names and
wrong arguments. **The stand-in knows only a small part of Unreal**, so a new project will first report many names it has not heard of.
Add the declarations you use to `ue_mock.h`, and send them here if you like.

## Shorten a log

```
python log_summary.py Saved/Logs
```

Turns a log of tens of thousands of lines into a few: what surrounds the first error, then every error once with how often it came.

## Limits

- It does not replace a real build. `UINTERFACE` and unusual macros are not understood.
- No engine source code is included. Unreal Engine is a trademark of Epic Games. This project is not affiliated with Epic.

## Tests

`python tests/test_all.py`

## Licence

MIT. Written with the help of Claude.
