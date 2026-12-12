"""Connect the unmodified native LangGraph entry points to the official model."""

import base64
import asyncio
from dataclasses import fields, is_dataclass
import json
import logging
import os
from pathlib import Path
import shutil
import sys
import time
import types

from dotenv import dotenv_values
import httpx
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import message_to_dict
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from openai import RateLimitError

from pydantic import PrivateAttr

from common import CASES, REPO, dump, ref, sha
from provider import BASE, MODEL, CAP, delay, request_blocks


def settings(case, kg):
    local = dotenv_values(os.environ.pop('INDIN_LOCAL_CONFIG'), interpolate=False)
    for key in ('NEO4J_USERNAME', 'NEO4J_USER', 'NEO4J_PASSWORD', 'NEO4J_DATABASE', 'NEO4J_URI'):
        os.environ.pop(key, None)
        if kg and key != 'NEO4J_URI' and local.get(key):
            os.environ[key] = local[key]
    if kg:
        os.environ['NEO4J_URI'] = f"bolt://127.0.0.1:{CASES[case]['port']}"
    return [str(local[key]) for key in local if key.endswith(('KEY', 'PASSWORD', 'TOKEN')) and local[key]]


def mcp_client(case):
    runtime = Path(os.environ['INDIN_RUNTIME_CASE']) / 'only_viewer'
    reference = runtime / 'project-data' / CASES[case]['project_id']
    staged = REPO / '.local-rebuild/p3-cad-cache'
    target = staged / reference.name
    target.mkdir(parents=True, exist_ok=True)
    for item in ('manifest.json', 'assembly.json', 'source.step', 'thumbnail.svg'):
        src = reference / item
        local = target / item
        if not local.exists():
            shutil.copyfile(src, local)
        if item == 'source.step' and sha(local.read_bytes()) != sha((REPO / CASES[case]['step']).read_bytes()):
            raise ValueError('Cached STEP mismatch')
    return MultiServerMCPClient({'cad': {'transport': 'stdio', 'command': 'node', 'args': ['mcp-server.js'],
        'cwd': str(runtime), 'env': {'STEP_CAD_PROJECT_ROOT': str(staged), 'STEP_CAD_INLINE_IMAGES': '1',
                                    'STEP_VIEWER_RENDER_TIMEOUT_MS': '26000'}, 'encoding': 'utf-8'}})


def safe_text_block(block):
    if block.get('type') == 'image_url':
        return block['image_url']['url']
    if block.get('type') == 'image' and block.get('base64'):
        return 'data:' + block.get('mime_type', 'image/png') + ';base64,' + block['base64']
    if block.get('type') == 'image' and block.get('data'):
        return 'data:' + block.get('mimeType', 'image/png') + ';base64,' + block['data']
    return None


