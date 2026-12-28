# Unreal Check Offline

Install the VSIX in VS Code, install Python 3.9+ and open a trusted local Unreal project. Run **Unreal Check: Scan Project** from the Command Palette. Findings appear in Problems. Set **Unreal Check › On Save** for a rescan after saving C++ files. The scan covers the active workspace folder. This preview uses the bundled Python rules without Clang and requires no engine installation.

To package locally, run the VS Code job commands in the repository workflow from a clean checkout. The generated checker folder and license must be present before running vsce.
