"""P3 preflight, Single-LLM Raw and native LangGraph method arms."""

import argparse
import asyncio
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import os
import subprocess
import sys
import time

from jsonschema import Draft202012Validator
from common import CASES, HERE, REPO, dump, make_input, read, ref
from provider import Provider, ProviderFailure, payload_text

COMPACT = '''Keep the entire JSON under 12,000 characters and finish it. Do not restate inputs or geometry for every part. In part_analyses emit only part_id and name. Emit at most 8 compact evidence_trace objects, with evidence_id, source_tool, evidence_level, summary and source_locator only. In constraint_dag.nodes emit only node_id and label; avoid duplicating step interfaces there. Put parts that use the same assembly action in a shared step where justified. In each sequence step emit step_id, label, operation, process_primitive and interface_spec. Keep interface_spec compact: base_part_ids, moving_part_ids, expected_contact_or_mate, a short pose_requirement/tooling_requirement when supported, one verification_need if necessary, and field_evidence_ids. Do not duplicate arrays such as role_assignments or evidence_ids for every object. Output no extra keys other than brief open_risks or knowledge_gaps where they add needed information. Use identifiers exactly as supplied.'''


def parse(text):
    if not isinstance(text, str):
        raise ValueError('Model output is not text')
    clean = re.fullmatch(r'\s*```(?:json)?\s*([\s\S]*?)\s*```\s*', text)
    return json.loads(clean.group(1) if clean else text), 'removed Markdown fence' if clean else None


def blocks(result):
    if hasattr(result, 'content'):
        result = result.content
    return result if isinstance(result, list) else [{'type': 'text', 'text': str(result)}]


def json_text(result):
    for block in blocks(result):
        if isinstance(block, dict) and block.get('type') == 'text':
            try:
                return json.loads(block['text'])
            except ValueError:
                pass
    return None


async def preflight(case, provider, journal):
    from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
    from langchain_core.tools import tool
    from native import mcp_client, model_for, safe_text_block
    from src.agent.assembly_plan_schema import AssemblyPlanningResult
    from src.agent.kg_tools import kg_health_check

    result = {'case': case, 'stage': 'preflight', 'reported_prior_author_checks': {
        'models_http_status': 200, 'image_json_wall_s': 0.610, 'native_tool_wall_s': 0.406, 'tool_followup_wall_s': 0.359,
        'note': 'Author-provided prior Windows measurements, outside this runner'}}
    dump(journal.out / 'status.json', result)
    try:
        graph = json.loads(kg_health_check.invoke({}))
        result['neo4j'] = {key: journal.safe(graph[key]) for key in ('ok', 'rows', 'error') if key in graph}
        dump(journal.out / 'status.json', result)
        cfg = CASES[case]
        mcp = mcp_client(case)
        tools = {item.name: item for item in await asyncio.wait_for(mcp.get_tools(), 20)}
        summary = await asyncio.wait_for(tools['cad_get_model_summary'].ainvoke({'project_id': cfg['project_id']}), 25)
        result['cad_summary'] = journal.safe(json_text(summary))
        render = await asyncio.wait_for(tools['cad_render_view'].ainvoke({'project_id': cfg['project_id'], 'view': {'preset': 'iso'}}), 38)
        result['render'] = journal.safe(blocks(render))
        images = [safe_text_block(item) for item in blocks(render) if isinstance(item, dict) and safe_text_block(item)]
        result['mcp_inline_image_count'] = len(images)
        dump(journal.out / 'status.json', result)
        model = model_for(provider, journal)
        sample = await model.bind(response_format={'type': 'json_object'}).ainvoke([
            SystemMessage(content='Return a JSON object with one key status equal to OK.'),
            HumanMessage(content=[{'type': 'text', 'text': 'Examine the CAD image if attached and then return the requested JSON.'},
                                  *[{'type': 'image_url', 'image_url': {'url': image}} for image in images[:1]]]),
        ])
        result['json_and_vision'] = {'matched': parse(sample.content)[0] == {'status': 'OK'}, 'sent_images': len(images[:1])}

        @tool
        def lookup_marker(code: str) -> str:
            """Return the marker value for the specified diagnostic code."""
            return {'ZX17': 'ALPHA'}.get(code, 'UNKNOWN')

        bound = model.bind_tools([lookup_marker])
        prompt = [HumanMessage(content='Call lookup_marker with code ZX17. After the tool supplies a value, return just its exact value.')]
        chosen = await bound.ainvoke(prompt)
        entry = chosen.tool_calls[0]
        assert entry['name'] == 'lookup_marker' and entry['args'] == {'code': 'ZX17'}
        returned = lookup_marker.invoke(entry['args'])
        followup = await bound.ainvoke([*prompt, chosen, ToolMessage(content=returned, tool_call_id=entry['id'])])
        result['tool_roundtrip'] = {'tool': 'lookup_marker', 'request': entry['args'], 'returned': returned,
                                    'matched': str(followup.content).strip() == returned}
        result['status'] = 'Ready' if all((result.get('cad_summary'), result['neo4j'].get('ok'), images,
                        result['json_and_vision']['matched'], result['tool_roundtrip']['matched'])) else 'DependencyReview'
        if case == 'vise':
            schema = AssemblyPlanningResult.model_json_schema()
            schema['required'] = ['schema_version', 'project_id', 'part_analyses', 'evidence_trace', 'constraint_dag', 'sequence_steps']
            Draft202012Validator.check_schema(schema)
            dump(HERE / 'assembly_plan.schema.json', schema)
    except Exception as exc:
        result.update(status='PreflightFailure', error_type=type(exc).__name__)
    finally:
        dump(journal.out / 'status.json', result)
    return result['status']


