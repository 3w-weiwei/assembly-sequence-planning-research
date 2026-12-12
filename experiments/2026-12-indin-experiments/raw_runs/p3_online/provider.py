"""Constrained official model transport with per-call replies and safe request logs."""

import base64
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import os
import re
import time

import httpx

from common import dump, sha

MODEL = 'deepseek-flash'
BASE = 'https://api.deepseek.com'
CAP = 8000


class ProviderFailure(Exception):
    pass


def payload_text(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def request_blocks(content):
    if isinstance(content, str):
        return {'characters': len(content), 'sha256': sha(content.encode())}
    summary = []
    for part in content or []:
        if part['type'] == 'image_url':
            mime, data = part['image_url']['url'].split(',', 1)
            blob = base64.b64decode(data, validate=True)
            summary.append({'type': 'image_url', 'mime': mime, 'bytes': len(blob), 'sha256': sha(blob)})
        else:
            summary.append({'type': 'text', **request_blocks(part['text'])})
    return summary


def delay(headers, attempt):
    hint = headers.get('Retry-After', '')
    if hint.isdecimal():
        return int(hint)
    if hint:
        try:
            return max(0, (parsedate_to_datetime(hint) - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError):
            pass
    return 4 * 2 ** attempt


class Provider:
    def __init__(self, output):
        if os.environ.pop('STEP_PROCESS_LLM_BASE_URL', None) != BASE or os.environ.pop('STEP_PROCESS_LLM_MODEL', None) != MODEL:
            raise ProviderFailure('BindingMismatch')
        self.key = os.environ.pop('STEP_PROCESS_LLM_API_KEY', '')
        if not self.key:
            raise ProviderFailure('MissingBoundCredential')
        self.output = output
        self.count = 0
        self.client = httpx.Client(trust_env=False, follow_redirects=False, timeout=httpx.Timeout(125, connect=10))

    def scrub(self, value):
        if isinstance(value, str):
            value = value.replace(self.key, '[redacted]')
            return re.sub(r'(?<![A-Za-z])[A-Za-z]:[/\\][^\r\n"<>|]*(?=[\r\n"<>|]|$)', '[local-path]', value)
        if isinstance(value, list):
            return [self.scrub(item) for item in value]
        if isinstance(value, dict):
            return {key: self.scrub(item) for key, item in value.items()}
        return value

    def call(self, stage, messages, *, tools=(), json_output=True, cap=CAP, retries=3):
        self.count += 1
        started = time.perf_counter()
        body = {'model': MODEL, 'temperature': 0, 'thinking': {'type': 'disabled'}, 'stream': False,
                'max_tokens': cap, 'messages': messages}
        if tools:
            body['tools'] = list(tools)
            body['tool_choice'] = 'auto'
        if json_output:
            body['response_format'] = {'type': 'json_object'}
        trace = {'stage': stage, 'request': {k: v for k, v in body.items() if k not in {'messages', 'tools'}},
                 'message_summaries': [{'role': m['role'], 'content': request_blocks(m.get('content')),
                                        'tool_call_count': len(m.get('tool_calls') or [])} for m in messages],
                 'body_sha256': sha(payload_text(body).encode()),
                 'tool_names': [x['function']['name'] for x in tools], 'attempts': []}
        file = self.output / f'{self.count:02d}-{stage}.json'
        dump(file, trace)
        for retry in range(min(3, retries)):
            mark = time.perf_counter()
            try:
                response = self.client.post(BASE + '/chat/completions', json=body,
                                            headers={'Authorization': 'Bearer ' + self.key})
                event = {'http_status': response.status_code, 'wall_s': time.perf_counter() - mark}
                trace['attempts'].append(event)
                if response.status_code in (429, 500, 502, 503, 504) and retry + 1 < min(3, retries):
                    pause = delay(response.headers, retry)
                    event['retry_after_s'] = pause
                    dump(file, trace)
                    if pause <= 90:
                        time.sleep(pause)
                        continue
                if response.is_success:
                    raw = response.json()
                    trace['reply'] = self.scrub(raw)
                    trace['wall_s'] = time.perf_counter() - started
                    dump(file, trace)
                    return trace['reply']['choices'][0]['message']
                try:
                    error = response.json().get('error') or {}
                    event['provider_error_type'] = self.scrub(str(error.get('type') or ''))[:100]
                    event['provider_error_code'] = self.scrub(str(error.get('code') or ''))[:100]
                except (ValueError, TypeError, AttributeError):
                    pass
                break
            except (httpx.HTTPError, ValueError, IndexError, KeyError) as exc:
                trace['attempts'].append({'error_type': type(exc).__name__, 'wall_s': time.perf_counter() - mark})
                if isinstance(exc, httpx.ConnectError) and retry == 0 and retries > 1:
                    time.sleep(2)
                    continue
                break
        trace['wall_s'] = time.perf_counter() - started
        dump(file, trace)
        raise ProviderFailure(stage)

    def close(self):
        self.client.close()
