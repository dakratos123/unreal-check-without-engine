#!/usr/bin/env python3
"""Turns a huge Unreal log into the few lines worth reading.

  python log_summary.py <log file or folder> [most lines, 40 if left out]

Reads build, cook, package and game logs, also in UTF-16. Every error is printed once with how often it came, in the order in which
it appeared: the first one is usually the cause and the rest follow from it.
"""
import re, sys
from pathlib import Path
BAD = re.compile(r'fatal error|\berror (?:C|LNK|MSB|UHT)\d+|\bError:|: error[ :]|Assertion failed|Unhandled Exception|EXCEPTION_ACCESS|BUILD FAILED|LogOutputDevice: Error|Ensure condition failed')
SOFT = re.compile(r'\bwarning (?:C|LNK)\d+|LogScript: Warning|Failed to load|Can.t find file')
GOOD = re.compile(r'BUILD SUCCESSFUL|Result: Succeeded|Success - 0 error')
def key(line):
    line = re.sub(r'^\s*(?:\[[^\]]*\])+', '', line)                    # time and frame
    line = re.sub(r'\b0x[0-9a-fA-F]+\b|(?<!\w)\d{4,}\b', '#', line)     # addresses and long numbers
    return line.strip()
def read(path):
    raw = path.read_bytes()
    return raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8', 'replace').splitlines()
def report(path, most):
    lines = read(path); found = {}; soft = {}; good = []
    for n, line in enumerate(lines, 1):
        if GOOD.search(line): good.append(line.strip()[:160])
        store = found if BAD.search(line) else soft if SOFT.search(line) else None
        if store is not None:
            k = key(line); store.setdefault(k, [n, 0, re.sub(r'^\s*(?:\[[^\]]*\])+', '', line).strip()]); store[k][1] += 1
    print(f'== {path.name}: {len(lines)} lines, {sum(v[1] for v in found.values())} errors ({len(found)} different), {len(soft)} different warnings')
    for line in good[-3:]: print('   ok', line)
    if found:
        first = min(v[0] for v in found.values())
        print('   -- around the first error'); [print(f'   {i+1}: {lines[i].strip()[:240]}') for i in range(max(0, first-3), min(len(lines), first+3))]
    for store, name in ((found, 'errors'), (soft, 'warnings')):
        room = most if store is found else most//4
        if store: print('   --', name)
        for n, count, said in list(store.values())[:room]: print(f'   {n}{f" ({count}x)" if count > 1 else ""}: {said[:240]}')
        if len(store) > room: print(f'   ... and {len(store)-room} more')
if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path)
    parser.add_argument('limit', type=int, nargs='?', default=40)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error('Limit must be positive.')
    where = args.path
    try:
        logs = sorted(p for p in where.rglob('*') if p.is_file() and p.suffix.lower() in ('.log', '.txt')) if where.is_dir() else [where]
        if not logs:
            parser.error('No .log or .txt files found.')
        for path in logs:
            report(path, args.limit)
    except OSError as exc:
        parser.error(str(exc))
