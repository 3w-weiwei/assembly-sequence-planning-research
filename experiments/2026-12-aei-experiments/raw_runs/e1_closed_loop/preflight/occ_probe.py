"""Read both frozen STEP inputs with the native XCAF traversal."""

import hashlib
import json
from pathlib import Path
import platform
import sys
import time

import OCC

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / 'src/vise/harness'))
from src.cad.occ_interference import load_step_occurrences

steps = {'vise': next((REPO / 'data/raw/vise').glob('*_complete.STEP')),
         'battery': REPO / 'data/raw/battery/zongzhuang.STEP'}
records = {}
for case, path in steps.items():
    started = time.perf_counter()
    shapes = load_step_occurrences(path)
    records[case] = {'step': path.relative_to(REPO).as_posix(), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                     'occurrences': len(shapes), 'null_shapes': sum(shape.IsNull() for shape in shapes.values()),
                     'wall_s': time.perf_counter() - started}
conda_meta = Path(sys.prefix) / 'conda-meta'
core = sorted(path.name for path in conda_meta.glob('occt-*.json'))
out = {'python': platform.python_version(), 'pythonocc': OCC.VERSION, 'occt_packages': core, 'cases': records}
(HERE / 'occ.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
assert [(row['occurrences'], row['null_shapes']) for row in records.values()] == [(15, 0), (19, 0)]
