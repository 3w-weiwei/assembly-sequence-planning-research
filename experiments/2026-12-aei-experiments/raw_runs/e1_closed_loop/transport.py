"""Bounded official Chat Completions transport with independent HTTP records."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import time

import httpx
from assets import HERE, REPO, dump, safe
from provider import delay


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def packed(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


class StopBudget(Exception):
    pass


class Transport:
    def __init__(self, output):
        self.config = read(HERE / 'protocol.json')
        assert self.config['base_url'] == os.environ.pop('STEP_PROCESS_LLM_BASE_URL') == 'https://api.deepseek.com'
        assert self.config['model'] == os.environ.pop('STEP_PROCESS_LLM_MODEL') == 'deepseek-flash'
        self.key = os.environ.pop('STEP_PROCESS_LLM_API_KEY')
        self.output = output
        self.start = time.monotonic()
        self.client = httpx.Client(trust_env=False, follow_redirects=False, verify=True)
        self.attempts = 0
        self.planning = 0
        self.usage = {'input': 0, 'output': 0, 'cache_hit': 0, 'cache_miss': 0}
        self.uncertain = {'input': 0, 'output': 0}

    def remaining(self):
        return self.config['wall_s'] - (time.monotonic() - self.start)

    def clean(self, value):
        # Scope the credential redaction to serialized logs, including arbitrary reply text.
        return json.loads(packed(safe(value)).replace(self.key, '[redacted]'))

    def catalog(self):
        started = time.monotonic()
        reply = self.client.get(self.config['base_url'] + '/models', timeout=15,
                                headers={'Authorization': 'Bearer ' + self.key})
        data = reply.json().get('data', []) if reply.is_success else []
        fields = ('id', 'name', 'display_name', 'input_modalities', 'output_modalities', 'capabilities')
        result = {'status': reply.status_code, 'wall_s': time.monotonic() - started,
                  'models': [{key: item[key] for key in fields if key in item} for item in data]}
        dump(self.output / 'model_catalog.json', self.clean(result))
        return result

    def chat(self, stage, messages, *, candidate=False, tool_specs=None):
        cfg = self.config
        cap = cfg['candidate_max_tokens'] if candidate else cfg['intermediate_max_tokens']
        planning = stage.startswith(('planning', 'subagent'))
        body = {'model': cfg['model'], 'temperature': cfg['temperature'], 'thinking': cfg['thinking'],
                'stream': False, 'max_tokens': cap, 'messages': messages, 'response_format': {'type': 'json_object'}}
        if tool_specs:
            body.update(tools=tool_specs, tool_choice='auto')
        details = self.clean(deepcopy(body))
        image_count = 0
        # Keep text and immutable image hashes. Base64 payloads are kept only in memory.
        for message in details['messages']:
            if isinstance(message.get('content'), list):
                for item in message['content']:
                    if item['type'] == 'image_url':
                        image_count += 1
                        item['image_url'] = {'sha256_encoded': hashlib.sha256(item['image_url']['url'].encode()).hexdigest()}
        reserve = len(packed(details).encode()) + 4096 * image_count + 1024
        digest = hashlib.sha256(packed(body).encode()).hexdigest()
        for retry in range(3):
            if (self.attempts >= cfg['request_limit'] or self.remaining() < 2 or
                    (planning and self.planning >= cfg['planning_attempt_limit']) or
                    self.usage['input'] + self.uncertain['input'] + reserve > cfg['input_token_limit'] or
                    self.usage['output'] + self.uncertain['output'] + cap > cfg['output_token_limit']):
                raise StopBudget('Admission limit for ' + stage)
            self.attempts += 1
            self.planning += int(planning)
            started = time.monotonic()
            trace = {'stage': stage, 'attempt_in_call': retry + 1, 'request': details, 'body_sha256': digest,
                     'input_admission_reservation': reserve, 'image_blocks': image_count}
            log = self.output / 'http' / f'{self.attempts:03d}.json'
            dump(log, trace)
            try:
                response = self.client.post(cfg['base_url'] + '/chat/completions', json=body,
                    headers={'Authorization': 'Bearer ' + self.key}, timeout=httpx.Timeout(min(115, self.remaining()), connect=10))
                trace['http_status'] = response.status_code
                if response.is_success:
                    result = response.json()
                    trace['response'] = self.clean(result)
                    u = result.get('usage') or {}
                    if u:
                        for key, name in zip(self.usage, ('prompt_tokens', 'completion_tokens', 'prompt_cache_hit_tokens', 'prompt_cache_miss_tokens')):
                            self.usage[key] += u.get(name, 0)
                    else:
                        self.uncertain['input'] += reserve
                        self.uncertain['output'] += cap
                    if result.get('model') != cfg['model']:
                        raise StopBudget('Unexpected response model')
                    return result['choices'][0]
                if response.status_code not in (429, 500, 502, 503, 504) or retry == 2:
                    raise StopBudget('Provider returned HTTP ' + str(response.status_code))
                pause = delay(response.headers, retry)
            except (httpx.TransportError, ValueError) as exc:
                trace['error_type'] = type(exc).__name__
                self.uncertain['input'] += reserve
                self.uncertain['output'] += cap
                if retry == 2:
                    raise StopBudget('Transport retry limit') from exc
                pause = 4 * (2 ** retry)
            finally:
                trace['wall_s'] = time.monotonic() - started
                dump(log, trace)
            trace['retry_after_s'] = pause
            dump(log, trace)
            if pause > min(cfg['retry_pause_limit_s'], self.remaining() - 2):
                raise StopBudget('Provider retry delay exceeds budget')
            time.sleep(pause)
        raise StopBudget('No provider response')
