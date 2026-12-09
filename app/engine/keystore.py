"""Provider API keys: environment first, then the OS credential store, then this-session-only memory.

Keys are never written to a CALM file in plaintext, never put in a command line, never logged and never returned to
the UI (only the last four characters). Stores, by platform:
  Windows  DPAPI blobs for the current user (provider.dpapi, anthropic.dpapi, gemini.dpapi; same files CALM Setup uses)
  macOS    login Keychain, via /usr/bin/security driven over stdin (security -i), so the key is not in argv
  Linux    Secret Service (GNOME Keyring, KWallet), via secret-tool, which reads the secret from stdin
Standard library only. A process running as the same OS user can still read a key while CALM is using it.
"""
import os, re, shutil, subprocess, sys, threading
from pathlib import Path
import credential_store

PROVIDERS = {'Anthropic': 'ANTHROPIC_API_KEY', 'OpenAI': 'OPENAI_API_KEY', 'Gemini': 'GEMINI_API_KEY'}
DPAPI_FILES = {'OPENAI_API_KEY': 'provider.dpapi', 'ANTHROPIC_API_KEY': 'anthropic.dpapi', 'GEMINI_API_KEY': 'gemini.dpapi'}
SERVICE = 'CALM ZAP add-on'
# Real keys are 30-200 URL-safe characters. Restricting the alphabet also keeps a key from breaking out of the
# quoted argument in the macOS `security -i` command line.
KEY_PATTERN = re.compile(r'[A-Za-z0-9_\-.]{16,512}')
TIMEOUT = 30

_lock = threading.Lock()
_memory = {}    # variable -> key (keychain-loaded or session-only)
_origin = {}    # variable -> 'keychain' | 'session'
_checked = set()  # variables already looked up in the OS store this run
DATA = None


class KeyError_(Exception):
    """Safe UI-facing error. Never contains a key."""


def configure(data_dir):
    global DATA
    DATA = Path(data_dir)


def backend():
    """Name of the OS credential store this engine can use, or None."""
    if os.name == 'nt':
        return 'Windows DPAPI'
    if sys.platform == 'darwin':
        return 'macOS Keychain' if Path('/usr/bin/security').exists() else None
    if shutil.which('secret-tool') and os.environ.get('DBUS_SESSION_BUS_ADDRESS', '').strip():
        return 'Secret Service keyring'
    return None


def _env():
    # Child processes get only what they need to reach the keyring: never the provider keys in os.environ.
    keep = ('PATH', 'HOME', 'USER', 'LOGNAME', 'LANG', 'DBUS_SESSION_BUS_ADDRESS', 'XDG_RUNTIME_DIR', 'DISPLAY', 'WAYLAND_DISPLAY')
    return {k: os.environ[k] for k in keep if os.environ.get(k)}


def _run(args, stdin=None):
    try:
        done = subprocess.run(args, input=stdin, capture_output=True, timeout=TIMEOUT, env=_env())
    except subprocess.TimeoutExpired:
        raise KeyError_('The OS keyring did not answer (is it locked?). Nothing was changed.') from None
    except OSError:
        raise KeyError_('The OS keyring tool could not start.') from None
    return done.returncode, done.stdout


def _os_load(var):
    kind = backend()
    if kind == 'Windows DPAPI':
        return credential_store.load_credential(DATA / DPAPI_FILES[var]) if DATA else None
    if kind == 'macOS Keychain':
        code, out = _run(['/usr/bin/security', 'find-generic-password', '-s', SERVICE, '-a', var, '-w'])
    elif kind == 'Secret Service keyring':
        code, out = _run(['secret-tool', 'lookup', 'service', SERVICE, 'account', var])
    else:
        return None
    value = out.decode('utf-8', 'replace').strip() if code == 0 else ''
    return value if KEY_PATTERN.fullmatch(value) else None


