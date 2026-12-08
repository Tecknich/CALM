"""Batch APIs for the three providers (half price, results within 24 hours). Standard library only.

Each provider exposes submit(items) -> batch id, poll(id) -> (state, info) with state in running/done, and
results(info, order) -> {custom_id: ('ok', raw_response) | ('error', message)}. The raw responses have the same shape as
the synchronous API's, so llm_runner.parse() and the response cache work unchanged.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 529}


class BatchError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def http(method, url, headers, body=None, attempts=6):
    """Returns the response bytes. Retries rate limits and server errors; never follows redirects."""
    opener = urllib.request.build_opener(NoRedirect)
    delay = 2.0
    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(url, body, headers=headers, method=method)
        try:
            with opener.open(req, timeout=600) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            status = error.code
            detail = error.read(2000).decode('utf-8', 'replace')
            error.close()
            if status not in RETRY_STATUS or attempt == attempts:
                raise BatchError('HTTP %d from provider: %s' % (status, detail[:500])) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == attempts:
                raise BatchError('Network failure.') from None
        time.sleep(delay)
        delay *= 2
    raise BatchError('Retries exhausted.')


def _json(data):
    return json.loads(data.decode('utf-8'))


def _jsonl(data):
    return [json.loads(line) for line in data.decode('utf-8').splitlines() if line.strip()]


class Anthropic:
    base = 'https://api.anthropic.com/v1/messages/batches'
    max_items, max_bytes = 20000, 100_000_000

    def __init__(self, llm, headers, api=http):
        self.llm, self.headers, self.api = llm, headers, api

    def submit(self, items):
        body = json.dumps({'requests': [{'custom_id': cid, 'params': req} for cid, req in items]}, ensure_ascii=False)
        return _json(self.api('POST', self.base, self.headers, body.encode('utf-8')))['id']

    def poll(self, batch_id):
        info = _json(self.api('GET', self.base + '/' + batch_id, self.headers))
        return ('done' if info.get('processing_status') == 'ended' else 'running'), info

    def results(self, info, order=()):
        out = {}
        if not info.get('results_url'):
            return out
        for line in _jsonl(self.api('GET', info['results_url'], self.headers)):
            result = line.get('result') or {}
            if result.get('type') == 'succeeded':
                out[line['custom_id']] = ('ok', result.get('message'))
            else:
                err = (result.get('error') or {}).get('error') or result.get('error') or {}
                out[line['custom_id']] = ('error', 'Batch item ' + str(result.get('type')) + ': ' + str(err.get('message', ''))[:300])
        return out


class OpenAI:
    base = 'https://api.openai.com/v1'
    max_items, max_bytes = 20000, 100_000_000
    terminal = {'completed', 'failed', 'expired', 'cancelled'}

    def __init__(self, llm, headers, api=http):
        self.llm, self.api = llm, api
        self.auth = {k: v for k, v in headers.items() if k.lower() == 'authorization'}

    def submit(self, items):
        lines = ''.join(json.dumps({'custom_id': cid, 'method': 'POST', 'url': '/v1/responses', 'body': req},
                                   ensure_ascii=False) + '\n' for cid, req in items).encode('utf-8')
        boundary = 'calm' + uuid.uuid4().hex
        body = (('--%s\r\nContent-Disposition: form-data; name="purpose"\r\n\r\nbatch\r\n'
                 '--%s\r\nContent-Disposition: form-data; name="file"; filename="calm.jsonl"\r\n'
                 'Content-Type: application/jsonl\r\n\r\n') % (boundary, boundary)).encode('utf-8') \
            + lines + ('\r\n--%s--\r\n' % boundary).encode('utf-8')
        headers = dict(self.auth, **{'Content-Type': 'multipart/form-data; boundary=' + boundary})
        file_id = _json(self.api('POST', self.base + '/files', headers, body))['id']
        create = json.dumps({'input_file_id': file_id, 'endpoint': '/v1/responses', 'completion_window': '24h'})
        headers = dict(self.auth, **{'Content-Type': 'application/json'})
        return _json(self.api('POST', self.base + '/batches', headers, create.encode('utf-8')))['id']

    def poll(self, batch_id):
        info = _json(self.api('GET', self.base + '/batches/' + batch_id, self.auth))
        return ('done' if info.get('status') in self.terminal else 'running'), info

    def results(self, info, order=()):
        out = {}
        for field in ('output_file_id', 'error_file_id'):
            if not info.get(field):
                continue
            for line in _jsonl(self.api('GET', self.base + '/files/' + info[field] + '/content', self.auth)):
                response = line.get('response') or {}
                if response.get('status_code') == 200 and not line.get('error'):
                    out[line['custom_id']] = ('ok', response.get('body'))
                else:
                    err = line.get('error') or (response.get('body') or {}).get('error') or {}
                    out[line['custom_id']] = ('error', 'Batch item HTTP ' + str(response.get('status_code')) + ': '
                                              + str(err.get('message', ''))[:300])
        return out


class Gemini:
    base = 'https://generativelanguage.googleapis.com'
    max_items, max_bytes = 5000, 15_000_000   # inline requests must stay under 20 MB

    def __init__(self, llm, headers, api=http):
        self.llm, self.headers, self.api = llm, headers, api

    def submit(self, items):
        model = urllib.parse.quote(self.llm['model'], safe='')
        body = {'batch': {'display_name': 'calm-' + uuid.uuid4().hex[:12], 'input_config': {'requests': {
            'requests': [{'request': req, 'metadata': {'key': cid}} for cid, req in items]}}}}
        url = self.base + '/v1beta/models/' + model + ':batchGenerateContent'
        info = _json(self.api('POST', url, self.headers, json.dumps(body, ensure_ascii=False).encode('utf-8')))
        return info['name']

    def poll(self, batch_id):
        info = _json(self.api('GET', self.base + '/v1beta/' + batch_id, self.headers))
        return ('done' if info.get('done') else 'running'), info

    @staticmethod
    def _output(info):
        for holder in (info.get('response'), (info.get('metadata') or {}).get('output'), info.get('output')):
            if isinstance(holder, dict) and (holder.get('inlinedResponses') or holder.get('responsesFile')):
                return holder
        return {}

    def results(self, info, order=()):
        if info.get('error'):
            raise BatchError('Gemini batch failed: ' + str(info['error'].get('message', ''))[:300])
        holder = self._output(info)
        if holder.get('responsesFile'):
            url = self.base + '/download/v1beta/' + holder['responsesFile'] + ':download?alt=media'
            entries = _jsonl(self.api('GET', url, self.headers))
        else:
            inl = holder.get('inlinedResponses') or {}
            entries = inl.get('inlinedResponses', []) if isinstance(inl, dict) else inl
        out = {}
        for index, entry in enumerate(entries):
            key = (entry.get('metadata') or {}).get('key') or entry.get('key')
            if not key and len(entries) == len(order):
                key = order[index]   # results come back in request order
            if not key:
                continue
            if entry.get('response') is not None:
                out[key] = ('ok', entry['response'])
            else:
                out[key] = ('error', 'Batch item error: ' + str((entry.get('error') or {}).get('message', ''))[:300])
        return out


PROVIDERS = {'anthropic': Anthropic, 'openai': OpenAI, 'gemini': Gemini}


def client(llm, headers, api=http):
    return PROVIDERS[llm['provider']](llm, headers, api)
