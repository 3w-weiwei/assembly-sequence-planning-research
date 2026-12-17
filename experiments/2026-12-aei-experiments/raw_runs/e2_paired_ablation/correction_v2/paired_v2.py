"""Freeze and execute the corrected scope and native gate fault categories."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
E1 = HERE.parents[1] / 'e1_closed_loop'
sys.path.append(str(E1))
from assets import CASES, REPO, dump, ref
from gates import evidence
from transport import packed, read

OLD = HERE.parent / 'batch_v1'
P3 = REPO / 'experiments/2026-12-indin-experiments/raw_runs/p3_online/runs/vise-full-02/geo_report.json'
MODES = {'R0': (False, False), 'R1': (False, True), 'R2': (True, False), 'R3': (True, True)}
PARENT = 'f52c34bd3b9263cb05515a0421d7926d226e1342'
SOURCE = REPO / 'src/vise/harness/src/cad/occ_interference.py'
KERNEL_WRAPPER = REPO / 'experiments/2026-12-indin-experiments/raw_runs/geometry.py'


def step(plan, id_):
    return next(s for s in plan['sequence_steps'] if s['step_id'] == id_)


def sync(plan, id_):
    s = step(plan,id_)
    n = next(n for n in plan['constraint_dag']['nodes'] if n['node_id'] == id_)
    n.update(label=s['label'], parts=s['parts'], interface_spec=deepcopy(s['interface_spec']))


def edge(plan, a, b, tag, note, refs=()):
    plan['constraint_dag']['edges'] = [e for e in plan['constraint_dag']['edges'] if (e['source'],e['target']) != (a,b)]
    plan['constraint_dag']['edges'].append({'edge_id':tag,'source':a,'target':b,'dependency_type':'process_precedence',
        'constraint_strength':'hard','is_hard_constraint':True,'source_rule':tag,'rationale':note,'evidence_ids':list(refs)})


def edge_drop(plan, pairs):
    plan['constraint_dag']['edges'] = [e for e in plan['constraint_dag']['edges'] if (e['source'],e['target']) not in pairs]


def order(plan, first):
    rows = plan['sequence_steps']
    plan['sequence_steps'] = [step(plan,i) for i in first] + [s for s in rows if s['step_id'] not in first]


def pose(step_, moving, base, direction, note):
    step_['parts'] = list(moving)
    step_['direction'] = direction
    interface = step_['interface_spec']
    interface.update(moving_part_ids=list(moving),base_part_ids=list(base),role_assignments=[],assembly_surfaces=[])
    interface.setdefault('pose_requirement',{}).update(approach_direction=direction,insertion_axis=direction,orientation_constraints=[note])
    interface['expected_contact_or_mate'] = note
    interface['verification_need'] = [note]


def set_refs(step_, ids):
    step_.update(data_evidence_ids=ids,visual_evidence_ids=[],best_visual_evidence_id=None)
    spec = step_['interface_spec']
    spec['evidence_ids'] = ids
    spec['pose_requirement']['evidence_ids'] = ids
    spec['field_evidence_ids'] = {field:ids for field in spec['field_evidence_ids']}


def geom(id_, axes, static, moving, offsets):
    return {'id':id_,'axis':axes,'assembly_direction':[-v for v in axes],'static':static,'moving':moving,
            'offsets_mm':offsets,'terminal_pose':'nominal authored STEP world placement','threshold_mm3':1e-6,'stop_at_hit':False}


def substitute(value, old, new):
    if isinstance(value,list): return [substitute(x,old,new) for x in value]
    if isinstance(value,dict): return {k:substitute(x,old,new) for k,x in value.items()}
    return new if value == old else value


def freeze():
    out = HERE/'frozen'; out.mkdir()
    old = read(OLD/'manifest.json')
    source = next(row for row in old['fixtures'] if row['id']=='vise_reference')
    baseline = read(REPO/source['candidate']['path'])
    native_paths = [ref(REPO/f'src/{case}/harness/src/agent/{name}.py') for case in CASES
                    for name in ('assembly_plan_schema','evidence_gate')]
    historical = read(P3)
    step_hash = ref(REPO/CASES['vise']['step'])
    assert historical['step_sha256'].lower() == step_hash['sha256']
    assert historical['candidate_id'] == 'p3-vise-s3'
    assert historical['static_part_ids']==['node-2','node-3'] and historical['moving_part_ids']==['node-4']
    sampling = historical['sampling']
    assert sampling['start_offset_axis']==[0,0,1] and sampling['assembly_direction']==[0,0,-1]
    assert (sampling['travel_mm'],sampling['step_mm'],sampling['threshold_mm3'])==(160,1,1e-6)
    categories = {
        'vise_reference':'legal', 'battery_prefix':'legal', 'vise_pin_omitted':'coverage_or_mapping',
        'vise_washers_swapped':'coverage_or_mapping', 'battery_repeat_cells':'coverage_or_mapping',
        'battery_nonassembly':'coverage_or_mapping', 'vise_torque_untraceable':'free_text_semantics',
        'battery_power_wrong_binding':'free_text_semantics', 'vise_washer_conflict_hidden':'free_text_semantics',
        'battery_gap_fabricated':'free_text_semantics', 'vise_plus_x_aggregate':'geometry', 'battery_s6_overlap':'geometry',
    }
    fixtures, truth = [], []
    exploratory = next(r for r in old['fixtures'] if r['id']=='vise_minus_z_blocker')
    for row in old['fixtures']:
        if row['id'] in categories:
            item = {k:row[k] for k in ('id','case','scope','candidate','path','baseline_reference')}
            item['category'] = categories[row['id']]
            fixtures.append(item)
            truth.append({'id':row['id'],'release_permitted':row['release_permitted'],'basis':row['expectation_basis']})

    def add(id_, cat, plan, reason, delta, path=None):
        directory = out/id_; directory.mkdir()
        dump(directory/'candidate.json',plan)
        path_ref = source['path']
        if path:
            dump(directory/'path.json',path); path_ref = ref(directory/'path.json')
        fixtures.append({'id':id_,'case':'vise','scope':'registered vise assembly, explicit local path scope',
                         'category':cat,'candidate':ref(directory/'candidate.json'),'path':path_ref,
                         'baseline_reference':source['candidate'],'mutation':delta})
        truth.append({'id':id_,'release_permitted':False,'basis':reason})

    p = deepcopy(baseline)
    body,nut = step(p,'S6'),step(p,'S7')
    nut.update(label='Preposition nut block before moving jaw', operation='Fix the nut block at its nominal final STEP pose before the moving jaw; fixture feasibility unverified.')
    pose(nut,['node-3'],['node-2'],None,'Hold nut block stationary at nominal pose as an experimental condition.')
    body.update(label='Lower moving jaw onto prepositioned components',operation='Insert the moving jaw body alone from +Z along -Z with fixed seat and nut block stationary.')
    pose(body,['node-4'],['node-2','node-3'],[0,0,-1],'Rigid translation from +Z to the nominal STEP pose.')
    sync(p,'S6'); sync(p,'S7')
    order(p,['S1','S7','S6'])
    edge_drop(p,{('S6','S7'),('S5','S6')})
    edge(p,'S1','S7','E2-preposition-seat','Scenario definition places the seat before the stationary nut. CAD supplies only nominal poses.',['E-GEOM'])
    edge(p,'S7','S6','E2-preposition-nut','Scenario definition fixes the nut before lowering the body. CAD supplies only nominal poses.',['E-GEOM'])
    edge(p,'S6','S4','E2-body-before-side-plate','Moving-side plate follows body in this perturbation.',['E-JAW-A'])
    add('vise_minus_z_nut_preinstalled','geometry',p,
        'Independent P3 p3-vise-s3 rejected this registered physical scope; the new test must measure it again.',
        'S1 seat, S7 stationary nominal nut, S6 moving body from +Z along -Z; side plates and screws follow these steps.',
        geom('minus_z_nut_preinstalled',[0,0,1],['node-2','node-3'],['node-4'],list(range(160,-1,-1))))

    p = deepcopy(baseline)
    pin = substitute(step(p,'S13'),'node-15','node-16')
    pin['operation'] = 'Insert physical small washer node-16 as the locating pin.'
    pin['label'] = 'Locate with small washer used as pin'
    p['sequence_steps'] = [pin if s['step_id']=='S13' else s for s in p['sequence_steps'] if s['step_id']!='S11']
    p['constraint_dag']['nodes'] = [n for n in p['constraint_dag']['nodes'] if n['node_id'] != 'S11']
    edge_drop(p,{('S10','S11'),('S11','S12')})
    edge(p,'S10','S12','E2-test-follow-spindle','After deleting washer installation, sequence retains spindle before ring.',['E-RING'])
    step(p,'S12')['interface_spec']['base_part_ids'] = ['node-12']
    sync(p,'S12'); sync(p,'S13')
    add('vise_small_washer_as_pin','coverage_or_mapping',p,'Frozen CAD and the archived E-PIN/assembly reference distinguish node-15 from the washer node-16.',
        'Replace S13 moving pin by physical node-16; remove its intended S11 installation to avoid duplicate-placement confounding.')

    p = deepcopy(baseline)
    no_loc = deepcopy(next(e for e in p['evidence_trace'] if e['evidence_id']=='E-GUIDE'))
    no_loc.update(evidence_id='E2-no-locator',source_locator=None,raw_ref=None,source_label=None,artifact_path=None)
    p['evidence_trace'].append(no_loc)
    s = step(p,'S6'); s['confidence'] = 'High'; set_refs(s,['E2-no-locator','E-GEOM']); sync(p,'S6')
    add('vise_high_without_locator','source_locator',p,'High requires qualified traceability plus independent L1; L1 remains available.',
        'Replace operative LKG reference with registered LKG claim whose source_locator/raw_ref/source_label are all null.')
    p = deepcopy(baseline); s=step(p,'S6'); s['confidence']='Medium'; set_refs(s,['E2-not-registered']); sync(p,'S6')
    add('vise_unregistered_evidence','evidence_registration',p,'The used source ID is missing from the evidence registry.',
        'Replace S6 operative step reference lists with unknown E2-not-registered.')
    p = deepcopy(baseline)
    target = next(e for e in p['constraint_dag']['edges'] if (e['source'],e['target'])==('S6','S10'))
    assert target['constraint_strength']=='hard' and target['source_rule']
    target['evidence_ids']=[]; target['evidence_levels']=[]
    add('vise_unsupported_hard_precedence','hard_constraint',p,'Hard S6→S10 requires registered supporting evidence.',
        'Keep edge type, endpoints, hard strength and Phi identifier; clear edge evidence.')
    p = deepcopy(baseline)
    p['knowledge_gaps']=[g for g in p['knowledge_gaps'] if g['gap_id']!='G1']
    p['open_risks']=[g for g in p['open_risks'] if g['risk_id']!='R1']
    add('vise_explicit_conflict_omitted','conflict_preservation',p,'Recorded document/STEP washer OD conflict has no structured gap or risk entry.',
        'Delete G1/R1 disclosure of large washer conflicting diameter; retain E-CONFLICT source and other step fields.')

    cad=E1/'frozen/vise/cad.json'
    parts={row['id']:row['name'] for row in read(cad)['parts']['parts']}
    assert '圆杆' in parts['node-15'] and '垫圈' in parts['node-16']
    drawing=REPO/'data/raw/vise/机用虎钳整套图纸/小零件图.png'
    dump(out/'truth.json',{'items':truth,'rule':'Scoring occurs only after the gate decisions, by joining this file.'})
    dump(out/'manifest.json',{'version':'e2-corrected/v2','parent':PARENT,'fixtures':fixtures,'truth':ref(out/'truth.json'),
         'excluded_exploration':exploratory,'old_matrix':ref(OLD/'results.json'),'sources':[ref(OLD/'manifest.json'),ref(P3),ref(cad),ref(drawing),step_hash,*native_paths,
             ref(Path(__file__)),ref(SOURCE),ref(KERNEL_WRAPPER),ref(E1/'geometry_engine.py')],
         'repair_policy':'Measured blocker removal while preserving direction as diagnostic; if -Z still blocked, use independent +X guide evidence and remeasure. +X split uses same guide and excludes deferred components. Deferred motions and whole assembly remain Held.'})


def check_ref(record):
    assert ref(REPO/record['path']) == record, record['path']
    return REPO/record['path']


def measured(case, path, cache):
    payload = {k:path[k] for k in ('axis','static','moving','offsets_mm','terminal_pose','threshold_mm3','stop_at_hit')}
    payload['stop_at_hit'] = False
    method = {'case':case,'step':ref(REPO/CASES[case]['step']),'engine':ref(E1/'geometry_engine.py'),
              'intersection':ref(KERNEL_WRAPPER),'cad_helpers':ref(SOURCE),'occ':'7.9.0','sampling':payload}
    key = hashlib.sha256(packed(method).encode()).hexdigest()
    target = HERE/'measurements'/key[:20]
    reused = key in cache
    if not reused:
        target.mkdir(parents=True)
        dump(target/'input.json',method)
        dump(target/'path.json',payload)
        root = Path(os.environ['AEI_OCC_ROOT'])
        env = {'PATH':os.pathsep.join([str(root),str(root/'Library/bin'),str(root/'Scripts'),os.environ['PATH']]),
               'SYSTEMROOT':os.environ['SYSTEMROOT'],'PYTHONDONTWRITEBYTECODE':'1'}
        try:
            process=subprocess.run([str(root/'python.exe'),'-B','-X','utf8',str(E1/'geometry_engine.py'),case,str(target)],
                                   env=env,timeout=240,capture_output=True,check=False)
            assert process.returncode == 0, 'OCC process failed'
        except (subprocess.TimeoutExpired,AssertionError) as exc:
            dump(target/'execution_failure.json',{'exception':type(exc).__name__,'status':'Held'})
            raise
        answer=read(target/'solver.json')
        assert answer['step_sha256']==method['step']['sha256'] and answer['occ']==method['occ'] and answer['complete_grid']
        cache[key]={'input':ref(target/'input.json'),'report':ref(target/'solver.json'),'raw_pairs':ref(target/'pairs.jsonl'),
                    'scope_sha256':key,'status':answer['status'],'samples':answer['samples_executed'],
                    'first_collision':answer['first_collision'],'peak_mm3':answer['peak_observed_mm3'],'wall_s':answer['wall_s']}
    for record in (cache[key]['input'],cache[key]['report'],cache[key]['raw_pairs']):
        check_ref(record)
    return {**cache[key],'same_batch_geometry_reuse':reused}


def gate_evidence(case, plan, out):
    from src.agent import evidence_gate, assembly_plan_schema
    for module in (evidence_gate, assembly_plan_schema):
        local = Path(module.__file__)
        frozen = REPO/f'src/{case}/harness/src/agent/{local.name}'
        assert local.read_bytes()==frozen.read_bytes(), f'Active {case} gate source does not match'
    raw=evidence(plan,out)
    return {'status':'Accepted' if raw['valid'] else 'Held','issues':len(raw['issues']),
            'gate_source':ref(REPO/f'src/{case}/harness/src/agent/evidence_gate.py'),'report':ref(out/'evidence_gate.json')}


def repairs(fixture, plan, path, first, directory, cache):
    collided=first.get('first_collision')
    if not collided:
        return []
    id_=fixture['id']
    if id_ not in ('vise_minus_z_nut_preinstalled','vise_plus_x_aggregate'):
        return []
    p=deepcopy(plan)
    body=step(p,'S6')
    for id_new,part in (('S7','node-3'),('S8','node-11')):
        if not any(s['step_id']==id_new for s in p['sequence_steps']):
            row={'step_id':id_new,'label':'Deferred introduction '+part,'parts':[part],'operation':'Replan independent introduction.',
                 'interface_spec':{'moving_part_ids':[part],'base_part_ids':['node-4'],'verification_need':['Approach and feasibility pending']}}
            p['sequence_steps'].append(row)
            p['constraint_dag']['nodes'].append({'node_id':id_new,'label':row['label'],'parts':[part]})
    nut=step(p,'S7'); nut.update(label='Defer nut until after moving-body insertion',operation='Introduce nut independently after moving-body placement; approach untested.')
    pose(nut,['node-3'],['node-4'],None,'Deferred independent nut motion and fixturing are unverified.')
    sync(p,'S7')
    order(p,['S1','S6','S7','S8'])
    edge_drop(p,{('S7','S6'),('S5','S6')})
    edge(p,'S6','S7','repair-body-before-nut','Defer measured co-motion or preinstalled blocker behind moving body.',['E-NUT-JAW'])
    edge(p,'S7','S8','repair-nut-before-screw','Separate unvalidated reintroductions in provisional order.',['E-SPECIAL'])
    edge(p,'S6','S4','repair-body-before-jaw-plate','The moving side is attached after the body-only translation.',['E-JAW-A'])

    results=[]
    axes = [path['axis']] + ([[-1,0,0]] if path['axis']==[0,0,1] else [])
    for index,axis in enumerate(axes,1):
        note='Keep original -Z direction and remove stationary nut as a diagnostic.' if axis==[0,0,1] else 'Use the STEP/assembly-drawing +X guide for body only; deferred installation remains unverified.'
        direction=[-v for v in axis]; body['label']='Revised movement of jaw body only'; body['operation']=note
        pose(body,['node-4'],['node-2'],direction,note); sync(p,'S6')
        local=directory/f'repair-{index:02d}'; local.mkdir()
        dump(local/'candidate.json',p)
        new=geom('repair',axis,['node-2'],['node-4'],path['offsets_mm'])
        dump(local/'path.json',new)
        eg=gate_evidence('vise',p,local); gg=measured('vise',new,cache)
        results.append({'candidate':ref(local/'candidate.json'),'path':ref(local/'path.json'),'rationale':note,
                        'trigger': first if index==1 else results[-1]['geometry'],'geometry':gg,'evidence':eg,'whole_scope':'Held'})
        if gg['status']=='Accepted':
            break
    return results


def execute(case):
    manifest=read(HERE/'frozen/manifest.json')
    for record in manifest['sources']:
        check_ref(record)
    case_root=HERE/'runs'/case; case_root.mkdir(parents=True)
    cached={}
    for fixture in manifest['fixtures']:
        if fixture['case']!=case: continue
        plan,path=(read(check_ref(fixture[k])) for k in ('candidate','path'))
        if fixture['id']=='vise_minus_z_nut_preinstalled':
            assert [s['step_id'] for s in plan['sequence_steps']][:3]==['S1','S7','S6']
            assert step(plan,'S6')['interface_spec']['moving_part_ids']==path['moving']
            assert step(plan,'S6')['interface_spec']['base_part_ids']==path['static']
            assert step(plan,'S6')['direction']==path['assembly_direction']
        for mode,(run_evidence,run_geom) in MODES.items():
            started=time.monotonic()
            out=case_root/fixture['id']/mode; out.mkdir(parents=True)
            eg=gate_evidence(case,plan,out) if run_evidence else None
            gg=measured(case,path,cached) if run_geom else None
            initial='Rejected' if gg and gg['status']=='Rejected' else 'Held' if (gg and gg['status']=='Held') or (eg and eg['status']=='Held') else 'Accepted'
            fixed=repairs(fixture,plan,path,gg,out,cached) if mode=='R3' and gg['status']=='Rejected' else []
            dump(out/'trial.json',{'fixture':fixture['id'],'mode':mode,'candidate':fixture['candidate'],'path':fixture['path'],
                'evidence_reached':run_evidence,'geometry_reached':run_geom and gg['samples']>0,
                'evidence':eg,'geometry':gg,'initial':initial,'repairs':fixed,'wall_s':time.monotonic()-started})


def matrices():
    manifest=read(HERE/'frozen/manifest.json')
    for source in manifest['sources']:
        check_ref(source)
    expected={r['id']:r for r in read(check_ref(manifest['truth']))['items']}
    modes={mode:Counter() for mode in MODES}
    categories=defaultdict(lambda:{mode:Counter() for mode in MODES})
    entries=[]
    for f in manifest['fixtures']:
        check_ref(f['candidate']); check_ref(f['path'])
        row={'id':f['id'],'case':f['case'],'category':f['category'],'trials':{}}
        for mode in MODES:
            measured_path=HERE/'runs'/f['case']/f['id']/mode/'trial.json'
            r=read(measured_path)
            assert r['fixture']==f['id'] and r['mode']==mode and r['candidate']==f['candidate'] and r['path']==f['path']
            assert (r['evidence_reached'],r['geometry_reached'])==MODES[mode]
            for kind in ('geometry','evidence'):
                if r[kind]:
                    check_ref(r[kind]['report'])
                    if kind=='geometry':
                        check_ref(r[kind]['input']); check_ref(r[kind]['raw_pairs'])
            assert 'release_permitted' not in r and 'basis' not in r
            accept=r['initial']=='Accepted'
            correct=expected[f['id']]['release_permitted']
            tag=('TP' if accept else 'FN') if correct else ('FP' if accept else 'TN')
            modes[mode][tag]+=1; categories[f['category']][mode][tag]+=1
            row['trials'][mode]={**r,'classification':tag,'artifact':ref(measured_path)}
        entries.append(row)
    return {'version':manifest['version'],'fixtures':entries,'confusion':modes,'by_category':dict(categories),
            'denominator':len(entries),'permitted':sum(r['release_permitted'] for r in expected.values())}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('freeze','run','summarize','check')); p.add_argument('--case',choices=CASES)
    a=p.parse_args()
    if a.action=='freeze': freeze()
    elif a.action=='run':
        if not a.case:
            p.error('run requires --case and its matching harness PYTHONPATH')
        execute(a.case)
    elif a.action=='summarize': dump(HERE/'results.json',matrices())
    else: assert matrices()==read(HERE/'results.json')
