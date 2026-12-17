"""Cross-check solver summaries from every saved, unfiltered object-pair row."""
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def recompute(directory):
    spec = read(directory/'path.json')
    report = read(directory/'solver.json')
    scope = read(directory/'input.json')
    assert scope['sampling'] == spec and scope['step']['sha256'] == report['step_sha256']
    expected=[(a,b) for b in spec['moving'] for a in spec['static']]
    peak=0.0
    failed=0
    first=None
    norm=math.hypot(*spec['axis'])
    with (directory/'pairs.jsonl').open(encoding='utf-8') as raw:
        for index,offset in enumerate(spec['offsets_mm']):
            hits=[]
            delta=[axis/norm*offset for axis in spec['axis']]
            for a,b in expected:
                row=json.loads(next(raw))
                assert (row['sample_index'],row['offset_mm'],row['static'],row['moving']) == (index,offset,a,b)
                assert row['translation_mm']==delta
                volume=row['volume_mm3']
                if row['pruned']:
                    assert row['boolean_done'] is None and volume==0
                elif row['boolean_done'] is False:
                    assert volume is None
                    failed += 1
                elif row['boolean_done'] is True and volume > spec['threshold_mm3']:
                    hits.append({'static':a,'moving':b,'volume_mm3':volume})
            if hits and first is None:
                first={'sample_index':index,'offset_mm':offset,'translation_mm':delta,'pairs':hits}
            peak=max(peak,sum(hit['volume_mm3'] for hit in hits))
        assert not raw.readline()
    assert report['complete_grid'] and report['samples_executed']==len(spec['offsets_mm'])
    assert report['first_collision']==first and report['peak_observed_mm3']==peak and report['failed_pairs']==failed
    assert report['status']==('Rejected' if first else 'Held' if failed else 'Accepted')


if __name__=='__main__':
    for path in sorted((HERE/'measurements').glob('*/solver.json')):
        recompute(path.parent)
    manifest = read(HERE/'frozen/manifest.json')
    truth = {r['id']:r['release_permitted'] for r in read(HERE/'frozen/truth.json')['items']}
    result = read(HERE/'results.json')
    fixtures = {r['id']:r for r in manifest['fixtures']}
    assert set(fixtures)==set(truth)=={r['id'] for r in result['fixtures']} and not truth['vise_minus_z_nut_preinstalled']
    assert len(fixtures)==18 and sum(truth.values())==2 and 'vise_minus_z_blocker' not in truth
    modes = defaultdict(Counter)
    cats = defaultdict(lambda: defaultdict(Counter))
    for row in result['fixtures']:
        baseline = fixtures[row['id']]
        for mode,trial in row['trials'].items():
            original = read(REPO/trial['artifact']['path'])
            assert all(original[k]==trial[k] for k in original)
            assert original['candidate']==baseline['candidate'] and original['path']==baseline['path']
            assert original['evidence_reached']==(mode in ('R2','R3')) and original['geometry_reached']==(mode in ('R1','R3'))
            assert 'release_permitted' not in original
            if original['geometry']:
                geometry=original['geometry']
                report=read(REPO/geometry['report']['path'])
                assert geometry['status']==report['status'] and geometry['peak_mm3']==report['peak_observed_mm3']
            if original['evidence']:
                evidence=original['evidence']
                assert (evidence['status']=='Accepted')==read(REPO/evidence['report']['path'])['valid']
            accepted=original['initial']=='Accepted'
            tag=('TP' if accepted else 'FN') if truth[row['id']] else ('FP' if accepted else 'TN')
            assert tag==trial['classification']
            modes[mode][tag]+=1
            cats[row['category']][mode][tag]+=1
    assert modes==result['confusion'] and cats==result['by_category']
