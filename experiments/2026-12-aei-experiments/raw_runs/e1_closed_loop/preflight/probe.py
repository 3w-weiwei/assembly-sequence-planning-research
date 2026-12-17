"""New live checks using the P3 native transport and isolated case CAD cache."""

import argparse
import asyncio
import base64
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
P3 = REPO / 'experiments/2026-12-indin-experiments/raw_runs/p3_online'
sys.path.insert(0, str(P3))

from common import CASES, dump
from native import Journal, model_for, safe_text_block
from provider import BASE, MODEL, Provider
from run import blocks, json_text

from jsonschema import Draft202012Validator
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool
from langchain_mcp_adapters.client import MultiServerMCPClient


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def graph_check(port, config):
    from dotenv import dotenv_values
    from neo4j import GraphDatabase, Query, READ_ACCESS

    config = dotenv_values(config, interpolate=False)
    user = config.get('NEO4J_USERNAME') or config.get('NEO4J_USER') or 'neo4j'
    queries = {
        'version': 'CALL dbms.components() YIELD versions RETURN versions',
        'nodes': 'MATCH (n) RETURN count(n) AS total',
        'relationships': 'MATCH ()-[r]->() RETURN count(r) AS total',
        'relationship_types': 'MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS total ORDER BY type',
        'telemetry_settings': "SHOW SETTINGS 'dbms.usage_report.enabled', 'dbms.fleet_manager.enabled', "
                              "'server.fleet_discovery.enabled' YIELD name, value RETURN name, value ORDER BY name",
    }
    report = {'port': port, 'access': 'READ', 'queries': {}}
    started = time.perf_counter()
    try:
        with GraphDatabase.driver(f'bolt://127.0.0.1:{port}', auth=(user, config['NEO4J_PASSWORD']),
                                  connection_timeout=4) as driver:
            with driver.session(database=config.get('NEO4J_DATABASE') or 'neo4j', default_access_mode=READ_ACCESS) as session:
                for name, statement in queries.items():
                    report['queries'][name] = {'cypher': statement, 'rows': session.run(Query(statement, timeout=10)).data()}
    except Exception as exc:
        report['error_type'] = type(exc).__name__
    report['wall_s'] = time.perf_counter() - started
    return report


async def cad_check(case, runtime, journal, refit):
    cfg = CASES[case]
    root = HERE / 'runtime/viewer/project-data'
    target = root / cfg['project_id']
    evidence = {}
    for filename in ('source.step', 'manifest.json', 'assembly.json', 'thumbnail.svg'):
        original = runtime / 'only_viewer/project-data' / cfg['project_id'] / filename
        digest = sha(target / filename)
        assert digest == sha(original)
        evidence[filename] = {'sha256': digest, 'bytes': (target / filename).stat().st_size}
    assert evidence['source.step']['sha256'] == sha(REPO / cfg['step'])
    client = MultiServerMCPClient({'cad': {'transport': 'stdio', 'command': 'node', 'args': ['mcp-server.js'],
        'cwd': str(runtime / 'only_viewer'), 'env': {'STEP_CAD_PROJECT_ROOT': str(root), 'STEP_CAD_INLINE_IMAGES': '1',
                    'STEP_CAD_VIEWER_HOST': '127.0.0.1', 'STEP_CAD_VIEWER_PORT': '3100'}, 'encoding': 'utf-8'}})
    started = time.perf_counter()
    async with asyncio.timeout(55):
        tools = {item.name: item for item in await client.get_tools()}
        summary = json_text(await tools['cad_get_model_summary'].ainvoke({'project_id': cfg['project_id']}))
        assert summary['stats']['partCount'] == cfg['part_count']
        view = {'preset': 'iso'}
        if refit:
            view['distance'] = 2 * math.hypot(*summary['bounds']['size'].values())
        result = await tools['cad_render_view'].ainvoke({'project_id': cfg['project_id'], 'view': view})
        rendered = blocks(result)
    image, = [url for item in rendered if isinstance(item, dict) and (url := safe_text_block(item))]
    blob = base64.b64decode(image.split(',', 1)[1], validate=True)
    assert blob.startswith(b'\x89PNG\r\n\x1a\n')
    return image, {'project_id': cfg['project_id'], 'tool': 'cad_render_view', 'case_cache': evidence,
                   'view': view, 'camera': json_text(result)['evidence']['camera'],
                   'parts': summary['stats']['partCount'], 'wall_s': time.perf_counter() - started,
                   'png': {'path': journal.image_file(image), 'sha256': hashlib.sha256(blob).hexdigest(),
                           'width': int.from_bytes(blob[16:20], 'big'), 'height': int.from_bytes(blob[20:24], 'big'),
                           'bytes': len(blob)}}


@tool
def lookup_marker(code: str) -> str:
    """Look up a test marker for the given diagnostic code."""
    return {'AEI17': 'COBALT-4'}.get(code, 'UNKNOWN')


