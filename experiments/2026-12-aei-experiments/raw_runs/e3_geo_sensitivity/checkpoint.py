"""Run and publish each frozen path separately so a stopped batch is resumable."""
import argparse
import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

from run_sensitivity import E1, HERE, aggregate, dump, load, registration


def publish(paths):
    result = aggregate(paths)
    dump(HERE / 'sensitivity.json', result)
    with (HERE / 'sensitivity.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, list(result['rows'][0]), lineterminator='\n')
        writer.writeheader()
        for row in result['rows']:
            writer.writerow({**row, 'first_collision': json.dumps(row['first_collision'], ensure_ascii=False)})


def measure(path):
    folder = HERE / path['id']
    folder.mkdir(exist_ok=True)
    if (folder / 'solver.json').exists():
        return
    attempt = folder / ('attempt-%02d' % (1 + len(list(folder.glob('attempt-*')))))
    attempt.mkdir()
    dump(attempt / 'path.json', path)
    try:
        child = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(E1 / 'geometry_engine.py'), path['case'], str(attempt)],
                               timeout=3600, capture_output=True, check=False)
        if child.returncode != 0:
            dump(attempt / 'execution_failure.json', {'exit_code': child.returncode})
            return
    except subprocess.TimeoutExpired:
        dump(attempt / 'execution_failure.json', {'status': 'Held', 'reason': '3600 s registered path cap'})
        return
    for name in ('path.json', 'pairs.jsonl', 'solver.json'):
        shutil.copyfile(attempt / name, folder / name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths', nargs='*')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    paths = load(HERE / 'paths.json')
    assert paths == registration()
    if args.check:
        assert aggregate(paths) == load(HERE / 'sensitivity.json')
    else:
        by_id = {record['id']: record for record in paths}
        for key in args.paths or by_id:
            measure(by_id[key])
            publish(paths)
            print(key, 'checkpoint published', flush=True)
