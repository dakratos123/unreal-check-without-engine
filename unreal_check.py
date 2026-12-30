#!/usr/bin/env python3
"""Finds mistakes in Unreal Engine C++ code on a machine without Unreal.

  python unreal_check.py <project folder>             the reflection rules, works for any project
  python unreal_check.py <project folder> --types     also a type check with clang++ against ue_mock.h

Exit code 1 when there is an error. Exit code 2 for incomplete checks. Warnings do not change the exit code.
"""
import html, json, os
from analysis_rules import analyze
import ast_checks
import scan_options
import ue_review as workflow
from collections import defaultdict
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
# Engine callbacks that are UFUNCTIONs already. An override must not repeat the macro.
INHERITED = set('OnRep_ReplicatedMovement OnRep_AttachmentReplication OnRep_Owner OnRep_Instigator OnRep_ReplicateMovement OnRep_PlayerState OnRep_Controller '
                'OnRep_Pawn OnRep_IsActive OnRep_Transform OnRep_Visibility OnRep_IsCrouched OnRep_ReplicatedBasedMovement OnRep_RootMotion '
                'OnRep_MatchState OnRep_GameModeClass OnRep_SpectatorClass OnRep_ReplicatedHasBegunPlay OnRep_ReplicatedWorldTimeSeconds OnRep_ReplicatedWorldTimeSecondsDouble '
                'OnRep_Score OnRep_PlayerName OnRep_PlayerId OnRep_UniqueId OnRep_bIsInactive OnRep_ActivateAbilities'.split())
REFLECTED = re.compile(r'^[ \t]*(UCLASS|USTRUCT)\s*\(([^;{}]*?)\)\s*(?:class|struct)\s+(?:\w+_API\s+)?(\w+)(?:\s+final)?\s*(?::\s*public\s+(\w+)[^{;]*)?(\{)', re.M)
# The length limits keep a damaged file from taking minutes.
PARENS = r'(?:[^()]|\((?:[^()]|\([^()]*\))*\))*'
DEPRECATED = r'(?:UE_DEPRECATED\w*\s*\([^()]*\)\s*)?'
PROPERTY = re.compile(r'UPROPERTY\s*\(('+PARENS+r')\)\s*'+DEPRECATED+r'([\w:<>,\s\*]{1,400}?)\s*\b(\w+)(?:\s*(\[[^\]]*\]))?(?:\s*:\s*\d+)?\s*(?:=[^;]*|\{[^;]*\})?;', re.S)
FUNCTION = re.compile(r'UFUNCTION\s*\(('+PARENS+r')\)\s*'+DEPRECATED+r'((?:virtual|static|FORCEINLINE)\s+)*([\w:<>,\*&\s]{1,400}?)\s*\b(\w+)\s*\(('+PARENS+r')\)(?:\s*(const)\b)?(?:\s*override\b)?\s*([;{])', re.S)

INTERFACE = re.compile(r'UINTERFACE\s*\([^;{}]*?\)\s*class\s+(?:\w+_API\s+)?U(\w+)[^;{]*\{[^{}]*\}\s*;[^{};]*?\bclass\s+(?:\w+_API\s+)?I\1\b[^;{]*\{')


def quiet(text):
    """Brackets and punctuation inside strings would end a macro early. Positions stay the same."""
    return re.sub(r'"(?:\\.|[^"\\\n])*"', lambda m: re.sub(r'[(){};,=]', '_', m[0]), text)


def specifiers(text):
    """Only direct flags count. Ignore quoted values and nested metadata."""
    plain = re.sub(r'"(?:\\.|[^"\\])*"', '', text)
    return {item.strip().lower() for item in re.sub(r'\([^()]*\)', '', plain).split(',')}


def blank(match):
    return re.sub(r'[^\n]', ' ', match[0])


def strip_comments(text):
    """Comments become spaces, so every position and line number stays the same. Strings are left alone."""
    return re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*.*?\*/', lambda m: m[0] if m[0][0] == '"' else blank(m), text, flags=re.S)