def candidates(messages):
    for message in reversed(messages):
        if getattr(message, 'type', None) != 'ai':
            continue
        try:
            plan, normalization = parse(message.content)
        except (ValueError, TypeError):
            continue
        if isinstance(plan, dict) and 'sequence_steps' in plan:
            return plan, normalization, 'last matching assistant JSON'
    return None, None, None


def native_prompt(case, arm, observations):
    available = {key: value for key, value in observations.items() if key not in {'input_files', 'schema'}}
    if arm == 'step_only':
        available.pop('source_text')
    limits = ('Confirm CAD with a compact call, and delegate once each to a representative part-feature-analyzer and '
              'visual-evidence-selector. Tell each subagent to finish with partial evidence after at most three tool rounds. '
              'Avoid repeated searches and shell or broad file scans. Use native EvidenceGate when possible and return '
              'the candidate directly as JSON. Use concise part analyses and only meaningful optional fields. '
              'Only write /tmp/plan.json if doing so will not delay returning the candidate. '
              'All provenance must refer to actual inputs or tool results. The top-level keys required for this '
              'trial are schema_version (step-to-process/assembly-plan/v1), project_id, part_analyses, '
              'evidence_trace, constraint_dag (nodes and edges), and sequence_steps. Each step needs step_id, '
              'label and operation, plus the meaningful interface fields. Use emitted values and uncertainties.')
    if arm == 'full':
        limits += (' Call the knowledge-retriever only once, with the case name and relevant assembly/production question. '
                   'Ask it to use at most four tool rounds, prioritizing case-specific sources over unrelated or repeated open-knowledge queries. '
                   'For high-impact candidate translations, report explicit moving/static IDs and travel if supported. '
                   'Past geometry runs are unavailable and must not be claimed as observations.')
    return f'{limits}\n\nINPUT:\n{payload_text(available)}'


