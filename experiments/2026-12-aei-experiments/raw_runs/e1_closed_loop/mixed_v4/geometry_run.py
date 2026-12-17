"""Invoke the existing OCC solver in a fresh directory for each online check."""
import hashlib
import os
from pathlib import Path
import subprocess
import time

from assets import CASES, REPO, dump, ref
from transport import packed, read

ENGINE = Path(__file__).resolve().parent.parent / 'geometry_engine.py'


def fresh(case, path, output, time_limit):
    output.mkdir()
    dump(output/'path.json', path)
    scope = {k:path[k] for k in ('moving','static','axis','threshold_mm3','offsets_mm','stop_at_hit')}
    scope.update(step_sha256=ref(REPO/CASES[case]['step'])['sha256'],occ='7.9.0',solver=ref(ENGINE)['sha256'])
    environment = Path(os.environ['AEI_OCC_ROOT'])
    env = {'PATH':os.pathsep.join((str(environment),str(environment/'Library/bin'),str(environment/'Scripts'),os.environ['PATH'])),
           'SYSTEMROOT':os.environ['SYSTEMROOT'],'PYTHONDONTWRITEBYTECODE':'1'}
    started = time.monotonic()
    try:
        process = subprocess.run([str(environment/'python.exe'),'-B','-X','utf8',str(ENGINE),case,str(output)],
                                 timeout=max(1,time_limit),env=env,capture_output=True,check=False)
        if process.returncode or not (output/'solver.json').is_file():
            result={'status':'Held','reason':'OCC process did not produce a complete result','exit_code':process.returncode}
        else:
            result=read(output/'solver.json')
            assert result['step_sha256']==scope['step_sha256'] and result['occ']==scope['occ']
    except subprocess.TimeoutExpired:
        result={'status':'Held','reason':'OCC timeout'}
    pairs=output/'pairs.jsonl'
    result.update(cache_hit=False,wrapper_wall_s=time.monotonic()-started,
                  partial_pairs_retained=pairs.is_file() and pairs.stat().st_size>0 and not (output/'solver.json').exists(),
                  scope_sha256=hashlib.sha256(packed(scope).encode()).hexdigest(),step_id=path.get('step_id'),
                  moving=path['moving'],static=path['static'],axis=path['axis'],terminal_pose=path.get('terminal_pose'),
                  threshold_mm3=path['threshold_mm3'])
    if pairs.is_file() and pairs.stat().st_size:
        result['raw_pairs']=ref(pairs)
    dump(output/'gate.json',result)
    return result
