#!/usr/bin/env python3
"""Finds mistakes in Unreal Engine C++ code on a machine without Unreal.

  python unreal_check.py <project folder>             the reflection rules, works for any project
  python unreal_check.py <project folder> --types     also a type check with clang++ against ue_mock.h

Exit code 1 when there is an error. Warnings do not change the exit code.
"""
import argparse, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = ('.h', '.hpp', '.inl', '.cpp')
SKIP = {'Intermediate', 'Binaries', 'Saved', 'DerivedDataCache', 'ThirdParty', '.git'}
# UPROPERTY names of common engine classes: a UFUNCTION parameter must not repeat them.
ENGINE = {
    'AActor': 'PrimaryActorTick bNetTemporary bOnlyRelevantToOwner bAlwaysRelevant bHidden bTearOff ReplicatedMovement Owner NetDriverName Role RemoteRole NetDormancy SpawnCollisionHandlingMethod AutoReceiveInput InputPriority InputComponent NetTag NetUpdateFrequency NetPriority Instigator Children RootComponent Layers ParentComponent Tags bReplicates InitialLifeSpan CustomTimeDilation',
    'APawn': 'BaseEyeHeight AutoPossessPlayer AutoPossessAI AIControllerClass PlayerState LastHitBy Controller PreviousController BlendedReplayViewPitch',
    'ACharacter': 'Mesh CharacterMovement CapsuleComponent BasedMovement AnimRootMotionTranslationScale BaseTranslationOffset CrouchedEyeHeight JumpKeyHoldTime JumpMaxHoldTime',
    'AHUD': 'PlayerOwner Canvas DebugCanvas PostRenderedActors DebugDisplay bShowHUD',
    'UActorComponent': 'PrimaryComponentTick ComponentTags AssetUserData bReplicates bAutoActivate UCSSerializationIndex',
    'AGameModeBase': 'OptionsString GameSession GameState DefaultPlayerName PlayerStateClass DefaultPawnClass',
    'AGameStateBase': 'GameModeClass PlayerArray ReplicatedWorldTimeSeconds'}
PARENT = {'APawn': 'AActor', 'ACharacter': 'APawn', 'AHUD': 'AActor', 'AGameModeBase': 'AActor', 'AGameStateBase': 'AActor'}
REFLECTED = re.compile(r'^(UCLASS|USTRUCT)\(([^\n]*)\)\s*\n\s*(?:class|struct)\s+(?:\w+_API\s+)?(\w+)(?:\s+final)?\s*(?::\s*public\s+(\w+)[^{;]*)?(\{)', re.M)
PROPERTY = re.compile(r'UPROPERTY\((.*?)\)\s*([\w:<>,\s\*]+?)\s*\b(\w+)\s*(\[[^\]]*\])?\s*(?::\s*\d+\s*)?(?:=[^;]*|\{[^;]*\})?;', re.S)
FUNCTION = re.compile(r'UFUNCTION\((.*?)\)\s*((?:virtual|static|FORCEINLINE)\s+)*([\w:<>,\*&\s]+?)\s*\b(\w+)\s*\(([^)]*)\)\s*(const)?\s*(?:override)?\s*([;{])', re.S)


def blank(match):
    return re.sub(r'[^\n]', ' ', match[0])


def strip_comments(text):
    """Comments become spaces, so every position and line number stays the same. Strings are left alone."""
    return re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*.*?\*/', lambda m: m[0] if m[0][0] == '"' else blank(m), text, flags=re.S)


def block(text, start):
    """The inside of the braces that open at start."""
    depth = 0
    for i in range(start, len(text)):
        depth += (text[i] == '{')-(text[i] == '}')
        if not depth:
            return text[start+1:i]
    return text[start+1:]


def arguments(text):
    return [a.split('=')[0].strip() for a in re.split(r',(?![^<]*>)', text) if a.strip()]