def block(text, start):
    """The inside of the braces that open at start."""
    depth = 0
    for token in re.finditer(r""""(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[{}]""", text[start:]):
        if token[0] not in ('{', '}'):
            continue
        i = start + token.start()
        depth += (text[i] == '{')-(text[i] == '}')
        if not depth:
            return text[start+1:i]
    return text[start+1:]


def arguments(text):
    # UPARAM(DisplayName="X") and defaults such as FVector(1, 1, 1) are not parameters of their own.
    text = re.sub(r'\bUPARAM\s*\('+PARENS+r'\)', '', text)
    text = re.sub(r'\('+PARENS+r'\)', '()', text)
    return [a.split('=')[0].strip() for a in re.split(r',(?![^<]*>)', text) if a.strip()]


def includes(text):
    """Includes at the level of the generated one. UHT skips those in a nested #if."""
    found = []; depth = 0
    for m in re.finditer(r'^[ \t]*#[ \t]*(?:(if|endif)|include\s+"([^"]+)")', text, re.M):
        depth += (m[1] == 'if')-(m[1] == 'endif')
        if m[2]:
            found.append((m[2], depth))
    level = max((d for name, d in found if name.endswith('.generated.h')), default=0)
    return [name for name, d in found if d <= level]


def walk(root):
    def fail(error):
        raise error
    for folder, dirs, names in os.walk(root, onerror=fail):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for name in sorted(names):
            yield Path(folder) / name