async def run_native(case, arm, provider, journal, observations):
    from langchain_core.messages import HumanMessage, SystemMessage, message_to_dict
    from native import NativeTrace, load_agent, model_for
    scope = REPO / '.local-rebuild/p3-graphs' / journal.out.name
    if scope.exists():
        raise ValueError('Native run sandbox already exists')
    scope.mkdir(parents=True)
    model = model_for(provider, journal)
    module = await asyncio.to_thread(load_agent, case, model, scope)
    agent = module.step_only_agent if arm == 'step_only' else module.agent
    configuration = {'recursion_limit': 28, 'max_concurrency': 1, 'callbacks': [NativeTrace(journal)]}
    prompt = native_prompt(case, arm, observations)
    (journal.out / 'prompt.txt').write_text(prompt, encoding='utf-8')
    messages = []
    error = None
    try:
        async with asyncio.timeout(420):
            async for update in agent.astream({'messages': [HumanMessage(content=prompt)]}, configuration, stream_mode='values'):
                messages = update.get('messages', messages)
                dump(journal.out / 'transcript.json', journal.safe([message_to_dict(message) for message in messages]))
    except Exception as exc:
        error = type(exc).__name__
    plan_file = scope / 'tmp/plan.json'
    if plan_file.is_file() and plan_file.stat().st_size <= 5_000_000:
        raw = journal.scrub(plan_file.read_text(encoding='utf-8-sig'))
        (journal.out / 'model_plan.txt').write_text(raw, encoding='utf-8')
        try:
            plan, normalization = parse(raw)
            return plan, normalization, 'native /tmp/plan.json', error
        except (ValueError, TypeError):
            pass
    state = candidates(messages)
    if state[0] is not None or journal.calls >= journal.limit or not messages:
        return (*state, error)
    # The native graph may finish with a length-truncated tool argument. Give
    # the same model a bounded plain-JSON exit using its completed observations.
    # The candidate and the subsequent native gate are still separate artifacts.
    completed = []
    for message in messages:
        if getattr(message, 'type', None) != 'tool':
            continue
        content = journal.safe(message.content)
        if getattr(message, 'name', '') not in ('write_file', 'edit_file', 'write_todos'):
            completed.append({'tool': message.name, 'content': content})
    if not any(item['tool'] == 'task' for item in completed):
        return (*state, error)
    compact = payload_text(completed)
    if len(compact) > 135_000:
        compact = compact[:135_000] + '\n[Observation list clipped to its finalization character budget.]'
    requested = ('Emit a complete concise JSON assembly candidate relying on completed native observations. '
                 'Use schema_version=step-to-process/assembly-plan/v1 and exact project_id. Include part_analyses, '
                 'evidence_trace, constraint_dag with nodes/edges, and sequence_steps with step_id,label,operation,'
                 'process_primitive and interface_spec. Never claim a check that has not happened. '
                 'This finalization has no model tools; the native EvidenceGate runs separately on your candidate. ' + COMPACT)
    final_prompt = (prompt + '\n\nCompleted native tool observations:\n' + compact
                    + '\n\nExact output JSON Schema:\n' + payload_text(read(HERE / 'assembly_plan.schema.json')))
    (journal.out / 'finalization_prompt.txt').write_text(final_prompt, encoding='utf-8')
    journal.plan_trace('candidate_finalization', {'completed_tool_observations': len(completed), 'reason': 'No parsed candidate from native graph'})
    try:
        answer = await model.bind(response_format={'type': 'json_object'}).ainvoke([
            SystemMessage(content=requested), HumanMessage(content=final_prompt),
        ])
        raw = journal.scrub(answer.content)
        (journal.out / 'finalization_reply.txt').write_text(raw, encoding='utf-8')
        plan, normalization = parse(raw)
        return plan, normalization, 'model JSON finalization using completed native observations', error
    except Exception as exc:
        journal.plan_trace('candidate_finalization_failure', {'error_type': type(exc).__name__})
        return (*state, error or type(exc).__name__)


def run_raw(provider, observations, schema, output, round_no):
    public = {k: v for k, v in observations.items() if k != 'input_files'}
    prompt = ('Generate the plan now, using only these inputs. Output strictly JSON. Complete the whole object within '
              'the output budget. Keep part_analyses brief (part_id and name are enough for unambiguous parts), '
              'use one evidence record per actual source or relevant observation, omit default and irrelevant optional '
              'fields, and prioritize sequence_steps, interface_spec and constraint_dag.'
              + ('\n' + COMPACT if round_no >= 3 else '') + '\nINPUT\n' + payload_text(public)
              + '\nSCHEMA\n' + payload_text(schema))
    (output / 'prompt.txt').write_text(prompt, encoding='utf-8')
    answer = provider.call('raw', [{'role': 'user', 'content': prompt}])
    raw = answer.get('content') or ''
    (output / 'model_plan.txt').write_text(raw, encoding='utf-8')
    try:
        return (*parse(raw), 'direct assistant JSON', None)
    except json.JSONDecodeError as exc:
        dump(output / 'parse_failure.json', {'location': exc.pos, 'message': exc.msg, 'source': 'raw provider content'})
        return None, None, 'direct assistant JSON', 'JSONDecodeError'