class Journal:
    def __init__(self, out, scrub, limit):
        self.out = out
        self.scrub = scrub
        self.limit = limit
        self.calls = 0
        self.events = []
        self.image_paths = {}
        self.pending_http = {}

    def image_file(self, url):
        prefix, encoded = url.split(',', 1)
        payload = base64.b64decode(encoded, validate=True)
        if prefix != 'data:image/png;base64' or not payload.startswith(b'\x89PNG\r\n\x1a\n') or len(payload) > 2_000_000:
            raise ValueError('Unexpected inlined CAD screenshot format or size')
        name = sha(payload)
        if name not in self.image_paths:
            artifact = self.out / f'cad-{name[:12]}.png'
            artifact.parent.mkdir(parents=True, exist_ok=True)
            artifact.write_bytes(payload)
            self.image_paths[name] = ref(artifact)
        return self.image_paths[name]

    def safe(self, value):
        if isinstance(value, dict):
            url = safe_text_block(value)
            if url:
                return {'type': 'image_url', 'artifact': self.image_file(url)}
            return {key: self.safe(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.safe(item) for item in value]
        if is_dataclass(value) and not isinstance(value, type):
            return {'type': type(value).__name__, 'attributes': {
                field.name: self.safe(getattr(value, field.name)) for field in fields(value)}}
        if hasattr(value, 'model_dump'):
            return self.safe(value.model_dump(mode='python'))
        if isinstance(value, (str, int, float, bool)) or value is None:
            return self.scrub(value)
        return {'unserialized_type': type(value).__name__}

    def plan_trace(self, stage, detail):
        self.events.append({'stage': stage, **self.safe(detail)})
        dump(self.out / 'events.json', self.events)

    def request(self, request):
        if request.url.scheme != 'https' or request.url.host != 'api.deepseek.com' or request.url.path != '/chat/completions':
            raise ValueError('Unexpected model destination')
        if self.calls >= self.limit:
            self.plan_trace('model_budget_stop', {'limit': self.limit, 'requests_already_sent_or_prepared': self.calls})
            raise RuntimeError('P3ModelCallBudgetReached')
        self.calls += 1
        body = json.loads(request.content)
        assert body['model'] == MODEL and body['temperature'] == 0 and body['thinking'] == {'type': 'disabled'}
        event = {'request': {k: v for k, v in body.items() if k not in ('messages', 'tools')},
                 'message_summaries': [{'role': row['role'], 'content': request_blocks(row.get('content')),
                                         'tool_call_count': len(row.get('tool_calls') or [])} for row in body['messages']],
                 'tool_names': [row['function']['name'] for row in body.get('tools', [])],
                 'request_body_sha256': sha(request.content)}
        self.pending_http[id(request)] = event, time.perf_counter(), self.calls
        dump(self.out / 'http' / f'{self.calls:03d}.json', event)

    def response(self, response):
        event, started, number = self.pending_http.pop(id(response.request))
        event['http_status'] = response.status_code
        event['latency_to_headers_s'] = time.perf_counter() - started
        retry = response.headers.get('Retry-After', '')
        if retry.isdecimal():
            event['retry_after_s'] = int(retry)
        if 200 <= response.status_code < 300:
            response.read()
            try:
                event['reply'] = self.safe(response.json())
            except ValueError:
                event['parse_error'] = 'NonJsonProviderResponse'
        event['wall_s'] = time.perf_counter() - started
        dump(self.out / 'http' / f'{number:03d}.json', event)

    async def arequest(self, request):
        self.request(request)

    async def aresponse(self, response):
        if 200 <= response.status_code < 300:
            await response.aread()
        self.response(response)


class NativeModel(ChatOpenAI):
    _sanitize = PrivateAttr(default=None)

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs):
        for attempt in range(2):
            try:
                return await super()._agenerate(messages, stop=stop, run_manager=run_manager, **kwargs)
            except RateLimitError as exc:
                pause = delay(exc.response.headers, attempt)
                if attempt or pause > 90:
                    raise
                await asyncio.sleep(pause)

    def _get_request_payload(self, input_, *, stop=None, **kwargs):
        body = super()._get_request_payload(input_, stop=stop, **kwargs)
        if 'messages' not in body:
            raise ValueError('Expected Chat Completions format')
        if 'max_completion_tokens' in body:
            body['max_tokens'] = body.pop('max_completion_tokens')
        first_system = ' '.join(str(message.get('content') or '') for message in body['messages'] if message['role'] == 'system')
        tool_rounds = sum(bool(message.get('tool_calls')) for message in body['messages'] if message['role'] == 'assistant')
        if 'You are KRA' in first_system:
            budget = 4
        elif 'You are the visual evidence selector' in first_system or '单零件装配特征分析子智能体' in first_system:
            budget = 3
        elif 'Assembly Planning Orchestrator' in first_system:
            budget = 7
        else:
            budget = None
        if body.get('tools') and budget is not None and tool_rounds >= budget:
            # Keep the original graph and evidence. End tool iteration and
            # let the same subagent emit its own answer within the trial cap.
            body['tool_choice'] = 'none'
        messages = []
        images = []
        for message in body['messages']:
            content = message.get('content')
            if message['role'] != 'tool' and images:
                messages.append({'role': 'user', 'content': [{'type': 'text', 'text': 'Images returned by the preceding local CAD tools, in their tool result order.'}, *images]})
                images = []
            if message['role'] == 'tool' and isinstance(content, list):
                kept = []
                for block in content:
                    url = safe_text_block(block)
                    if url:
                        images.append({'type': 'image_url', 'image_url': {'url': url}})
                    else:
                        kept.append(block)
                message = {**message, 'content': kept or 'CAD tool returned image evidence.'}
            messages.append(message)
        if images:
            messages.append({'role': 'user', 'content': [{'type': 'text', 'text': 'Images returned by the preceding local CAD tools, in their tool result order.'}, *images]})
        def scrub(value):
            if isinstance(value, str) and not value.startswith('data:image/png;base64,'):
                return self._sanitize(value) if self._sanitize else value
            if isinstance(value, list):
                return [scrub(item) for item in value]
            if isinstance(value, dict):
                return {key: scrub(item) for key, item in value.items()}
            return value

        if body.get('tool_choice') == 'none':
            messages.append({'role': 'user', 'content': 'The tool-round budget for this agent has ended. Return the best complete JSON output now using existing evidence. Preserve unknowns and gaps.'})
        body['messages'] = scrub(messages)
        return body


