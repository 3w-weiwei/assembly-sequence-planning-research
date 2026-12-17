"""Freeze case inputs from raw documents, the KG export and real CAD MCP."""

import argparse
import asyncio
import base64
from collections import Counter
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(HERE / 'preflight'))
from probe import blocks, graph_check, json_text, safe_text_block
from common import CASES, dump, ref
from langchain_mcp_adapters.client import MultiServerMCPClient

FROZEN = HERE / 'frozen'
LOCAL = re.compile(r'(?i)(?:[A-Z]:[/\\]|file:///)[^\r\n<>"\[\]{}|]+')


def safe(value):
    if isinstance(value, str):
        return LOCAL.sub('<local-path>', value)
    if isinstance(value, dict):
        return {key: safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [safe(item) for item in value]
    return value


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.hidden = False

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script'):
            self.hidden = True
        if tag == 'img':
            src = dict(attrs).get('src')
            if src:
                self.text.append(f'[illustration {Path(src).name}]')

    def handle_endtag(self, tag):
        if tag in ('style', 'script'):
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.text.append(data.strip())


def source_documents(case):
    root = REPO / 'data/raw' / case
    documents = []
    drawings = []
    for path in sorted(p for p in root.rglob('*') if p.is_file()):
        suffix = path.suffix.lower()
        if suffix == '.pdf':
            text = subprocess.check_output(['pdftotext', '-layout', '-enc', 'UTF-8', str(path), '-']).decode()
            for page, part in enumerate(text.split('\f'), 1):
                if part.strip():
                    documents.append({'id': f'{path.name}#page={page}', 'text': part.strip()})
        elif suffix == '.html':
            parser = VisibleText()
            parser.feed(path.read_text(encoding='utf-8-sig'))
            documents.extend({'id': f'{path.name}#text={i}', 'text': segment} for i, segment in enumerate(parser.text, 1))
        elif suffix == '.png':
            drawings.append({'id': path.name, **ref(path)})
    return documents, drawings


def layout_facts(case):
    graph = REPO / f'data/processed/{case}/neo4j/graph.json'
    data = json.loads(graph.read_text(encoding='utf-8-sig'))
    omitted = {'TraceableTriple', 'Face', 'OntologyClass', 'OntologyRelation'}
    property_keys = {'name', 'title', 'label', 'description', 'text', 'value', 'unit', 'number', 'step_no',
                     'node_id', 'source_id', 'locator', 'sigma_locator', 'process_number', 'source_line', 'uid'}
    kept = {}
    for node in data['nodes']:
        if set(node['labels']) & omitted:
            continue
        kept[node['id']] = {'id': f'kg-{len(kept) + 1}', 'labels': node['labels'],
                            'properties': {k: v for k, v in node['props'].items() if k in property_keys}}
    edges = []
    for edge in data['edges']:
        if edge['source'] not in kept or edge['target'] not in kept:
            continue
        edges.append({'src': kept[edge['source']]['id'], 'dst': kept[edge['target']]['id'], 'type': edge['type'],
                      'props': {k: v for k, v in edge['props'].items() if k in property_keys}})
    return {'source': ref(graph), 'exported_at_utc': data['exported_at_utc'],
            'full_size': [len(data['nodes']), len(data['edges'])], 'nodes': list(kept.values()), 'edges': edges}


async def capture(case, runtime, output):
    project = CASES[case]['project_id']
    root = HERE / 'preflight/runtime/viewer/project-data'
    target = root / project
    assert hashlib.sha256((target / 'source.step').read_bytes()).hexdigest() == ref(REPO / CASES[case]['step'])['sha256']
    for name in ('manifest.json', 'assembly.json', 'source.step', 'thumbnail.svg'):
        assert (target / name).read_bytes() == (runtime / 'only_viewer/project-data' / project / name).read_bytes()
    client = MultiServerMCPClient({'cad': {'transport': 'stdio', 'command': 'node', 'args': ['mcp-server.js'],
        'cwd': str(runtime / 'only_viewer'), 'env': {'STEP_CAD_PROJECT_ROOT': str(root), 'STEP_CAD_INLINE_IMAGES': '1',
                'STEP_CAD_VIEWER_HOST': '127.0.0.1', 'STEP_CAD_VIEWER_PORT': '3100'}, 'encoding': 'utf-8'}})
    async with asyncio.timeout(90):
        tools = {item.name: item for item in await client.get_tools()}
        args = {'project_id': project}
        summary = json_text(await tools['cad_get_model_summary'].ainvoke(args))
        parts = json_text(await tools['cad_get_parts'].ainvoke(args))
        contacts = json_text(await tools['cad_get_contact_pairs'].ainvoke({**args, 'compact': True}))
        import math
        distance = 2 * math.hypot(*summary['bounds']['size'].values())
        result = await tools['cad_render_view'].ainvoke({**args, 'view': {'preset': 'iso', 'distance': distance}})
    url, = [url for item in blocks(result) if isinstance(item, dict) and (url := safe_text_block(item))]
    image = output / 'cad-iso.png'
    image.write_bytes(base64.b64decode(url.split(',', 1)[1], validate=True))
    assert image.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    return safe({'summary': summary, 'parts': parts, 'contacts': contacts, 'view': json_text(result),
                 'image': ref(image), 'tool_names': ['cad_get_model_summary', 'cad_get_parts',
                 'cad_get_contact_pairs', 'cad_render_view']})


async def freeze(case, runs, local):
    output = FROZEN / case
    output.mkdir(parents=True, exist_ok=False)
    graph = graph_check(CASES[case]['port'], local)
    dump(output / 'graph_read_only.json', graph)
    telemetry = graph['queries']['telemetry_settings']['rows']
    assert len(telemetry) == 3 and all(row['value'] == 'false' for row in telemetry)
    kg = layout_facts(case)
    assert kg['full_size'] == [graph['queries'][key]['rows'][0]['total'] for key in ('nodes', 'relationships')]
    docs, drawings = source_documents(case)
    for value, name in ((safe(docs), 'source_text.json'), (drawings, 'source_drawings.json'), (safe(kg), 'kg_projection.json')):
        dump(output / name, value)
    dump(output / 'cad.json', await capture(case, runs / case, output))
    manifest = json.loads((HERE / 'preflight/input_manifest.json').read_text(encoding='utf-8'))
    for record in [manifest['e1_planning_input_candidates'][case]['canonical_step'],
                   *manifest['e1_planning_input_candidates'][case]['raw_sources']]:
        assert ref(REPO / record['path']) == record
    dump(output / 'manifest.json', {'case': case, 'step': ref(REPO / CASES[case]['step']),
          'preflight_input_manifest': ref(HERE / 'preflight/input_manifest.json'), 'source_count': Counter(row['id'].split('#')[0] for row in docs),
          'entrypoints': [ref(HERE / 'assets.py'), ref(Path(__file__).resolve().parent / 'preflight/probe.py')],
          'artifacts': [ref(path) for path in sorted(output.iterdir())]})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=CASES)
    parser.add_argument('runs', type=Path)
    parser.add_argument('local_config', type=Path)
    args = parser.parse_args()
    asyncio.run(freeze(args.case, args.runs, args.local_config))
