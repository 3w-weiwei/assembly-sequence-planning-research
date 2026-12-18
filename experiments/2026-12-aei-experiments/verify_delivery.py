"""Recompute the delivered stage from its raw, immutable records."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
E1 = ROOT / 'raw_runs/e1_closed_loop'
V2 = E1 / 'segmented_v2'
MIXED = E1 / 'mixed_v3'
FINAL = E1 / 'mixed_v4'
V5 = E1 / 'mixed_v5'
E2 = ROOT / 'raw_runs/e2_paired_ablation/batch_v1'
CORRECTED = E2.parent / 'correction_v2'
E3 = ROOT / 'raw_runs/e3_geo_sensitivity'
E4 = ROOT / 'raw_runs/e4_audit_and_blind_pack'
BASE = '70e5a8c00537308028f475a0569caf6c6d125467'
PREFIX = ROOT.relative_to(REPO).as_posix() + '/'
SENSITIVE = re.compile(r'(?i)(?:\bsk-[A-Za-z0-9]{25,}|bearer\s+[A-Za-z0-9_-]{26,}|[a-z]:[/\\]+(?:users|document[s]?|0learn)[/\\])')


def git(*args):
    return subprocess.check_output(['git', '-C', str(REPO), *args], encoding='utf-8').strip()


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def artifact(path):
    return {'path': path.relative_to(REPO).as_posix(), 'bytes': path.stat().st_size, 'sha256': digest(path)}


def verify_ref(record):
    path = REPO / record['path']
    assert path.is_file() and digest(path) == record['sha256'], record['path']
    if 'bytes' in record:
        assert path.stat().st_size == record['bytes'], record['path']


def collect():
    entries = []
    for case in ('vise', 'battery'):
        for arm in ('B1', 'B2', 'M3'):
            records = [read(path) for path in sorted((E1 / 'runs').glob(f'{case}-{arm.lower()}-*/result.json'))]
            times = [run['wall_s'] for run in records]
            entries.append({'case': case, 'arm': arm, 'planned_n': 3, 'actual_n': len(records), 'runs': records,
                            'states': dict(Counter(run['status'] for run in records)), 'schema_arrivals': sum(run['schema_arrivals'] for run in records),
                            'evidence_arrivals': sum(len(run['iterations']) for run in records),
                            'geometry_arrivals': sum(run['geometry_arrivals'] for run in records),
                            'feedback_updates': sum(run['feedback_updates'] for run in records),
                            'coverage_observations': [item['coverage'] for run in records for item in run['iterations']],
                            'wall_s_range': [min(times), max(times)] if times else None,
                            'wall_s_mean': statistics.mean(times) if times else None,
                            'wall_s_sample_variance': statistics.variance(times) if len(times) > 1 else None})
    return entries


def verify_pilots(groups):
    protocol = read(E1 / 'protocol.json')
    locked = read(E1 / 'pilot_lock.json')
    for item in locked['files']:
        verify_ref(item)
    total = Counter()
    for group in groups:
        expected = int(group['arm'] == 'M3')
        assert group['actual_n'] == expected
        if not expected:
            continue
        run, = group['runs']
        for item in [run['input_manifest'], *run['protocol_sources'], run['schema']]:
            verify_ref(item)
        root = E1 / 'runs' / f"{run['case']}-m3-01"
        frozen = read(REPO / run['input_manifest']['path'])
        for item in [frozen['step'], *frozen['artifacts']]:
            verify_ref(item)
        traces = [read(path) for path in sorted((root / 'http').glob('*.json'))]
        assert len(traces) == run['http_attempts'] == 5 and run['repeat'] == 1 and run['status'] == 'Blocked'
        assert not (run['schema_arrivals'] or run['geometry_arrivals'] or run['feedback_updates'] or run['iterations'])
        actual = Counter()
        for trace in traces:
            assert trace['http_status'] == 200 and trace['response']['model'] == protocol['model']
            request = trace['request']
            assert all(request[key] == protocol[key] for key in ('model', 'temperature', 'thinking'))
            usage = trace['response']['usage']
            actual.update(dict(input=usage['prompt_tokens'], output=usage['completion_tokens'],
                               cache_hit=usage['prompt_cache_hit_tokens'], cache_miss=usage['prompt_cache_miss_tokens']))
            if trace['stage'] in ('planning_candidate', 'schema_recovery'):
                assert trace['response']['choices'][0]['finish_reason'] == 'length'
                assert usage['completion_tokens'] == request['max_tokens'] == protocol['candidate_max_tokens']
        assert result_dict(actual) == run['usage']
        assert actual['input'] <= protocol['input_token_limit'] and actual['output'] <= protocol['output_token_limit']
        assert run['wall_s'] <= protocol['wall_s'] and run['http_attempts'] <= protocol['request_limit']
        total.update(actual)
    return total


def result_dict(values):
    return {key: values[key] for key in ('input', 'output', 'cache_hit', 'cache_miss')}


def continued_metrics():
    totals = Counter()
    cases = []
    for item in read(V2 / 'lock.json')['files']:
        verify_ref(item)
    for case in ('vise', 'battery'):
        folder = V2 / 'runs' / f'{case}-m3-01'
        row = read(folder / 'result.json')
        assert row['status'] == 'Blocked' and not (row['iterations'] or row['schema_arrivals'] or row['geometry_arrivals'])
        for key in ('input_manifest', 'protocol_lock'):
            verify_ref(row[key])
        traces = [read(path) for path in sorted((folder / 'http').glob('*.json'))]
        assert len(traces) == row['http_attempts'] == 5
        usage = Counter()
        finish_reasons = Counter()
        for trace in traces:
            assert trace['http_status'] == 200 and trace['response']['model'] == 'deepseek-flash'
            assert trace['request']['temperature'] == 0 and trace['request']['thinking'] == {'type': 'disabled'}
            finish = trace['response']['choices'][0]['finish_reason']
            finish_reasons[finish] += 1
            if trace['stage'] == 'planning_skeleton':
                assert finish == 'stop'
            u = trace['response']['usage']
            usage.update(dict(input=u['prompt_tokens'], output=u['completion_tokens'], cache_hit=u['prompt_cache_hit_tokens'], cache_miss=u['prompt_cache_miss_tokens']))
        assert result_dict(usage) == row['usage']
        totals.update(usage)
        errors = [read(path)['error'] for path in sorted((folder / 'candidate-00').glob('*-error.json'))]
        assert len(errors) == 2
        cases.extend([{'case': case, 'arm': arm, 'actual_n': 0, 'planned_n': 3} for arm in ('B1', 'B2')])
        cases.append({'case': case, 'arm': 'M3', 'actual_n': 1, 'planned_n': 3, 'sample_variance': None, 'run': row,
                      'errors': errors, 'request_finish_reasons': dict(finish_reasons)})
    fee = (totals['cache_hit']*.003 + totals['cache_miss']*.15 + totals['output']*.60) / 1_000_000
    fixture = read(V2 / 'fixture/result.json')
    assert fixture['passed'] and len(fixture['rejected_mutations']) == 2
    assert read(V2 / 'synthetic_occ.json')['status'] == 'Rejected'
    return {'conditions': cases, 'attention': 'both new independent M3 repeats stopped at the locked wire contract',
            'usage': result_dict(totals), 'offpeak_peak_usd': [fee, 2*fee], 'synthetic_fixture': fixture}


def offline_metrics():
    fixtures = read(E2 / 'manifest.json')['fixtures']
    assert len(fixtures) == 13 and sum(f['release_permitted'] for f in fixtures) == 2
    for fixture in fixtures:
        for key in ('candidate', 'path', 'baseline_reference'):
            verify_ref(fixture[key])
    e2 = {'status': 'evidence_mode_executed', 'freeze_count': len(fixtures)}
    records = [row for case in ('vise','battery') for row in read(E2 / f'R2_{case}_results.json')['records']]
    assert {row['fixture'] for row in records} == {row['id'] for row in fixtures}
    e2['native_R2_confusion'] = dict(Counter(row['classification'] for row in records))
    if (E2 / 'results.json').exists():
        paired = read(E2 / 'results.json')
        e2.update(status='paired_executed', results=paired)
        assert len(paired['fixtures']) == 13
        for mode, matrix in paired['confusion'].items():
            assert matrix == dict(Counter(item['trials'][mode]['category'] for item in paired['fixtures']))
    rows = read(E3 / 'sensitivity.json')
    assert len(rows['rows']) == 45
    return e2, rows


def mixed_metrics():
    cfg=read(MIXED/'protocol.json')
    lock=read(MIXED/'lock.json')
    for item in lock['files']:
        verify_ref(item)
    conditions=[]
    totals=[]
    fixture=read(MIXED/'fixture/result.json')
    assert fixture['passed'] and fixture['rejected_mutations']==2 and read(MIXED/'synthetic_occ.json')['status']=='Rejected'
    folders=[MIXED/'fixture',*(MIXED/'runs'/f'{case}-m3-01' for case in ('vise','battery'))]
    for folder in folders:
        trial=read(folder/'result.json')
        totals_by_model={}
        catalog=read(folder/'model_catalog.json')
        assert catalog['status']==200 and {row['id']:row['input_modalities'] for row in catalog['models']}=={
            cfg['text']:['text'], cfg['vision']:['text','image']}
        for file in sorted((folder/'http').glob('*.json')):
            trace=read(file)
            request=trace['request']
            response=trace['response']
            model=request['model']
            images=trace['image_blocks']
            assert model==response['model'] and trace['http_status']==200
            assert model==cfg['vision' if images else 'text']
            assert request['temperature']==0 and request['thinking']=={'type':'disabled'}
            usage=response['usage']
            row=totals_by_model.setdefault(model,{'http_records':0,'input':0,'hit':0,'miss':0,'output':0,'peak_usd':0.0})
            row['http_records']+=1
            for label,key in (('input','prompt_tokens'),('hit','prompt_cache_hit_tokens'),('miss','prompt_cache_miss_tokens'),('output','completion_tokens')):
                row[label]+=usage[key]
            row['peak_usd']+=sum(rate*usage[key] for rate,key in zip(cfg['peak'][model],
                ('prompt_cache_hit_tokens','prompt_cache_miss_tokens','completion_tokens')))/1e6
        for model,row in trial['meters'].items():
            assert row.keys()==totals_by_model[model].keys()
            for key,value in row.items():
                assert abs(value-totals_by_model[model][key])<1e-9
        totals.append(sum(row['peak_usd'] for row in totals_by_model.values()))
        if folder.name!='fixture':
            assert trial['status']=='Blocked' and trial['schema_arrivals']==trial['evidence_arrivals']==trial['geometry_arrivals']==0
            for key in ('lock','input'):
                verify_ref(trial[key])
            errors=[read(path)['error'] for path in sorted((folder/'candidate-00').glob('*-error.json'))]
            assert len(errors)==2 and totals_by_model[cfg['vision']]['http_records']==1
            conditions.extend({'case':trial['case'],'arm':a,'actual_n':0,'planned_n':3} for a in ('B1','B2'))
            conditions.append({'case':trial['case'],'arm':'M3','actual_n':1,'planned_n':3,'variance':None,'run':trial,'wire_errors':errors})
    worst=max(totals[1:])
    return {'conditions':conditions,'fixture':fixture,'peak_usd':sum(totals),'offpeak_usd':sum(totals)/2,
            'peak_usd_twelve_at_max_pilot':12*worst,'peak_limit_usd':cfg['max_batch_peak_usd']}


def corrected_metrics():
    frozen=read(CORRECTED/'frozen/manifest.json')
    for item in [*frozen['sources'],frozen['old_matrix'],frozen['truth']]:
        verify_ref(item)
    result=read(CORRECTED/'results.json')
    assert result['denominator']==18 and result['permitted']==2
    for item in result['fixtures']:
        for trial in item['trials'].values():
            for key in ('candidate','path','artifact'):
                verify_ref(trial[key])
    return result


def nullable_stats(values):
    if not values:
        return None
    mean=statistics.mean(values)
    variance=statistics.variance(values) if len(values)>1 else None
    multiplier={2:12.706,3:4.303}.get(len(values))
    radius=multiplier*(variance/len(values))**.5 if multiplier is not None else None
    return {'mean':mean,'sample_variance':variance,'range':[min(values),max(values)],
            'student_t_95_ci':[mean-radius,mean+radius] if radius is not None else None}


def score_plan(plan, case):
    reference=(REPO/'results/vise/paper-review-plan.json' if case=='vise' else next((REPO/'results/battery').rglob('B01_*')))
    expected=read(reference)
    def signature(step):
        return tuple(sorted(step.get('interface_spec',{}).get('moving_part_ids',[])))
    expected_sets={}
    for row in expected['sequence_steps']:
        if signature(row):
            expected_sets.setdefault(signature(row),[]).append(row)
    mapping={}
    role_disagreements=[]
    for row in plan['sequence_steps']:
        possible=expected_sets.get(signature(row),[])
        if len(possible)==1:
            hit=possible[0]
            mapping[row['step_id']]=hit['step_id']
            def base(step): return set(step.get('interface_spec',{}).get('base_part_ids',[]))
            if base(row)!=base(hit):
                role_disagreements.append({'step':row['step_id'],'observed':sorted(base(row)),'reference':sorted(base(hit))})
    def strength(row):
        return 'hard' if row.get('constraint_strength')=='hard' or row.get('is_hard_constraint') else row.get('constraint_strength','unknown')
    ref_edges={(e['source'],e['target'],strength(e)) for e in expected['constraint_dag']['edges']}
    matches=Counter()
    declared=Counter()
    for e in plan['constraint_dag']['edges']:
        kind=strength(e); declared[kind]+=1
        if (mapping.get(e['source']),mapping.get(e['target']),kind) in ref_edges:
            matches[kind]+=1
    nonassembly={'surface_cleaning','cleaning','inspection','leak_test','air_tightness_test','quality_inspection','transport','storage',
                 'plasma_cleaning','adhesive_application','weld_cleaning','eol_testing','low_voltage_inspection'}
    facilities={'loading','unloading'} if case=='battery' else set()
    flags=[s['step_id'] for s in plan['sequence_steps'] if s.get('process_primitive') in nonassembly
           or s.get('process_primitive') in facilities and not signature(s)]
    return {'evaluation_only_reference':artifact(reference),'step_role_alignment':'unique exact moving group; ambiguous/split groups unresolved',
            'matched_step_count':len(mapping),'unmatched_step_count':len(plan['sequence_steps'])-len(mapping),
            'base_disagreements_on_matched_steps':role_disagreements,'direct_edges':dict(declared),'direct_edge_matches':dict(matches),
            'nonassembly_primitive_flags':flags}


def verify_final_geometry(report):
    reference=report.get('raw_pairs')
    if not reference:
        return
    verify_ref(reference)
    raw=REPO/reference['path']
    path=read(raw.with_name('path.json'))
    assert all(path[k]==report[k] for k in ('static','moving','axis','threshold_mm3'))
    if report.get('partial_pairs_retained'):
        return
    samples={}
    seen={}
    failed=0
    with raw.open(encoding='utf-8') as stream:
        for line in stream:
            pair=json.loads(line)
            index=pair['sample_index']
            assert pair['offset_mm']==path['offsets_mm'][index]
            assert pair['moving'] in path['moving'] and pair['static'] in path['static']
            seen.setdefault(index,set())
            key=(pair['static'],pair['moving'])
            assert key not in seen[index]
            seen[index].add(key)
            hits=samples.setdefault(index,[])
            failed+=pair['boolean_done'] is False
            if pair['boolean_done'] and pair['volume_mm3']>path['threshold_mm3']:
                hits.append({'static':pair['static'],'moving':pair['moving'],'volume_mm3':pair['volume_mm3']})
    assert sorted(samples)==list(range(report['samples_executed']))
    assert all(len(pairs)==len(path['moving'])*len(path['static']) for pairs in seen.values())
    assert failed==report['failed_pairs']
    peak=max(sum(p['volume_mm3'] for p in hits) for hits in samples.values())
    assert abs(peak-report['peak_observed_mm3'])<1e-8
    first=next((index for index,hits in samples.items() if hits),None)
    assert (first is None)==(report['first_collision'] is None)
    if first is not None:
        assert report['first_collision']['sample_index']==first and report['first_collision']['pairs']==samples[first]
    if report['status']=='Accepted':
        assert report['samples_executed']==len(path['offsets_mm']) and not failed and first is None


def final_cohort_metrics(directory=FINAL):
    closing = directory == V5
    rates=read(MIXED/'protocol.json')
    lock=read(directory/'lock.json')
    cohort=read(directory/'admission.json')
    for item in lock['files']:
        verify_ref(item)
    controls=read(E1/'protocol.json')
    folders=[directory/'fixture',*sorted((directory/'runs').iterdir())]
    selected={}
    by_condition=[]
    vision_bodies={}
    sum_peak=0.0
    fixture=read(directory/'fixture/result.json')
    assert fixture['passed'] and len(fixture['captured_invalid'])==4
    assert read(directory/'synthetic_occ.json')['status']=='Rejected'
    if closing:
        control=read(directory/'static_fixture/result.json')
        assert control['passed'] and control['scripted_provider'] and control['scoped_calls']==2
        for item in control['unchanged']:
            verify_ref(item)
        for case,total in ('vise',15),('battery',19):
            frozen=read(directory/'registries'/f'{case}_instances.json')
            verify_ref(frozen['source'])
            actual=[item['id'] for item in read(REPO/frozen['source']['path'])['parts']['parts']]
            assert actual==frozen['part_instance_ids'] and len(set(actual))==total
    for folder in folders:
        row=read(folder/'result.json')
        if folder.name=='fixture':
            registry_path=folder/'registry.json'
        else:
            for key in ('input','lock'):
                verify_ref(row[key])
            registry_path=directory/'registries'/f"{row['case']}.json"
            if row['arm']!='B1':
                verify_ref(row['registry'])
                assert row['registry']==artifact(registry_path)
        registered=read(registry_path)
        registry=registered['evidence']
        exact_list='ALLOWED_EVIDENCE_IDS='+json.dumps(list(registry),ensure_ascii=False,separators=(',',':'))
        instance_list='PART_INSTANCE_IDS='+json.dumps(list(registered['physical']),ensure_ascii=False,separators=(',',':'))
        stamp='CASE_REGISTRY_SHA256='+digest(registry_path)
        traces=sorted(folder.glob('http/*.json'))
        meters={}
        for p in traces:
            trace=read(p); req=trace['request']; model=req['model']
            sender='\n'.join(m['content'] if isinstance(m.get('content'),str) else '\n'.join(b.get('text','') for b in m.get('content',[]) if b['type']=='text') for m in req['messages'])
            assert exact_list in sender and stamp in sender and 'at most 45 edges' in sender and 'at most 5 references per edge' in sender
            if closing:
                assert instance_list in sender and '"base_parts"' in sender and '"moving_parts"' in sender
            assert req['temperature']==0 and req['thinking']=={'type':'disabled'}
            assert model==rates['vision' if trace['image_blocks'] else 'text']
            if trace['image_blocks'] and folder.name!='fixture':
                vision_bodies.setdefault(row['case'],set()).add(trace['body_sha256'])
            response=trace.get('response',{})
            if response:
                assert response['model']==model
            usage=response.get('usage',{})
            m=meters.setdefault(model,{'http_attempts':0,'input':0,'hit':0,'miss':0,'output':0,'peak_usd':0.0})
            m['http_attempts']+=1
            for key,label in [('input','prompt_tokens'),('hit','prompt_cache_hit_tokens'),('miss','prompt_cache_miss_tokens'),('output','completion_tokens')]:
                m[key]+=usage.get(label,0)
            hit,miss,output=rates['peak'][model]
            if usage:
                m['peak_usd']+=(hit*usage['prompt_cache_hit_tokens']+miss*usage['prompt_cache_miss_tokens']+output*usage['completion_tokens'])/1e6
            elif trace.get('http_status') in (None,200):
                m['peak_usd']+=(miss*trace['input_admission_reservation']+output*req['max_tokens'])/1e6
        assert meters.keys()==row['meters'].keys()
        assert all(abs(v-row['meters'][model][key])<1e-9 for model,usage in meters.items() for key,v in usage.items())
        sum_peak+=sum(m['peak_usd'] for m in meters.values())
        if closing:
            for recovery in folder.rglob('*-recovery.json'):
                rec=read(recovery)
                for item in rec['retained_prior']:
                    verify_ref(item)
                if rec['passed'] is not None:
                    assert rec['retained_prior']==rec['unchanged']
            for binding_path in folder.rglob('binding.json'):
                binding=read(binding_path)
                for source in binding['inputs']:
                    verify_ref(source)
                candidate_path=binding_path.with_name('candidate.json')
                if candidate_path.exists():
                    steps=read(candidate_path)['sequence_steps']
                    assert len(steps)==len(binding['mapping'])
                    for step,role in zip(steps,binding['mapping']):
                        assert step['step_id']==role['id']
                        for key in ('base_part_ids','moving_part_ids'):
                            assert role[key]==step['interface_spec'][key] and set(role[key])<=registered['physical'].keys()
        if folder.name=='fixture':
            continue
        assert len(traces)==row['http_attempts']<=controls['request_limit']
        if closing and row['arm']!='B1':
            assert read(folder/'model_catalog.json')['status']==200
            assert len(traces)+1<=controls['request_limit']
        assert sum(model['input'] for model in meters.values())<=controls['input_token_limit']
        assert sum(model['output'] for model in meters.values())<=controls['output_token_limit']
        assert row['feedback_updates']<=controls['l_max']
        evaluated=[]
        for review in row['iterations']:
            candidate=review.get('candidate')
            if candidate:
                verify_ref(candidate)
            plan=read(REPO/candidate['path'] if candidate else folder/'candidate.json')
            geometry=review['geometry_gate']
            if geometry.get('raw_pairs'):
                verify_ref(geometry['raw_pairs'])
                assert geometry['cache_hit'] is False
                if closing:
                    verify_final_geometry(geometry)
            evaluated.append(score_plan(plan,row['case']))
        if row['arm']!='B1':
            assert len(row['iterations'])==row['evidence_arrivals']<=row['schema_arrivals']
            assert sum(i['geometry_actual'] for i in row['iterations'])==row['geometry_arrivals']
        selected.setdefault((row['case'],row['arm']),[]).append({'run':row,'external_scores':evaluated})
    for case in ('vise','battery'):
        for arm in ('B1','B2','M3'):
            records=selected.get((case,arm),[])
            attempts=[r['run'] for r in records]
            gates={k:sum(r[k]>0 for r in attempts) for k in ('schema_arrivals','evidence_arrivals','geometry_arrivals')}
            assert len({r['repeat'] for r in attempts})==len(attempts)<=3
            by_condition.append({'case':case,'arm':arm,'planned_n':3,'actual_n':len(attempts),'runs':records,
                'terminal_counts':dict(Counter(r['status'] for r in attempts)),'gate_trial_counts':gates,
                'gate_trial_fractions':{key: value/len(attempts) for key,value in gates.items()} if attempts else None,
                'wall_s':nullable_stats([r['wall_s'] for r in attempts]), 'requests':nullable_stats([r['http_attempts'] for r in attempts]),
                'input_tokens':nullable_stats([sum(v['input'] for v in r['meters'].values()) for r in attempts]),
                'output_tokens':nullable_stats([sum(v['output'] for v in r['meters'].values()) for r in attempts]),
                'repaired_to_whole_scope':sum(int(r['status']=='Accepted' and r['feedback_updates']>0) for r in attempts)})
            if closing:
                by_condition[-1]['peak_usd']=nullable_stats([sum(v['peak_usd'] for v in r['meters'].values()) for r in attempts])
                by_condition[-1]['final_coverage']=nullable_stats([r['iterations'][-1]['coverage']['covered']/
                    r['iterations'][-1]['coverage']['denominator'] for r in attempts if r['iterations']])
    assert sum_peak<=rates['max_batch_peak_usd']
    pilots=[next(r['run'] for r in selected[(case,'M3')] if r['run']['repeat']==1) for case in ('vise','battery')]
    qualifying=[r['case'] for r in pilots if r['schema_arrivals'] and r['evidence_arrivals'] and r['geometry_arrivals']]
    highest=max(sum(v['peak_usd'] for v in row['meters'].values()) for row in pilots)
    assert abs(cohort['projected_12_peak_usd']-12*highest)<1e-9
    if closing:
        assert set(cohort['complete_native_chain_cases'])==set(qualifying)
        assert cohort['continue']==(bool(qualifying) and cohort['projected_12_peak_usd']<=10)
        for case in ('vise','battery'):
            assert len(selected[(case,'B1')])==3
            baseline_paths=[directory/'runs'/f'{case}-b1-{repeat:02d}'/'candidate.json' for repeat in (1,2,3)]
            assert len({digest(path) for path in baseline_paths})==1
            assert len(vision_bodies.get(case,set()))<=1
        total=sum(g['actual_n'] for g in by_condition)
        if cohort['continue']:
            if total<18:
                assert any('US$10 batch cap' in r['run'].get('reason','') for records in selected.values() for r in records)
        else:
            assert total==8
    else:
        observed=len(qualifying)==2
        assert cohort['both_native_gates']==observed and cohort['continue']==(observed and cohort['projected_12_peak_usd']<=10)
        if not cohort['continue']:
            assert sum(g['actual_n'] for g in by_condition)==2
    return {'conditions':by_condition,'admission':cohort,'synthetic':fixture,'peak_usd':sum_peak,'offpeak_usd':sum_peak/2}


def metrics():
    groups = collect()
    tokens = verify_pilots(groups)
    cost = (tokens['cache_hit'] * .003 + tokens['cache_miss'] * .15 + tokens['output'] * .60) / 1_000_000
    a4 = read(E4 / 'provenance_audit.json')
    files = []
    for path in sorted(ROOT.rglob('*')):
        relative = path.relative_to(ROOT)
        if (set(relative.parts) & {'runtime', '__pycache__', 'node_modules'} or any(part.endswith('.tmp') for part in relative.parts)
                or relative.name in ('metrics_summary.json', 'remote_verification.json')):
            continue
        if not path.is_file():
            continue
        assert not any(name == '.env' or name.startswith('.env.') for name in relative.parts), relative.as_posix()
        if path.suffix in ('.json', '.jsonl', '.csv', '.md'):
            assert not SENSITIVE.search(path.read_text(encoding='utf-8-sig')), relative.as_posix()
        files.append(artifact(path))
    e2, e3 = offline_metrics()
    return {'baseline': BASE, 'branch': 'exp/2026-12-aei-experiments', 'delivery': 'mixed_v5_closing_cohort',
            'e1': {'states_by_condition': groups, 'usage': result_dict(tokens), 'offpeak_peak_usd': [cost, 2 * cost],
                   'successive_request_counts': {'http_200': 10, 'length_truncations': 4, 'complete_subagent_responses': 6}},
            'e1_segmented': continued_metrics(), 'e1_mixed': mixed_metrics(), 'e1_final':final_cohort_metrics(),
            'e1_mixed_v5':final_cohort_metrics(V5),
            'e2': e2, 'e2_corrected': corrected_metrics(), 'e3': e3,
            'e4': {'status': 'executed', 'fixed_reference_items': len(a4['fixed_items']),
                   'cad_pair_counts': dict(Counter(row['case'] for row in a4['cad_pair_crosswalk'])),
                   'references_by_case': a4['references_by_case'], 'candidate_crosswalk_unknowns': a4['unknown_pair_count'],
                   'projected_battery_edges': sum(item['category'] == 'assembly_precedence' and bool(item['kg_traceable_derivation'])
                                                  for item in a4['fixed_items']), 'blind_items': 95}, 'artifacts': files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--write', action='store_true')
    args = parser.parse_args()
    with (E4 / 'blind_review_95_items.csv').open(encoding='utf-8-sig', newline='') as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == len({row['序号'] for row in rows}) == 95
    assert all(not row['工艺人员甲评分'] and not row['工艺人员乙评分'] for row in rows)
    assert Counter(row['产品'] for row in rows) == {'虎钳': 65, '电池': 30}
    assert all(name.startswith(PREFIX) for name in git('diff', '--name-only', BASE).splitlines())
    assert all(name.startswith(PREFIX) for name in git('ls-files', '--others', '--exclude-standard').splitlines())
    if args.check:
        subprocess.run([sys.executable, '-B', '-X', 'utf8', str(E4 / 'audit.py'), '--check'], check=True)
        subprocess.run([sys.executable, '-B', '-X', 'utf8', str(E3 / 'checkpoint.py'), '--check'], check=True)
        subprocess.run([sys.executable, '-B', '-X', 'utf8', str(CORRECTED / 'verify_measurements.py')], check=True)
    data = metrics()
    manifest = ROOT / 'metrics_summary.json'
    if args.write:
        manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    else:
        assert read(manifest) == data
        print(f"Verified five E1 protocol cohorts, both E2 batches, E3 measurements, E4 blind review and {len(data['artifacts'])} artifact hashes")


if __name__ == '__main__':
    main()