def path_candidate(case, plan, observations):
    """Register one check based on actual model steps and independent nominal CAD axes."""
    steps = plan.get('sequence_steps') or []
    found = set()
    tracked = {item['id'] for item in observations['occurrences']}
    for step in steps:
        interface = step.get('interface_spec') or {}
        moving = set(interface.get('moving_part_ids') or [])
        base = set(interface.get('base_part_ids') or [])
        active = (case == 'vise' and 'node-2' in (base | found) and 'node-4' in moving
                  or case == 'battery' and moving == {'node-21'})
        if active and moving and moving <= tracked and base <= tracked:
            environment = (found | base) - moving
            if not environment:
                return None, 'No assembled environment for nominated motion'
            pose = interface.get('pose_requirement') or {}
            direction = pose.get('approach_direction') or step.get('direction')
            if case == 'vise':
                default_direction, travel = [1, 0, 0], 160
                context = 'Guide axis +X from completion STEP and fixed/moving jaw interface, static group from model sequence and base roles'
            else:
                default_direction, travel = [0, 1, 0], 30
                context = 'The isolation plate lies outside the module on the −Y side of nominal STEP; inward normal +Y. Static group from model sequence and base roles'
            if isinstance(direction, list) and len(direction) == 3 and all(isinstance(v, (float, int)) for v in direction) and any(direction):
                norm = sum(value * value for value in direction) ** .5
                axis = [value / norm for value in direction]
                context = 'Explicit model approach vector; standard offset length selected for this interface; environment from model sequence and base roles'
            else:
                axis = default_direction
            return {'candidate_id': f"p3-{case}-{step['step_id']}", 'source_step_id': step['step_id'],
                    'static_part_ids': sorted(environment), 'moving_part_ids': sorted(moving),
                    'sampling': {'start_offset_axis': [-value for value in axis], 'assembly_direction': axis,
                                 'travel_mm': travel, 'step_mm': 1, 'threshold_mm3': 1e-6}}, context
        found.update(moving & tracked)
    return None, 'No suitable step with the required model-emitted instance roles'