def _os_save(var, key):
    kind = backend()
    if kind == 'Windows DPAPI':
        try:
            credential_store.save_credential(DATA / DPAPI_FILES[var], key)
        except OSError:
            raise KeyError_('Windows could not protect the key for this user.') from None
        return
    if kind == 'macOS Keychain':
        # `security -i` reads commands from stdin, so the key never appears in a process listing.
        command = 'add-generic-password -U -s "%s" -a "%s" -l "%s" -w "%s"\n' % (SERVICE, var, SERVICE + ' ' + var, key)
        code, _ = _run(['/usr/bin/security', '-i'], command.encode('ascii'))
    elif kind == 'Secret Service keyring':
        code, _ = _run(['secret-tool', 'store', '--label=' + SERVICE + ' ' + var, 'service', SERVICE, 'account', var], key.encode('ascii'))
    else:
        raise KeyError_('No OS keyring is available here. Use "This session only".')
    if code != 0:
        raise KeyError_('The OS keyring refused to store the key (is it locked?). Nothing was saved.')


def _os_delete(var):
    kind = backend()
    if kind == 'Windows DPAPI':
        if DATA:
            credential_store.delete_credential(DATA / DPAPI_FILES[var])
    elif kind == 'macOS Keychain':
        _run(['/usr/bin/security', 'delete-generic-password', '-s', SERVICE, '-a', var])
    elif kind == 'Secret Service keyring':
        _run(['secret-tool', 'clear', 'service', SERVICE, 'account', var])


def _variable(provider):
    if provider not in PROVIDERS:
        raise KeyError_('Unknown provider.')
    return PROVIDERS[provider]


def get(var):
    """The key for an environment variable name, or ''. Environment variables always take precedence."""
    value = os.environ.get(var, '').strip()
    if value:
        return value
    with _lock:
        if var not in _memory and var not in _checked:
            _checked.add(var)
            try:
                found = _os_load(var)
            except KeyError_:
                found = None
            if found:
                _memory[var] = found
                _origin[var] = 'keychain'
        return _memory.get(var, '')


def source(var):
    if os.environ.get(var, '').strip():
        return 'environment'
    return _origin.get(var) if get(var) else None


def status(provider):
    var = _variable(provider)
    key = get(var)
    where = source(var)
    label = {'environment': 'environment variable ' + var, 'keychain': backend() or 'OS keyring',
             'session': 'this session only (not saved)'}.get(where)
    return {'configured': bool(key), 'source': where, 'stored_in': label, 'last4': key[-4:] if key else None,
            'can_save': backend() is not None, 'backend': backend(), 'variable': var,
            'managed_here': where != 'environment'}


def all_status():
    return {p: status(p) for p in PROVIDERS}


def set_key(provider, key, persist):
    var = _variable(provider)
    if not isinstance(key, str) or not isinstance(persist, bool):
        raise KeyError_('Invalid key request.')
    key = key.strip()
    if not KEY_PATTERN.fullmatch(key):
        raise KeyError_('That does not look like an API key (16-512 letters, digits, "-", "_" or ".").')
    if os.environ.get(var, '').strip():
        raise KeyError_(var + ' is set in the environment ZAP was started from, and it takes precedence. Unset it to manage this key here.')
    with _lock:
        if persist:
            _os_save(var, key)
        else:
            # Replacing a saved key with a session-only one: drop the saved copy so it does not come back next run.
            _os_delete(var)
        _memory[var] = key
        _origin[var] = 'keychain' if persist else 'session'
        _checked.add(var)
    return status(provider)


def forget(provider):
    var = _variable(provider)
    if os.environ.get(var, '').strip():
        raise KeyError_(var + ' comes from the environment ZAP was started from; CALM cannot remove it. Unset it and restart ZAP.')
    with _lock:
        _os_delete(var)
        _memory.pop(var, None)
        _origin.pop(var, None)
        _checked.add(var)
    return status(provider)
