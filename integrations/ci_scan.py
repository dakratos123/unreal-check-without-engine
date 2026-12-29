"""GitHub Actions entry point. Never run the project's build scripts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    root = Path(os.environ['GITHUB_WORKSPACE']).resolve()
    project = (root / os.environ['PROJECT_DIR']).resolve()
    strict = os.environ['STRICT'].lower()
    if not project.is_relative_to(root) or not project.is_dir() or strict not in ('true', 'false'):
        raise ValueError('Expected a project folder inside the checkout and true/false for strict mode')
    prefix = '' if project == root else project.relative_to(root).as_posix() + '/'
    report = Path(tempfile.mkdtemp(dir=os.environ['RUNNER_TEMP'])) / 'results.sarif'
    scanner = Path(__file__).resolve().parents[1] / 'unreal_check.py'
    result = subprocess.run([sys.executable, '-E', '-s', str(scanner), str(project),
                             '--format', 'sarif', '--sarif-prefix', prefix, '--output', str(report)])
    if result.returncode not in (0, 1) or not report.is_file():
        return 2
    rows = json.loads(report.read_text(encoding='utf8'))['runs'][0]['results']
    errors = sum(row['level']=='error' for row in rows)
    warnings = len(rows)-errors
    with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf8') as out:
        print(f'report={report}', file=out)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf8') as out:
        print(f'### Unreal Check\n\n{errors} errors · {warnings} warnings', file=out)
    return int(bool(result.returncode or (warnings and strict=='true')))


if __name__ == '__main__':
    sys.exit(main())
