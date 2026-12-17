"""Run the existing Boolean gate algorithm on two synthetic blocks."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from geometry_engine import parallel_common, OCC
from OCC.Core.BRepPrimAPI import BRepPrimAPI_MakeBox
from src.cad import occ_interference

box = BRepPrimAPI_MakeBox(1., 1., 1.).Shape()
with patch.object(occ_interference, '_intersection_volume', side_effect=parallel_common) as call:
    report = occ_interference.sample_interference({'fixed': box}, {'moving': box}, (1., 0., 0.), 3., 1., 1e-6)
    report.update(booleans=call.call_count, occ=OCC.VERSION)
assert report['status'] == 'Rejected' and report['max_interference_volume_mm3'] > .99 and report['booleans'] > 0
(HERE / 'synthetic_occ.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
