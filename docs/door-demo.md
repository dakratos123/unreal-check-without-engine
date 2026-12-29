# What happens when you break one UE5 door four different ways?

I built Unreal Check while working on a multiplayer horror game. One question kept coming up. If a door looks fine in the header but its replication registration is missing in the implementation, will the checker notice?

The Python CLI caught that one in both versions. Three other mistakes slipped through the earlier version. Here is how to reproduce all four using [Door.h](../tests/Fine/Source/Fine/Door.h) and [Door.cpp](../tests/Fine/Source/Fine/Door.cpp).

| One change per run | [Original f1b70b4](https://github.com/dakratos123/unreal-check-without-engine/tree/f1b70b45d60f7ec188d165cdd841848eb6d0e8dd) | [Preview 9533e77](https://github.com/dakratos123/unreal-check-without-engine/tree/9533e77bb6553170105dacc8720034fb928732a8) |
| --- | --- | --- |
| Remove the registration of bOpen in Door.cpp | Caught | Caught |
| Give ServerOpen both Server and Client targets | Missed | Caught |
| Specify both Reliable and Unreliable | Missed | Caught |
| Include Door.generated.h twice | Missed | Caught |

These are four deliberately chosen regression cases for [PR #5](https://github.com/dakratos123/unreal-check-without-engine/pull/5). They cannot tell us the overall detection rate or how often valid code gets flagged. The preview column refers to that source revision. Older release downloads may give different results.

## Reproduce the comparison

Use Python 3.9+ and Git. From the root of a fresh clone of the current main branch, run the following commands. Use python3 if needed. The worktrees are separate checkouts. The [demo script](door_demo.py) edits a temporary copy of tests/Fine and restores it between runs.

```sh
git fetch origin main pull/5/head
git worktree add --detach ../uc-original f1b70b45d60f7ec188d165cdd841848eb6d0e8dd
git worktree add --detach ../uc-preview 9533e77bb6553170105dacc8720034fb928732a8
python docs/door_demo.py ../uc-original
python docs/door_demo.py ../uc-preview
```

For a single run against the checkout containing the script, use `python docs/door_demo.py`. The output shows each diagnostic or a miss. Both runs started and ended with zero errors. No engine installation is needed for this test.

## A lesson from my game

I also tried the preview on a private sample of 25 C++ files from my game. I introduced the same four kinds of mistakes in a temporary copy of the code, restoring the original content between changes. Each change produced one matching error. The unchanged sample had zero errors and four warnings about replicated arrays. Those warnings need runtime measurements.

The more useful discovery was how easily a partial scan can mislead you. With only eight files, the checker reported eight errors. As I added the files containing the missing implementations and registrations, all eight disappeared without a code fix. Check the scan scope before writing a second implementation.

This was a static scan of a sample. I did not compile or run the game as part of this comparison. The public Door fixture is the repeatable part.

**Can you make it flag a valid RPC?** [Share a minimal example](https://github.com/dakratos123/unreal-check-without-engine/issues/new?template=check.yml) with the UE version, checker revision and expected result. Please use fictional names and leave out private source code.