class Project:
    def __init__(self, root, workers=0, max_mb=0, cache=True):
        self.root = Path(root).resolve()
        if self.root.is_file() and self.root.suffix.lower() in ('.uproject', '.uplugin'):
            self.root = self.root.parent
        if not str(root).strip() or not self.root.is_dir():
            raise ValueError(f'Expected an existing folder, .uproject or .uplugin file: {root}')
        self.modules = sorted({p.parent for p in walk(self.root) if p.name.endswith('.Build.cs')})
        self.owner = {}
        self.files = {}
        for module in self.modules:
            for f in walk(module):
                if f.suffix in SOURCES and f.is_file() and not f.is_symlink():
                    self.owner[f] = module
        self.files = scan_options.read_sources(self.owner,strip_comments,workers,max_mb,cache)
        self.problems = []
        self.generated = {}      # file -> [(position of GENERATED_BODY, what UHT would put there)]

    def say(self, level, file, text, position, message):
        self.problems.append((level, f'{file.relative_to(self.root)}:{text.count(chr(10), 0, position)+1}', message))

    def rules(self):
        """What UnrealHeaderTool refuses, and a few things that only the linker or a second player would notice."""
        props = {k: set(v.split()) for k, v in ENGINE.items()}; parent = dict(PARENT); classes = []; where = {}
        for file, text in self.files.items():
            if file.suffix != '.h':
                if file.suffix == '.cpp':
                    first = re.search(r'#include\s+"([^"]+)"', text)
                    if first and Path(first[1]).name != file.stem+'.h' and any(o.name == file.stem+'.h' for o in self.files):
                        self.say('warning', file, text, first.start(), f'{file.stem}.h should be the first include')
                continue
            text = quiet(text); reflected = list(REFLECTED.finditer(text)); names = includes(text)
            if re.search(r'^\s*(UCLASS|USTRUCT|UINTERFACE)\s*\(', text, re.M) or file.stem+'.generated.h' in names:   # UENUM alone does not need it
                if file.stem+'.generated.h' not in names:
                    self.say('error', file, text, 0, f'reflected type, but {file.stem}.generated.h is not included')
                elif names.count(file.stem+'.generated.h') > 1:
                    copies = list(re.finditer(r'^[ \t]*#include\s+"'+re.escape(file.stem)+r'\.generated\.h"', text, re.M))
                    if len(copies)>1 and not re.search(r'^\s*#\s*(?:if|elif|else|endif)', text[copies[0].end():copies[1].start()], re.M):
                        self.say('error', file, text, copies[1].start(), 'duplicate generated include')
                elif names[-1] != file.stem+'.generated.h':
                    self.say('error', file, text, text.index('.generated.h'), 'the generated include must be the last one')
            for m in reflected:
                inside = block(text, m.start(5)); base = m.start(5)+1
                classes.append((file, text, m, inside, base)); props.setdefault(m[3], set())
                if m[4]:
                    parent[m[3]] = m[4]
                for p in PROPERTY.finditer(inside):
                    props[m[3]].add(p[3]); where.setdefault((m[3], p[3]), p.start())

        def ancestors(name):
            seen = set()
            while name and name not in seen:
                seen.add(name); yield name; name = parent.get(name)

        code = '\n'.join(t for f, t in self.files.items())
        registered = set(re.findall(r'DOREPLIFETIME(?!_ACTIVE_OVERRIDE|_CHANGE)\w*\s*\(\s*(\w+)\s*,\s*(\w+)', code))
        callbacks = defaultdict(set)
        for _, _, match, content, _ in classes:
            for fn in FUNCTION.finditer(content):
                if fn[3].strip() == 'void':
                    callbacks[match[3]].add(fn[4])
        for src in self.files.values():
            for reg in re.finditer(r'\b(\w+)::GetLifetimeReplicatedProps\s*\([^)]*\)\s*(?:const\s*)?\{', src):
                scope = block(src, reg.end()-1)
                for field in re.findall(r'DOREPLIFETIME(?!_ACTIVE_OVERRIDE|_CHANGE)\w*\s*\(\s*ThisClass\s*,\s*(\w+)', scope):
                    registered.add((reg[1], field))
        for file, text in self.files.items():
            for m in INTERFACE.finditer(quiet(text)) if file.suffix == '.h' else ():
                inside = block(quiet(text), m.end()-1)
                for q in FUNCTION.finditer(inside):
                    # Without a declaration UHT writes an empty default. A declared one needs a body.
                    body = q[4]+r'_Implementation\s*\('
                    if 'blueprintnativeevent' in specifiers(q[1]) and re.search(r'\b'+body, inside) \
                            and not re.search(r'\b'+body+PARENS+r'\)[^;{]*(?:\{|\bPURE_VIRTUAL\b|=\s*0)', inside) \
                            and not re.search(r'\bI'+m[1]+'::'+body+r'[^;{}]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{', code):
                        self.say('error', file, text, m.end()+q.start(), f'I{m[1]}::{q[4]}_Implementation has no body')
        for file, text, m, inside, base in classes:
            for field in re.findall(r'DOREPLIFETIME(?!_ACTIVE_OVERRIDE|_CHANGE)\w*\s*\(\s*ThisClass\s*,\s*(\w+)', inside):
                registered.add((m[3], field))
            kind, name = m[1], m[3]; made = []; functions = set()
            say = lambda level, position, message: self.say(level, file, text, position, f'{name}{message}')
            body = re.search(r'GENERATED_(?:UCLASS_|USTRUCT_)?BODY\s*\(\s*\)', inside)
            body_macro = body[0] if body else ''
            if not body:
                say('error', m.start(), ': GENERATED_BODY() is missing')
            if not re.match('[AU][A-Z]' if kind == 'UCLASS' else 'F[A-Z]', name):
                say('error', m.start(), ': the name needs the prefix '+('A or U' if kind == 'UCLASS' else 'F'))
            for p in PROPERTY.finditer(inside):
                spec, kind_of, field, at = p[1], ' '.join(p[2].split()), p[3], base+p.start(); what = '::'+field
                for c in list(ancestors(name))[1:]:
                    if field in props.get(c, ()):
                        say('error', at, f'{what}: a property of {c} has the same name')
                flags = specifiers(spec)
                if {'blueprintreadonly','blueprintreadwrite'} <= flags:
                    say('error', at, f'{what}: choose either BlueprintReadOnly or BlueprintReadWrite')
                if len(flags & {'editanywhere','editinstanceonly','editdefaultsonly',
                                'visibleanywhere','visibleinstanceonly','visibledefaultsonly'}) > 1:
                    say('error', at, f'{what}: choose only one Edit or Visible property specifier')
                if 'std::' in kind_of:
                    say('error', at, f'{what}: UHT does not know {kind_of}')
                if re.search(r'\b(size_t|unsigned|long|short|char)\b', kind_of):
                    say('error', at, f'{what}: use a sized type, not {kind_of}')
                if kind_of.endswith('*'):
                    say('warning', at, f'{what}: raw pointer, TObjectPtr is preferred')
                if re.search(r'\bBlueprintRead(Only|Write)\b', spec, re.I):
                    if re.fullmatch(r'(?:const )?(uint16|uint32|uint64|int8|int16)', kind_of) and not re.search(r'\w\s*:\s*\d+\s*(?:=[^;]*)?;$', p[0]):   # a bit field is a bool
                        say('error', at, f'{what}: Blueprints have no {kind_of}')
                    access = re.findall(r'\b(public|private|protected)\s*:', inside[:p.start()])
                    if not access and 'UCLASS_BODY' in body_macro:   # this macro ends with public:
                        access = ['public']
                    if kind == 'UCLASS' and (not access or access[-1] == 'private') and not re.search(r'AllowPrivateAccess', spec, re.I):
                        say('error', at, f'{what}: a Blueprint property cannot be private')
                if re.search(r'\bReplicated(Using)?\b', spec, re.I):
                    notify = re.search(r'ReplicatedUsing\s*=\s*(\w+)', spec, re.I)
                    if notify and not (notify[1] in INHERITED and not re.search(r'\b'+notify[1]+r'\s*\(', inside)) and not any(notify[1] in callbacks[c] for c in ancestors(name)) \
                            and not re.search(r'\b'+notify[1]+r'\s*\([^;{}]*\)\s*(?:const\s*)?override\b', inside):
                        say('error', at, f'{what}: {notify[1]} is not a UFUNCTION')
                    if kind == 'UCLASS' and (name, field) not in registered:
                        # An actor always needs it. A plain UObject may be sent by its owner in another way.
                        root = list(ancestors(name))[-1]
                        say('warning' if root == 'UObject' and not any(c == name for c, _ in registered) else 'error', at, f'{what}: replicated, but there is no DOREPLIFETIME for it')
            for q in FUNCTION.finditer(inside):
                spec, result, called, given, const, end = q[1], ' '.join(q[3].split()), q[4], arguments(q[5]), q[6], q[7]
                at = base+q.start(); what = '::'+called; const = ' const' if const else ''
                for a in given:
                    last = re.search(r'(\w+)$', a)
                    for c in () if 'static' in q[0][:q[0].index(q[4])].split() else ancestors(name):   # UHT allows it in static functions
                        # Shipped plugins show that UHT accepts it when the property comes later in the same class.
                        if last and last[1] in props.get(c, ()) and not (c == name and where.get((c, last[1]), -1) > q.start()):
                            say('error', at, f'{what}: the parameter {last[1]} repeats a property of {c}')
                    if 'std::' in a:
                        say('error', at, f'{what}: UHT does not know {a}')
                if called in functions:
                    say('error', at, f'{what}: a UFUNCTION cannot be overloaded')
                functions.add(called)
                if re.search(r'\bBlueprint(Callable|Pure)\b', spec, re.I) and 'category' not in spec.lower():
                    say('warning', at, f'{what}: no Category')
                need = None
                flags = specifiers(spec)
                routes = flags & {'server','client','netmulticast'}
                if routes:
                    if len(routes)>1:
                        say('error', at, f'{what}: choose a single RPC target (Server, Client or NetMulticast)')
                    if {'reliable','unreliable'} <= flags:
                        say('error', at, f'{what}: an RPC cannot be both Reliable and Unreliable')
                    if not flags & {'reliable','unreliable'}:
                        say('error', at, f'{what}: an RPC must be Reliable or Unreliable')
                    if result != 'void':
                        say('error', at, f'{what}: an RPC cannot return a value')
                    if end == '{':
                        say('error', at, f'{what}: the body of an RPC is called {called}_Implementation')
                    if any('&' in a and 'const' not in a for a in given):
                        say('error', at, f'{what}: an RPC cannot have an out parameter')
                    need = f'virtual void {called}_Implementation({", ".join(given)});'
                    if 'withvalidation' in flags:
                        validator = re.escape(called) + r'_Validate\s*\([^;{}]*\)\s*(?:const\s*)?(?:override\s*)?\{'
                        if not re.search(r'\b'+name+r'::'+validator, code) and not re.search(r'\b'+validator, inside):
                            say('error', at, f'{what}_Validate has no body')
                        if not re.search(r'\b'+called+r'_Validate\s*\(', inside):
                            made.append(f'virtual bool {called}_Validate({", ".join(given)});')
                elif 'blueprintnativeevent' in flags:
                    need = f'virtual {result} {called}_Implementation({", ".join(given)}){const};'
                if need:
                    if not re.search(called+r'_Implementation\s*\('+PARENS+r'\)', inside):
                        made.append(need)
                    if not re.search(r'\b'+name+'::'+called+r'_Implementation\s*\([^;{}]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{', code) and not re.search(called+r'_Implementation\s*\('+PARENS+r'\)[^;{]*(?:\{|\bPURE_VIRTUAL\b)', inside):
                        say('error', at, f'{what}_Implementation has no body')
            if body:
                shape = (f'public: using ThisClass={name}; using Super={m[4] or "UObject"}; static UClass* StaticClass(); '+' '.join(made)+' private:'
                         if kind == 'UCLASS' else 'static UScriptStruct* StaticStruct();')
                self.generated.setdefault(file, []).append((base+body.start(), base+body.end(), shape))

    def types(self, clang, ast=False):
        """Every .cpp through clang++ against ue_mock.h."""
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            paths = {f: work/'src'/f.relative_to(self.root) for f in self.files}
            names = defaultdict(list)
            for f in paths:
                names[f.name].append(f)
            mock = work/'ue_mock.h'
            shutil.copy(HERE/'ue_mock.h', mock)
            empty = work/'empty.h'
            empty.write_text('')
            include = re.compile(r'^[ \t]*#[ \t]*include[ \t]*"([^"\n]+)"', re.M)
            for file, stripped in self.files.items():
                target = paths[file]
                target.parent.mkdir(parents=True, exist_ok=True)
                text = scan_options.read_text(file)
                edits = list(self.generated.get(file, ()))
                for inc in include.finditer(stripped):
                    name = inc[1].replace('\\', '/')
                    relative = Path(os.path.normpath(file.parent / name))
                    options = names[Path(name).name]
                    matches = [f for f in options if f.as_posix().endswith('/'+name)] or options
                    local = [f for f in matches if self.owner[f] == self.owner[file]]
                    matches = local or matches
                    if relative in paths:
                        header = paths[relative]
                    elif name.endswith('.generated.h'):
                        header = empty
                    elif len(matches) == 1:
                        header = paths[matches[0]]
                    elif matches:
                        self.say('error', file, stripped, inc.start(), f'Ambiguous include "{name}". Use a more specific path.')
                        header = empty
                    else:
                        header = mock
                    edits.append((*inc.span(1), Path(os.path.relpath(header, target.parent)).as_posix()))
                for start, end, replacement in sorted(edits, reverse=True):
                    text = text[:start]+replacement+text[end:]
                display = file.relative_to(self.root).as_posix()
                target.write_text(('#pragma once\n' if file.suffix == '.h' else '')+
                                  f'#line 1 {json.dumps(display, ensure_ascii=False)}\n'+text, encoding='utf-8')
            macros = sorted(set(re.findall(r'\b(\w+_API)\b', '\n'.join(self.files.values()))))
            flags = [clang, '-std=c++20', '-fsyntax-only', '-fno-exceptions', '-Wall', '-Wextra', '-Wshadow-all', '-Wno-unused-parameter', '-Wno-unused-variable',
                     '-Wno-unused-private-field', '-Wno-undefined-var-template', '-Wno-undefined-inline', '-Wno-undefined-internal', '-Wno-shadow-uncaptured-local',
                     '-Wno-overloaded-virtual', '-ferror-limit=20', '-fno-caret-diagnostics', '-I'+str(work)]+[f'-D{m}=' for m in macros]
            seen = set()
            for file, target in paths.items():
                if file.suffix != '.cpp':
                    continue
                try:
                    result = subprocess.run(flags+[str(target)], capture_output=True,
                                            encoding='utf-8', errors='replace', timeout=120,
                                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                except subprocess.TimeoutExpired as exc:
                    raise RuntimeError(f'Clang timed out checking {file}') from exc
                if ast and not result.returncode and 'Tick' in self.files[file]:
                    for line,tip in ast_checks.run(flags,target,file,self.files[file]):
                        self.problems.append(('warning',f'{file.relative_to(self.root)}:{line}','[AST] '+tip))
                failed = False
                for line in result.stderr.splitlines():
                    m = re.match(r'(.+?):(\d+):\d+: (?:fatal )?(error|warning): (.*)', line)
                    if not m:
                        continue
                    failed |= m[3] == 'error'
                    if line in seen:
                        continue
                    seen.add(line)
                    said = m[4]
                    if re.search(r'^(no member named|use of undeclared|unknown type|unknown class|no matching|member access into incomplete)', said):
                        said += '   (misspelled, or not declared in ue_mock.h yet)'
                    self.problems.append((m[3], f'{m[1]}:{m[2]}', said))
                if result.returncode and not failed:
                    raise RuntimeError(f'Clang failed on {file} ({result.returncode}): {result.stderr[:600]}')


def scan(path, types=False, version="auto", ast=False, *, workers=0, max_mb=0, cache=True, packs=(), ignore=()):
    types = types or ast
    project = Project(path,workers,max_mb,cache)
    if not project.modules:
        raise ValueError('No *.Build.cs found. Select a C++ project or plugin containing module sources.')
    if not project.files:
        raise ValueError('Modules found but no source files to check.')
    project.rules()
    version = analyze(project, version, sys.modules[__name__])
    if types:
        clang = shutil.which('clang++')
        if not clang:
            raise RuntimeError('Type check unavailable. Install clang++ on PATH or run without --types.')
        if not any(f.suffix == '.cpp' for f in project.files):
            raise ValueError('Type check requires at least one .cpp file.')
        project.types(clang, ast)
    scan_options.custom(project,packs,ignore)
    errors = sum(level == 'error' for level, _, _ in project.problems)
    return dict(ast=ast, version=version, modules=len(project.modules), files=len(project.files), types=types,
                errors=errors, warnings=len(project.problems)-errors,
                findings=[dict(level=l, location=w, message=m) for l,w,m in project.problems])


def render(report, fmt='text', hide=False):
    rows = [r for r in report['findings'] if not hide or r['level']=='error']
    if fmt == 'sarif':
        return workflow.sarif(rows)
    if fmt == 'json':
        return json.dumps(dict(report, findings=rows), indent=2, ensure_ascii=False)
    summary = '{modules} modules, {files} files, {errors} errors, {warnings} warnings.'.format(**report)
    lines = ['{location}: {level}: {message}'.format(**r) for r in rows]
    if fmt == 'html':
        items = ''.join('<li class="'+r['level']+'">'+html.escape(line)+'</li>' for r,line in zip(rows,lines))
        return ('<!doctype html><meta charset="utf-8"><title>Unreal Check</title>'
                '<style>body{font:16px system-ui;margin:4%;color:#18314d}li{padding:9px;overflow-wrap:anywhere}'
                '.error{color:#ac2034}.warning{color:#875301}</style><h1>Unreal Check</h1>'
                f'<p>{summary}</p><p>Clang check: {"yes" if report["types"] else "no"}</p><ol>{items}</ol>')
    return '\n'.join(lines+[summary])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('project', help='directory, .uproject or .uplugin')
    p.add_argument('--ram-mb',type=int,help='optional process memory limit on Windows or Linux')
    p.add_argument('--workers', type=int, default=0, help='source reader threads, 0 = automatic')
    p.add_argument('--max-source-mb',type=int,default=0,help='stop before loading larger C++ source sets')
    p.add_argument('--no-cache',action='store_true')
    p.add_argument('--rules',action='append',default=[],type=Path,help='load a JSON rule pack')
    p.add_argument('--ignore',action='append',default=[],help='suppress tagged advisory code')
    p.add_argument('--ast', action='store_true', help='inspect Clang Tick ASTs (implies --types)')
    p.add_argument('--ue', default='auto', help='auto or 5.x')
    p.add_argument('--types', action='store_true', help='also check the types, requires clang++')
    p.add_argument('--no-warnings', action='store_true')
    p.add_argument('--format', choices=['text','json','html','sarif','ai'], default='text')
    p.add_argument('--changed', metavar='REF', help='report changed and untracked paths relative to REF')
    p.add_argument('--baseline', type=Path, help='only findings absent from this JSON report')
    p.add_argument('--output', type=Path)
    p.add_argument('--sarif-prefix',default='',help='repository-relative directory with trailing slash')
    edits = p.add_mutually_exclusive_group()
    edits.add_argument('--preview',action='store_true')
    edits.add_argument('--fix',action='store_true',help='apply eligible generated header edits with backups')
    edits.add_argument('--undo',action='store_true',help='restore last generated header edit batch')
    a = p.parse_args()
    try:
        if a.ram_mb is not None:
            if a.fix or a.undo:
                raise ValueError("Use --ram-mb for read-only checks only")
            scan_options.limit_memory(a.ram_mb)
        root = workflow.root_of(a.project)
        if a.undo:
            workflow.undo(root)
            print('Restored last batch.')
            return 0
        def collect():
            report = scan(a.project, a.types, a.ue, a.ast, workers=a.workers, max_mb=a.max_source_mb,
                          cache=not a.no_cache, packs=a.rules, ignore=a.ignore)
            if a.changed:
                paths=workflow.changed(root,a.changed)
                report=workflow.subset(report,[r for r in report['findings'] if workflow.location(r)[0] in paths])
            if a.baseline:
                previous=json.loads(a.baseline.read_text(encoding='utf-8-sig'))
                report=workflow.subset(report,workflow.compare(report,previous)[0])
            return report
        report=collect()
        if a.preview or a.fix:
            plans=[plan for row in report['findings'] if (plan:=workflow.propose(root,row))]
            if a.preview:
                print(workflow.preview(plans) or 'No eligible edits.')
                return int(bool(report['errors']))
            if plans:
                print('Backup:',workflow.apply(root,plans),file=sys.stderr)
                report=collect()
        if hasattr(sys.stdout, 'reconfigure'):      # a console without the letter must not stop the check
            sys.stdout.reconfigure(**(dict(errors='replace') if a.format == 'text' else dict(encoding='utf-8')))
        rows=[r for r in report['findings'] if not a.no_warnings or r['level']=='error']
        if a.format=='ai':
            output=workflow.prompt(root,report,rows)
        elif a.format=='sarif':
            output=workflow.sarif(rows,a.sarif_prefix)
        else:
            output=render(report,a.format,a.no_warnings)
        if a.output:
            a.output.write_text(output+'\n',encoding='utf-8')
        else:
            print(output)
        return int(bool(report['errors']))
    except MemoryError:
        print('Check incomplete: memory limit reached',file=sys.stderr)
        return 2
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        print(f'Check incomplete: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