def model_for(provider, journal):
    opts = dict(trust_env=False, follow_redirects=False, timeout=httpx.Timeout(115, connect=10))
    shared = {'api_key': provider.key, 'base_url': BASE, 'model': MODEL, 'temperature': 0,
              'max_tokens': CAP, 'max_retries': 0, 'timeout': 115, 'use_responses_api': False, 'disable_streaming': True,
              'extra_body': {'thinking': {'type': 'disabled'}}}
    model = NativeModel(**shared,
       http_client=httpx.Client(**opts, event_hooks={'request': [journal.request], 'response': [journal.response]}),
       http_async_client=httpx.AsyncClient(**opts, event_hooks={'request': [journal.arequest], 'response': [journal.aresponse]}))
    model._sanitize = journal.scrub
    return model


class NativeTrace(BaseCallbackHandler):
    def __init__(self, journal):
        self.journal = journal

    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self.journal.plan_trace('tool_start', {'name': serialized.get('name'), 'run_id': str(run_id), 'input': kwargs.get('inputs') or input_str})

    def on_tool_end(self, output, *, run_id, **kwargs):
        try:
            detail = message_to_dict(output) if hasattr(output, 'type') else output
            self.journal.plan_trace('tool_end', {'run_id': str(run_id), 'output': detail})
        except (ValueError, TypeError):
            self.journal.plan_trace('tool_end', {'run_id': str(run_id), 'output_type': type(output).__name__})

    def on_tool_error(self, error, *, run_id, **kwargs):
        self.journal.plan_trace('tool_error', {'run_id': str(run_id), 'error_type': type(error).__name__})


def load_agent(case, model, sandbox):
    from deepagents import backends
    from langfuse import langchain as langfuse
    from src.agent import cad_tools, kg_tools, run_recorder

    runtime = Path(os.environ['INDIN_RUNTIME_CASE'])
    shutil.copytree(runtime / 'harness/experiments/skills', sandbox / 'skills', dirs_exist_ok=True)
    model_module = types.ModuleType('src.agent.llm')
    model_module.model = model
    sys.modules['src.agent.llm'] = model_module
    original = backends.FilesystemBackend
    backends.FilesystemBackend = lambda **kwargs: original(root_dir=sandbox, virtual_mode=True)
    backends.LocalShellBackend = lambda **kwargs: original(root_dir=sandbox, virtual_mode=True)
    langfuse.CallbackHandler = BaseCallbackHandler
    run_recorder._RECORD_ROOT = sandbox.parent / (sandbox.name + '-records')
    kg_tools.KG_TOOLS = [tool for tool in kg_tools.KG_TOOLS if tool.name != 'kg_read_only_cypher']
    allowed = {'cad_get_model_summary', 'cad_get_assembly_tree', 'cad_get_parts', 'cad_get_contact_pairs',
               'cad_get_part', 'cad_get_face', 'cad_get_pair', 'cad_render_view', 'cad_render_part_multiview',
               'cad_render_section_view', 'cad_render_contact_pair_multiview', 'cad_render_move_preview', 'cad_render_evidence_bundle'}

    def tools():
        import asyncio
        return [tool for tool in asyncio.run(mcp_client(case).get_tools()) if tool.name in allowed]

    cad_tools.get_mcp_tools = tools
    logging.getLogger('neo4j.notifications').setLevel(logging.ERROR)
    from src.agent import cad_agent

    return cad_agent
