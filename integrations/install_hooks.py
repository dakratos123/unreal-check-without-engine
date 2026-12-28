"""Install local hooks in a trusted game repository, only on explicit request."""
import argparse
from pathlib import Path
import shlex
import subprocess
import sys

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('game',type=Path)
args=parser.parse_args()
root=args.game.resolve()
def git(*cmd):
    return subprocess.check_output(['git','-C',str(root),*cmd],text=True).strip()

if not root.is_dir() or Path(git('rev-parse','--show-toplevel')).resolve()!=root:
    parser.error('Choose the top level game repository')
if subprocess.run(['git','-C',str(root),'config','--get','core.hooksPath']).returncode==0:
    parser.error('Custom hook directory is active. Integrate manually.')
hooks=Path(git('rev-parse','--path-format=absolute','--git-path','hooks'))
hooks.mkdir(parents=True,exist_ok=True)
files=[hooks/'pre-commit',hooks/'pre-push']
if any(f.exists() or f.is_symlink() for f in files):
    parser.error('Existing hook detected. No hooks installed.')
cmd=' '.join(shlex.quote(p.as_posix()) for p in (Path(sys.executable),Path(__file__).resolve().parents[1]/'unreal_check.py'))
for f in files:
    with f.open('x',encoding='utf-8',newline='\n') as stream:
        stream.write('#!/bin/sh\n# Unreal Check local hook\nset -eu\n')
        if f.name=='pre-commit':
            stream.write('snapshot=$(mktemp -d)\ntrap \'rm -rf "$snapshot"\' EXIT\ngit checkout-index --all --prefix="$snapshot/"\n')
            stream.write(cmd+' "$snapshot"\n')
        else:
            stream.write('''while read -r local_ref sha remote_ref remote_sha; do
  case "$sha" in *[!0]*) ;; *) continue ;; esac
  snapshot=$(mktemp -d)
  trap 'rm -rf "$snapshot"' EXIT
  GIT_INDEX_FILE="$snapshot/index.tmp" git read-tree "$sha"
  GIT_INDEX_FILE="$snapshot/index.tmp" git checkout-index --all --prefix="$snapshot/"
  '''+cmd+''' "$snapshot"
  rm -rf "$snapshot"
  trap - EXIT
done
''')
    f.chmod(0o755)
    print(f)