class Project:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.modules = sorted({p.parent for p in self.root.rglob('*.Build.cs') if not SKIP & set(p.relative_to(self.root).parts)})
        self.files = {}
        for module in self.modules:
            for f in sorted(module.rglob('*')):
                if f.suffix in SOURCES and f.is_file() and not SKIP & set(f.relative_to(self.root).parts):
                    self.files[f] = strip_comments(f.read_text(encoding='utf-8-sig', errors='replace'))
        self.problems = []
        self.generated = {}      # file -> [(position of GENERATED_BODY, what UHT would put there)]

    def say(self, level, file, text, position, message):
        self.problems.append((level, f'{file.relative_to(self.root)}:{text.count(chr(10), 0, position)+1}', message))

    def rules(self):
        """What UnrealHeaderTool refuses, and a few things that only the linker or a second player would notice."""
        props = {k: set(v.split()) for k, v in ENGINE.items()}; parent = dict(PARENT); classes = []
        for file, text in self.files.items():
            if file.suffix != '.h':
                if file.suffix == '.cpp':
                    first = re.search(r'#include\s+"([^"]+)"', text)
                    if first and Path(first[1]).name != file.stem+'.h' and any(o.name == file.stem+'.h' for o in self.files):
                        self.say('warning', file, text, first.start(), f'{file.stem}.h should be the first include')
                continue
            reflected = list(REFLECTED.finditer(text)); names = re.findall(r'#include\s+"([^"]+)"', text)
            if re.search(r'^\s*(UCLASS|USTRUCT|UENUM|UINTERFACE)\(', text, re.M):
                if file.stem+'.generated.h' not in names:
                    self.say('error', file, text, 0, f'reflected type, but {file.stem}.generated.h is not included')
                elif names[-1] != file.stem+'.generated.h':
                    self.say('error', file, text, text.index('.generated.h'), 'the generated include must be the last one')
            for m in reflected:
                inside = block(text, m.start(5)); base = m.start(5)+1
                classes.append((file, text, m, inside, base)); props.setdefault(m[3], set())
                if m[4]:
                    parent[m[3]] = m[4]
                for p in PROPERTY.finditer(inside):
                    props[m[3]].add(p[3])

        def ancestors(name):
            seen = set()
            while name and name not in seen:
                seen.add(name); yield name; name = parent.get(name)

        code = '\n'.join(t for f, t in self.files.items())
        registered = set(re.findall(r'DOREPLIFETIME\w*\(\s*(\w+)\s*,\s*(\w+)', code))
        for file, text, m, inside, base in classes:
            kind, name = m[1], m[3]; made = []; functions = set()
            say = lambda level, position, message: self.say(level, file, text, position, f'{name}{message}')
            body = re.search(r'GENERATED_(?:UCLASS_|USTRUCT_)?BODY\(\)', inside)
            if not body:
                say('error', m.start(), ': GENERATED_BODY() is missing')
            if not re.match('[AU][A-Z]' if kind == 'UCLASS' else 'F[A-Z]', name):
                say('error', m.start(), ': the name needs the prefix '+('A or U' if kind == 'UCLASS' else 'F'))
            for p in PROPERTY.finditer(inside):
                spec, kind_of, field, at = p[1], ' '.join(p[2].split()), p[3], base+p.start(); what = '::'+field
                for c in list(ancestors(name))[1:]:
                    if field in props.get(c, ()):
                        say('error', at, f'{what}: a property of {c} has the same name')
                if 'std::' in kind_of:
                    say('error', at, f'{what}: UHT does not know {kind_of}')
                if re.search(r'\b(size_t|unsigned|long|short|char)\b', kind_of):
                    say('error', at, f'{what}: use a sized type, not {kind_of}')
                if kind_of.endswith('*'):
                    say('warning', at, f'{what}: raw pointer, TObjectPtr is preferred')
                if re.search(r'\bBlueprintRead(Only|Write)\b', spec):
                    if re.fullmatch(r'(?:const )?(uint16|uint32|uint64|int8|int16)', kind_of):
                        say('error', at, f'{what}: Blueprints have no {kind_of}')
                    access = re.findall(r'\b(public|private|protected)\s*:', inside[:p.start()])
                    if kind == 'UCLASS' and (not access or access[-1] == 'private') and not re.search(r'AllowPrivateAccess', spec):
                        say('error', at, f'{what}: a Blueprint property cannot be private')
                if re.search(r'\bReplicated(Using)?\b', spec):
                    notify = re.search(r'ReplicatedUsing\s*=\s*(\w+)', spec)
                    if notify and not re.search(r'UFUNCTION\([^)]*\)\s*(?:virtual\s+)?void\s+'+notify[1]+r'\s*\(', code):
                        say('error', at, f'{what}: {notify[1]} is not a UFUNCTION')
                    if kind == 'UCLASS' and (name, field) not in registered and ('ThisClass', field) not in registered:
                        say('error', at, f'{what}: replicated, but there is no DOREPLIFETIME for it')
            for q in FUNCTION.finditer(inside):
                spec, result, called, given, const, end = q[1], ' '.join(q[3].split()), q[4], arguments(q[5]), q[6], q[7]
                at = base+q.start(); what = '::'+called; const = ' const' if const else ''
                for a in given:
                    last = re.search(r'(\w+)$', a)
                    for c in () if 'static' in q[0][:q[0].index(q[4])].split() else ancestors(name):   # UHT allows it in static functions
                        if last and last[1] in props.get(c, ()):
                            say('error', at, f'{what}: the parameter {last[1]} repeats a property of {c}')
                    if 'std::' in a:
                        say('error', at, f'{what}: UHT does not know {a}')
                if called in functions:
                    say('error', at, f'{what}: a UFUNCTION cannot be overloaded')
                functions.add(called)
                if re.search(r'\bBlueprint(Callable|Pure)\b', spec) and 'Category' not in spec:
                    say('warning', at, f'{what}: no Category')
                need = None
                if re.search(r'\b(Server|Client|NetMulticast)\b', re.sub(r'"[^"]*"', '', spec), re.I):
                    if not re.search(r'\b(Reliable|Unreliable)\b', spec, re.I):
                        say('error', at, f'{what}: an RPC must be Reliable or Unreliable')
                    if result != 'void':
                        say('error', at, f'{what}: an RPC cannot return a value')
                    if end == '{':
                        say('error', at, f'{what}: the body of an RPC is called {called}_Implementation')
                    if any('&' in a and 'const' not in a for a in given):
                        say('error', at, f'{what}: an RPC cannot have an out parameter')
                    need = f'virtual void {called}_Implementation({", ".join(given)});'
                    if 'WithValidation' in spec:
                        need += f' virtual bool {called}_Validate({", ".join(given)});'
                elif 'BlueprintNativeEvent' in spec:
                    need = f'virtual {result} {called}_Implementation({", ".join(given)}){const};'
                if need:
                    if not re.search(called+r'_Implementation\s*\([^)]*\)', inside):
                        made.append(need)
                    if not re.search(r'\b'+name+'::'+called+r'_Implementation\s*\(', code) and not re.search(called+r'_Implementation\s*\([^)]*\)[^;{]*\{', inside):
                        say('error', at, f'{what}_Implementation has no body')
            if body:
                shape = (f'public: using ThisClass={name}; using Super={m[4] or "UObject"}; static UClass* StaticClass(); '+' '.join(made)+' private:'
                         if kind == 'UCLASS' else 'static UScriptStruct* StaticStruct();')
                self.generated.setdefault(file, []).append((base+body.start(), base+body.end(), shape))

    def types(self, clang):
        """Every .cpp through clang++ against ue_mock.h."""
        with tempfile.TemporaryDirectory() as work:
            work = Path(work); own = {}
            for file in self.files:
                own.setdefault(file.name, file)
            for file in self.files:
                text = file.read_text(encoding='utf-8-sig', errors='replace')
                for start, end, shape in sorted(self.generated.get(file, ()), reverse=True):
                    text = text[:start]+shape+text[end:]
                (work/file.name).write_text(f'#line 1 "{file.relative_to(self.root).as_posix()}"\n'+('#pragma once\n#line 1\n' if file.suffix == '.h' else '')+text, encoding='utf-8')
            for text in self.files.values():
                for name in re.findall(r'#include\s+"([^"]+)"', text):
                    target = work/name; plain = Path(name).name
                    if '..' in Path(name).parts or target.exists():
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if name.endswith('.generated.h'):
                        target.write_text('')
                    elif plain in own:
                        target.write_text(f'#pragma once\n#include "{(work/plain).as_posix()}"\n')
                    else:       # some header of the engine
                        target.write_text('#pragma once\n#include "ue_mock.h"\n')
            shutil.copy(HERE/'ue_mock.h', work/'ue_mock.h')
            macros = sorted(set(re.findall(r'\b(\w+_API)\b', '\n'.join(self.files.values()))))
            flags = [clang, '-std=c++20', '-fsyntax-only', '-fno-exceptions', '-Wall', '-Wextra', '-Wshadow-all', '-Wno-unused-parameter', '-Wno-unused-variable',
                     '-Wno-unused-private-field', '-Wno-undefined-var-template', '-Wno-undefined-inline', '-Wno-undefined-internal', '-Wno-shadow-uncaptured-local',
                     '-Wno-overloaded-virtual', '-ferror-limit=20', '-fno-caret-diagnostics', '-I'+str(work)]+[f'-D{m}=' for m in macros]
            seen = set()
            for file in self.files:
                if file.suffix != '.cpp':
                    continue
                out = subprocess.run(flags+[str(work/file.name)], capture_output=True, text=True).stderr
                for line in out.splitlines():
                    m = re.match(r'(.+?):(\d+):\d+: (?:fatal )?(error|warning): (.*)', line)
                    if m and line not in seen:
                        seen.add(line); said = m[4]
                        if re.search(r'^(no member named|use of undeclared|unknown type|unknown class|no matching|member access into incomplete)', said):
                            said += '   (misspelled, or not declared in ue_mock.h yet)'
                        self.problems.append((m[3], f'{m[1].replace(str(work)+"/", "")}:{m[2]}', said))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('project'); p.add_argument('--types', action='store_true', help='also check the types, needs clang++')
    p.add_argument('--no-warnings', action='store_true')
    a = p.parse_args(); project = Project(a.project)
    if not project.modules:
        sys.exit('No *.Build.cs found, is this an Unreal project?')
    project.rules()
    if a.types:
        clang = shutil.which('clang++')
        if clang:
            project.types(clang)
        else:
            print('clang++ is not installed, only the reflection rules were checked.')
    shown = [x for x in project.problems if x[0] == 'error' or not a.no_warnings]
    for level, where, message in shown:
        print(f'{where}: {level}: {message}')
    errors = sum(x[0] == 'error' for x in project.problems)
    print(f'{len(project.modules)} modules, {len(project.files)} files, {errors} errors, {len(project.problems)-errors} warnings.')
    return bool(errors)


if __name__ == '__main__':
    sys.exit(main())
