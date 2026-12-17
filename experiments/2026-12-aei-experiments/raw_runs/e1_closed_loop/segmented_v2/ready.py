"""Recheck live read-only infrastructure and lock the segmented protocol before E1."""
import asyncio
from pathlib import Path
import sys

from segmented import HERE, CASES, FROZEN, P3, dump, ref
from assets import capture, graph_check


async def ready(runs, config):
    for case, item in CASES.items():
        directory = HERE / 'readiness' / case
        directory.mkdir(parents=True)
        result = graph_check(item['port'], config)
        assert all(row['value'] == 'false' for row in result['queries']['telemetry_settings']['rows'])
        result['cad'] = await capture(case, runs / case, directory)
        result['cad'] = {k: result['cad'][k] for k in ('view', 'image', 'tool_names')}
        dump(directory / 'status.json', result)
    files = [*HERE.glob('*.py'), HERE / 'protocol.json', HERE / 'launch.ps1', HERE.parent / 'protocol.json',
             HERE.parent / 'prompt.json', HERE.parent / 'assets.py', HERE.parent / 'gates.py', HERE.parent / 'geometry_engine.py',
             HERE.parent / 'batch.py', HERE.parent / 'transport.py', P3 / 'assembly_plan.schema.json',
             *(FROZEN / case / 'manifest.json' for case in CASES)]
    dump(HERE / 'lock.json', {'files': [ref(file) for file in files]})


if __name__ == '__main__':
    asyncio.run(ready(Path(sys.argv[1]), Path(sys.argv[2])))