def geometry_check(case, plan, observations, output):
    candidate, context = path_candidate(case, plan, observations)
    if candidate is None:
        return {'status': 'NotTriggered', 'reason': context}
    registered = output / 'geo_candidate.json'
    result = output / 'geo_report.json'
    dump(registered, {**candidate, 'path_derivation': context})
    environment = Path(sys.executable).resolve().parents[1] / 'pyoccenv'
    env = os.environ.copy()
    env['PATH'] = os.pathsep.join(str(p) for p in (environment, environment / 'Library/bin', environment / 'Scripts')) + os.pathsep + env['PATH']
    for key in ('NEO4J_PASSWORD', 'PYTHONPATH'):
        env.pop(key, None)
    clock = time.perf_counter()
    try:
        process = subprocess.run([str(environment / 'python.exe'), '-X', 'utf8', str(HERE / 'geo.py'), case,
                                  str(registered), str(result)], env=env, timeout=175,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired:
        return {'status': 'NeedsReview', 'reason': 'OCC timed out', 'wall_s': time.perf_counter() - clock, 'triggered': True}
    if process.returncode != 0 or not result.is_file():
        return {'status': 'NeedsReview', 'reason': 'OCC exited without complete evidence', 'exit_code': process.returncode,
                'wall_s': time.perf_counter() - clock, 'triggered': True}
    data = read(result)
    return {'status': data['status'], 'triggered': True, 'path': ref(result), 'wall_s': time.perf_counter() - clock,
            'candidate_id': candidate['candidate_id'], 'source_step_id': candidate['source_step_id'],
            'sample_count': data['sample_count'], 'first_interference_offset_mm': data['first_interference_offset_mm'],
            'max_interference_volume_mm3': data['max_interference_volume_mm3'],
            'interfering_pairs': data['interfering_pairs'], 'tested_moving_part_ids': candidate['moving_part_ids'],
            'tested_static_part_ids': candidate['static_part_ids']}


def evidence_check(plan, output):
    from src.agent.evidence_gate_tools import build_evidence_gate_tools

    native_gate = next(tool for tool in build_evidence_gate_tools() if tool.name == 'evidence_gate_validate_plan_json')
    report = json.loads(native_gate.invoke({'plan_json': payload_text(plan), 'mutate': True}))
    dump(output / 'native_evidencegate_review.json', report)
    if report.get('plan'):
        dump(output / 'gate_plan.json', report['plan'])
    return {'called': True, 'schema_parsed': report['ok'], 'valid': report.get('valid'),
            'issue_count': len(report.get('report', {}).get('issues', []))}


def geometry_admission(case, plan, geometry, output):
    if case != 'vise' or not geometry.get('path'):
        return plan
    # This runner adds only solver-produced fields. The model candidate is
    # archived first and scored before the gate adds evidence.
    admitted = deepcopy(plan)
    slot = next(step for step in admitted['sequence_steps'] if step['step_id'] == geometry['source_step_id'])
    slot['requires_geometric_validation'] = True
    slot['geometric_feasibility'] = {key: geometry[key] for key in ('candidate_id', 'status', 'sample_count',
        'first_interference_offset_mm', 'max_interference_volume_mm3', 'interfering_pairs')}
    slot['geometric_feasibility'].update(checked_path=True, report_path=geometry['path']['path'], threshold_mm3=1e-6,
        limitations=['Discrete, rigid translation at the path and samples recorded in the P3 report.'])
    dump(output / 'geo_annotated_candidate.json', admitted)
    return admitted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=CASES)
    parser.add_argument('arm', choices=('preflight', 'raw', 'step_only', 'full'))
    parser.add_argument('round', type=int)
    args = parser.parse_args()
    started = time.perf_counter()
    output = HERE / 'runs' / f'{args.case}-{args.arm}-{args.round:02d}'
    output.mkdir(parents=True, exist_ok=False)
    status = {'case': args.case, 'arm': args.arm, 'round': args.round,
              'started_utc': datetime.now(timezone.utc).isoformat(), 'status': 'Started'}
    status['runner_files'] = [ref(HERE / name) for name in ('run.py', 'native.py', 'provider.py', 'common.py', 'geo.py')]
    dump(output / 'run.json', status)
    provider = None
    try:
        provider = Provider(output / 'http')
        if args.arm != 'raw':
            from native import Journal, settings

            secrets = settings(args.case, kg=args.arm in {'preflight', 'full'})

            def scrub(value):
                if isinstance(value, str):
                    for secret in secrets:
                        if len(secret) >= 6:
                            value = value.replace(secret, '[redacted]')
                return provider.scrub(value)

            journal = Journal(output, scrub, limit=3 if args.arm == 'preflight' else 22)
        if args.arm == 'preflight':
            status['status'] = asyncio.run(preflight(args.case, provider, journal))
        else:
            observation = make_input(args.case)
            dump(output / 'input.json', observation if args.arm != 'step_only' else
                 {k: v for k, v in observation.items() if k != 'source_text'})
            schema_path = HERE / 'assembly_plan.schema.json'
            schema = read(schema_path)
            status['schema'] = ref(schema_path)
            if args.arm == 'raw':
                plan, edit, source, runtime_error = run_raw(provider, observation, schema, output, args.round)
            else:
                plan, edit, source, runtime_error = asyncio.run(run_native(args.case, args.arm, provider, journal, observation))
            status.update(candidate_source=source, normalization=edit, runtime_error=runtime_error)
            if plan is None:
                status['status'] = 'UnparseableModelOutput' if runtime_error == 'JSONDecodeError' else 'NoCandidate'
            else:
                dump(output / 'candidate.json', plan)
                issues = [{'location': list(err.absolute_path), 'rule': err.validator}
                          for err in Draft202012Validator(schema).iter_errors(plan)]
                status.update(schema_errors=issues[:100], schema_error_count=len(issues))
                if isinstance(plan, dict) and not issues and plan.get('project_id') == CASES[args.case]['project_id']:
                    status['status'] = 'CandidateSchemaValid'
                    if args.arm == 'full':
                        status['geogate'] = geometry_check(args.case, plan, observation, output)
                    else:
                        status['geogate'] = {'status': 'DisabledByMethod'}
                    if args.arm != 'raw':
                        gate_input = geometry_admission(args.case, plan, status['geogate'], output)
                        status['evidencegate_postcheck'] = evidence_check(gate_input, output)
                    if status['geogate']['status'] in {'Rejected', 'NeedsReview'}:
                        status['disposition'] = 'GeoGateHold'
                    elif args.arm != 'raw' and not status['evidencegate_postcheck']['valid']:
                        status['disposition'] = 'EvidenceGateHold'
                    else:
                        status['disposition'] = 'CandidateRetained'
                        gate_output = output / 'native_evidencegate_review.json'
                        retained = read(gate_output).get('plan') if gate_output.is_file() else plan
                        final_issues = list(Draft202012Validator(schema).iter_errors(retained))
                        if final_issues:
                            status['disposition'] = 'PostGateSchemaReview'
                        else:
                            dump(output / 'plan.json', retained)
                else:
                    status['status'] = 'InvalidCandidate'
    except Exception as exc:
        status.update(status='ProviderFailure' if isinstance(exc, ProviderFailure) else 'ExecutionFailure',
                      error_type=type(exc).__name__)
    finally:
        if provider:
            provider.close()
        status['wall_s'] = time.perf_counter() - started
        dump(output / 'run.json', status)
        print(args.case, args.arm, status['status'], round(status['wall_s'], 3), flush=True)
    return int(status['status'] not in {'Ready', 'CandidateSchemaValid'})


if __name__ == '__main__':
    # Native dependencies can print local paths on stderr. Publish only the
    # deliberately filtered error types and tool/HTTP statuses in run artifacts.
    with open(os.devnull, 'w', encoding='utf-8') as quiet:
        sys.stderr = quiet
        sys.exit(main())