async def online(case, runtime, output, report, refit):
    provider = Provider(output)
    journal = Journal(output, provider.scrub, limit=6)
    try:
        started = time.perf_counter()
        listing = provider.client.get(BASE + '/models', headers={'Authorization': 'Bearer ' + provider.key})
        models = (listing.json().get('data') or []) if listing.is_success else []
        catalog = next((item for item in models if item.get('id') == MODEL), {})
        report['models'] = {'status': listing.status_code, 'wall_s': time.perf_counter() - started,
                            'catalog': {key: catalog[key] for key in ('id', 'display_name', 'name', 'input_modalities',
                                        'output_modalities', 'capabilities', 'modalities') if key in catalog}}
        model = model_for(provider, journal)
        json_model = model.bind(response_format={'type': 'json_object'}, max_tokens=1400)
        if not refit:
            await fixture_checks(model, json_model, report)
        try:
            image, report['cad'] = await cad_check(case, runtime, journal, refit)
            messages = [HumanMessage(content=[{'type': 'text', 'text': 'Look at this image and return a JSON object with '
                        'category (mechanical_vise, rectangular_module, or other) and cue (one visible physical feature).'},
                        {'type': 'image_url', 'image_url': {'url': image}}])]
            reply = await json_model.ainvoke(messages)
            body = json.loads(reply.content)
            expected = {'vise': 'mechanical_vise', 'battery': 'rectangular_module'}[case]
            report['vision'] = {'ok': body.get('category') == expected and bool(body.get('cue')), 'expected': expected,
                                'response': provider.scrub(body)}
        except Exception as exc:
            report['vision'] = {'ok': False, 'error_type': type(exc).__name__}
    finally:
        provider.close()


async def fixture_checks(model, json_model, report):
    from src.agent.assembly_plan_schema import AssemblyPlanningResult

    try:
        schema = AssemblyPlanningResult.model_json_schema()
        schema['required'] = ['schema_version', 'project_id', 'part_analyses', 'evidence_trace', 'constraint_dag', 'sequence_steps']
        prompt = ('Return JSON only, using the compact native AssemblyPlanningResult fields. Fixture only: '
                  'project_id=aei-fixture; base P0 is placed in step S0; insert pin P1 into P0 in S1. '
                  'Declare both parts, two steps with interface_spec.moving_part_ids and base_part_ids, '
                  'one hard S0 to S1 edge, and no evidence records. Use schema_version '
                  'step-to-process/assembly-plan/v1. Schema: ' + json.dumps(schema, ensure_ascii=False))
        reply = await json_model.ainvoke([HumanMessage(content=prompt)])
        body = json.loads(reply.content)
        Draft202012Validator(schema).validate(body)
        plan = AssemblyPlanningResult.model_validate(body)
        assert plan.project_id == 'aei-fixture' and len(plan.sequence_steps) == 2 and len(plan.constraint_dag.edges) == 1
        report['structured'] = {'ok': True, 'fixture': 'aei-fixture', 'native_schema': plan.schema_version}
    except Exception as exc:
        report['structured'] = {'ok': False, 'error_type': type(exc).__name__}
    try:
        bound = model.bind_tools([lookup_marker]).bind(max_tokens=256)
        query = [HumanMessage(content='Call lookup_marker with code AEI17. Then return just the exact tool value.')]
        chosen = await bound.ainvoke(query)
        call, = chosen.tool_calls
        assert call['name'] == 'lookup_marker' and call['args'] == {'code': 'AEI17'}
        result = lookup_marker.invoke(call['args'])
        followup = await bound.ainvoke([*query, chosen, ToolMessage(content=result, tool_call_id=call['id'])])
        report['tool_roundtrip'] = {'ok': followup.content.strip() == result, 'name': call['name'], 'fixture_return': result}
    except Exception as exc:
        report['tool_roundtrip'] = {'ok': False, 'error_type': type(exc).__name__}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=CASES)
    parser.add_argument('runtime', type=Path)
    parser.add_argument('graph_config', type=Path)
    parser.add_argument('output_name')
    parser.add_argument('--graph-only', action='store_true')
    parser.add_argument('--refit', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9-]+', args.output_name):
        parser.error('output_name must be a safe directory name')
    output = HERE / args.output_name
    output.mkdir(exist_ok=False)
    report = {'repo': '<repo>', 'case': args.case, 'kind': 'fresh preflight', 'time_utc': datetime.now(timezone.utc).isoformat(),
              'packages': {name: importlib.metadata.version(name) for name in ('langchain-openai', 'langgraph', 'neo4j', 'pydantic')}}
    try:
        if not args.graph_only:
            asyncio.run(online(args.case, args.runtime, output, report, args.refit))
        report['graph'] = graph_check(CASES[args.case]['port'], args.graph_config)
    except Exception as exc:
        report['probe_error_type'] = type(exc).__name__
    finally:
        dump(output / 'status.json', report)


if __name__ == '__main__':
    main()
