"""Hard per-provider spend cap for llm_runner.

Every live call first reserves its worst-case cost: the request's byte count as input tokens (a token is at least
one byte of this text) plus max_output_tokens as output. A call that would push spent + reserved past the cap is
not sent. After the call, the reservation is replaced by the cost of the tokens the provider reports. Batch
submissions reserve the same way for every request in the batch, at the batch price.

The ledger lives in out/llm/<key>/spend.json, so the cap holds across reruns. Spend made outside this runner
(the console, other tools) is not seen: keep the cap below the real credit to leave room for it.
"""
import datetime
import json
import threading
from pathlib import Path


class BudgetExceeded(Exception):
    pass


def usage_of(raw):
    return (raw or {}).get('usage') or (raw or {}).get('usageMetadata') or {}


def tokens(provider, usage):
    """(input, output) tokens as billed. Thinking and reasoning tokens bill as output."""
    u = usage or {}
    if provider == 'anthropic':
        # Cache reads bill lower than this; counting them at full price errs on the safe side.
        inp = sum(u.get(k) or 0 for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens'))
        return inp, u.get('output_tokens') or 0
    if provider == 'openai':
        return u.get('input_tokens') or 0, u.get('output_tokens') or 0
    if provider == 'gemini':
        return (u.get('promptTokenCount') or 0) + (u.get('toolUsePromptTokenCount') or 0), \
            (u.get('candidatesTokenCount') or 0) + (u.get('thoughtsTokenCount') or 0)
    raise ValueError('Unknown provider')


class Ledger:
    def __init__(self, folder, llm, cap_usd, max_output_tokens):
        self.path = Path(folder) / 'spend.json'
        self.llm, self.cap, self.max_out = llm, float(cap_usd), max_output_tokens
        prices = llm.get('price_per_mtok')
        if not prices or 'input' not in prices or 'output' not in prices:
            raise ValueError('models.json needs price_per_mtok {input, output} for ' + llm['model'])
        self.lock = threading.Lock()
        state = json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else {}
        self.spent = float(state.get('spent_usd', 0.0))
        self.calls = int(state.get('billed_calls', 0))
        self.reserved = 0.0

    def rate(self, batch):
        factor = float(self.llm.get('batch_discount', 0.5)) if batch else 1.0
        p = self.llm['price_per_mtok']
        return p['input'] * factor / 1e6, p['output'] * factor / 1e6

    def cost(self, raw, batch=False):
        inp, out = tokens(self.llm['provider'], usage_of(raw))
        rin, rout = self.rate(batch)
        return inp * rin + out * rout

    def worst_case(self, request_bytes, batch=False):
        rin, rout = self.rate(batch)
        return request_bytes * rin + self.max_out * rout

    def remaining(self):
        with self.lock:
            return self.cap - self.spent - self.reserved

    def reserve(self, amount):
        with self.lock:
            if self.spent + self.reserved + amount > self.cap:
                raise BudgetExceeded('Spend cap of $%.2f reached for %s ($%.4f spent, $%.4f reserved).'
                                     % (self.cap, self.llm['model'], self.spent, self.reserved))
            self.reserved += amount

    def hold(self, amount):
        """Re-registers a reservation made by an earlier process (a batch still pending)."""
        with self.lock:
            self.reserved += amount

    def settle(self, reserved, actual, billed_calls=1):
        with self.lock:
            self.reserved = max(0.0, self.reserved - reserved)
            self.spent += actual
            self.calls += billed_calls
            self._save()

    def _save(self):
        state = {'model': self.llm['model'], 'cap_usd': self.cap, 'spent_usd': round(self.spent, 6),
                 'billed_calls': self.calls, 'price_per_mtok': self.llm['price_per_mtok'],
                 'updated_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(state, indent=2), encoding='utf-8')
        temp.replace(self.path)
