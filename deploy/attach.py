"""Launch the standalone attach panel after checking its host cache directory."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / 'compose.attach.yml'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file')
    parser.add_argument('-p', '--project-name', default='cachemire-attach')
    parser.add_argument('-f', '--file', action='append', default=[], help='additional Compose override')
    parser.add_argument('--no-build', action='store_true', help='use the existing panel image')
    args = parser.parse_args()
    compose = ['docker', 'compose', '-p', args.project_name, '-f', str(BASE)]
    if args.env_file:
        compose.extend(['--env-file', args.env_file])
    for override in args.file:
        compose.extend(['-f', override])

    # Let Compose resolve env-file precedence, relative paths and overrides.
    config = subprocess.run([*compose, 'config', '--format', 'json'], stdout=subprocess.PIPE)
    if config.returncode:
        return config.returncode
    panel = json.loads(config.stdout)['services']['panel']
    source = next((v.get('source') for v in panel.get('volumes', [])
                   if v['target'] == '/cache' and v['type'] == 'bind'), None)
    if not source or not Path(source).is_dir():
        print(f'CACHE_DATA must be an existing host directory: {source!r}', file=sys.stderr)
        return 1
    return subprocess.run([*compose, 'up', '-d', '--no-build' if args.no_build else '--build', 'panel']).returncode


if __name__ == '__main__':
    sys.exit(main())
