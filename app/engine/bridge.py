import sys
sys.dont_write_bytecode = True
import json, os, secrets, hashlib, datetime, threading, base64, re
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
CONFIG = json.loads((ROOT/'engine.json').read_text())
CONFIG['prototype'] = str(ROOT / CONFIG['prototype'])
DATA = Path(os.environ.get('CALM_DATA',str(Path(os.environ.get('LOCALAPPDATA',str(ROOT)))/'CALM'/'data')))
if os.name != "nt": os.umask(0o077)
DATA.mkdir(parents=True, exist_ok=True)
if os.name != "nt": DATA.chmod(0o700)
PORT = int(os.environ.get('CALM_PORT','8876'))
# Provider keys: environment, then the OS credential store, then session-only memory (keystore.py). Keys stay in
# keystore's memory, not os.environ, so child processes do not inherit them.
import keystore
keystore.configure(DATA)
sys.path.insert(0, CONFIG['prototype'])
from prototype_core import normalize, features, advisory, hybrid, digest
from phase2 import predict
from live_triage import payload, run, redact
MODEL = json.loads((Path(CONFIG['prototype'])/'data/model.json').read_text())
from providers import capabilities, analyze as provider_analyze, ProviderError, connection_test
from budgets import BudgetStore, BudgetLimitError
from guidance import next_evidence
from outbound import prepare,receipt
import user_analyzer as UA
import calm_score
import calm_llm
# One constrained tree per LLM (app/engine/calm_trees). The local classifier above (prototype/data/model.json) is
# separate and unchanged, so the no-LLM fallback can be swapped on its own.
TREES=calm_score.load()
# No-LLM classifier for /classify and the classifier half of /hybrid: the frozen 528-row model (app/engine/calm_fallback)
# by default; "no_llm_model": "prototype" in engine.json goes back to prototype/data/model.json.
import calm_fallback
FALLBACK=calm_fallback.load() if CONFIG.get('no_llm_model','calm_fallback')=='calm_fallback' else None
def local_classify(f):
    return calm_fallback.classify(FALLBACK,f) if FALLBACK else predict(MODEL,features(f))
def local_classifier_sha256():
    return FALLBACK['sha256']['model.json'] if FALLBACK else digest(MODEL)
BUDGETS=BudgetStore(DATA/'batch-budgets')
PROVIDERS=('Anthropic','OpenAI','Gemini')
DEFAULT_PROVIDER = os.environ.get('CALM_PROVIDER','Anthropic')
if DEFAULT_PROVIDER not in PROVIDERS: DEFAULT_PROVIDER='Anthropic'
TOKEN_PATH = DATA/'bridge.token'
if not TOKEN_PATH.exists(): TOKEN_PATH.write_text(secrets.token_hex(32))
if os.name != 'nt': TOKEN_PATH.chmod(0o600)
TOKEN = TOKEN_PATH.read_text().strip()
if not re.fullmatch(r'[0-9a-f]{64}',TOKEN):raise RuntimeError('Invalid bridge token file; repair local installation before starting the engine')
LOG = DATA/'logs'; LOG.mkdir(exist_ok=True)
LOCK = threading.Lock()

def caps():
    return UA.apply_capabilities(CONFIG,capabilities(CONFIG))

def trained(provider,model):
    """The CALM tree for this provider/model, if verdicts will be made the way its training verdicts were."""
    if provider=='Anthropic' and UA.enabled(CONFIG):return None  # John's analyzer uses its own prompt
    tree=calm_score.for_model(TREES,model)
    if tree is None or {'anthropic':'Anthropic','openai':'OpenAI','gemini':'Gemini'}[tree['provider']]!=provider:return None
    if tree['training'].get('system_prompt_sha256')!=calm_llm.prompt_sha256():return None
    return tree

def trained_prepare(tree,f,policy):
    try:return calm_llm.prepare(tree,f,policy)
    except calm_llm.LLMError as e:raise ProviderError(str(e)) from None

def trees_health():
    return {'default':calm_score.DEFAULT_LLM if calm_score.DEFAULT_LLM in TREES else None,'trees':[calm_score.describe(t) for t in TREES.values()]}

def log(entry):
    entry['timestamp_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with LOCK, (LOG/'decisions.jsonl').open('a', encoding='utf-8') as out:
        out.write(json.dumps(entry, ensure_ascii=False)+'\n')

def finding(d):
    assert d.get('contract') == 'calm-zap/1'
    f = normalize([d['alert']], d.get('messages', []))[0]
    # The original normalizer retains all directly referenced messages, never synthesizes controls.
    f['session_id'] = d.get('session_id')
    f['integration_flags'] = d.get('provenance', {})
    if f['integration_flags'].get('chain_complete') is not True:
        f['issues'].append('multi_exchange_chain_not_verified')
    if f.get('trigger'):
        f['issues'].append('direct_trigger_linked')
    if f['raw_alert'].get('sourceMessageId'):
        f['issues'].append('source_reference_is_not_comparison_control')
    if f.get('trigger') and 'location:' in f['trigger'].get('responseHeader','').lower():
        f['issues'].append('redirect_chain_incomplete'); f['quality']='insufficient'
    if f.get('trigger') and 'invalid path' in f['trigger'].get('responseBody','').lower() and 'cookie' in f['trigger'].get('responseBody','').lower():
        f['issues'].append('possibly_unrelated_cookie_error'); f['quality']='insufficient'
    return f

def execute(path, d):
    if path == '/health':
        available=caps()
        return {'contract':'calm-zap/1','claude_analyzer':UA.health(CONFIG),'engine':'CALM local engine 0.2.10','credential':available[DEFAULT_PROVIDER]['credential'], 'provider':DEFAULT_PROVIDER, 'model':available[DEFAULT_PROVIDER]['model'], 'providers':available, 'analysis_signature':hashlib.sha256(b''.join(p.relative_to(ROOT).as_posix().encode()+b'\0'+p.read_bytes() for p in sorted(ROOT.rglob('*')) if p.is_file() and (p.suffix=='.py' or p.name in ('engine.json','model.json','prompt.txt','fallback.json') or p.parent.name=='calm_trees'))).hexdigest(), 'classifier':'EXPLORATORY_ENGINEERING_ONLY; uncalibrated','no_llm_classifier':calm_fallback.describe(FALLBACK) if FALLBACK else {'model':'prototype','display_name':'Prototype classifier'},'calm_score':trees_health(),'key_entry':True,'advisory_only':True}
    if not isinstance(d,dict):raise ValueError('Expected JSON object')
    if path=='/provider/test':
        if d.get('confirm_external_call') is not True:raise ValueError('Explicit connection-test consent required')
        provider=d.get('provider');available=caps()
        if provider not in available or d.get('model')!=available[provider]['model']:raise ValueError('Invalid configured provider/model')
        if provider=='Anthropic' and UA.enabled(CONFIG):
            actual=UA.connection_test(CONFIG)
            result={'connected':True,'provider':provider,'configured_model':d['model'],'actual_model':actual,'synthetic_only':True,'provider_attempts':1,'analyzer':'claude_api_test.py'}
        else:result=connection_test(provider,d['model'])
        result['verified_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
        with LOCK,(LOG/'connection-tests.jsonl').open('a',encoding='utf-8') as out:out.write(json.dumps(result)+'\n')
        return result
    if path=='/keys/status':return {'providers':keystore.all_status(),'backend':keystore.backend()}
    if path=='/keys/set':
        try:return {'provider':d.get('provider'),'status':keystore.set_key(d.get('provider'),d.get('key'),d.get('persist'))}
        except keystore.KeyError_ as e:raise KeyRequestError(str(e)) from None
        finally:d.pop('key',None)
    if path=='/keys/forget':
        try:return {'provider':d.get('provider'),'status':keystore.forget(d.get('provider'))}
        except keystore.KeyError_ as e:raise KeyRequestError(str(e)) from None
    if path=='/batch/status':return BUDGETS.status(d.get('batch_id'))
    if path=='/batch/start':
        return BUDGETS.start(d.get('max_calls'),d.get('provider'),d.get('mode'))
    if not isinstance(d,dict):raise ValueError('Expected JSON object')
    if path not in ('/preview','/normalize','/review','/classify','/analyze','/hybrid'):raise ValueError('Unsupported endpoint')
    f = finding(d)
    if path=='/preview':
        provider=d.get('provider',DEFAULT_PROVIDER);available=caps()
        if provider not in available or d.get('model')!=available[provider]['model'] or d.get('analysis_route') not in ('/analyze','/hybrid'):raise ValueError('Invalid preview selection')
        if provider=='Anthropic' and UA.enabled(CONFIG):
            # John's analyzer judges from alert data (and may verify live), so the HTTP-exchange evidence gate does not apply.
            body,request_hash,modified,target=UA.preview(CONFIG,f,d.get('outbound_policy'))
            if body.get('model')!=d['model']:raise ValueError('Analyzer model changed; refresh CALM')
            fetch=any(str(t.get('type','')).startswith('web_fetch') for t in body.get('tools',[]))
            return {'will_send':True,'provider':provider,'model':d['model'],'destination':'https://api.anthropic.com/v1/messages via CALM/claude_api_test.py'+(' (Claude may fetch pages from '+target+')' if fetch else ' (no live fetch: target is not a public host)'),'request':body,'request_sha256':request_hash,'input_modified':modified,'preview_receipt':receipt(TOKEN,d,d['analysis_route'],request_hash),'advisory_only':True}
        tree=trained(provider,d['model'])
        if tree:
            # Built exactly like the tree's training requests (pipeline/llm_runner.py), so the CALM score applies.
            if not (f.get('trigger') or {}).get('requestHeader'):return {'will_send':False,'reason':'No captured request for this alert: no provider request','advisory_only':True}
            body,request_hash,modified=trained_prepare(tree,f,d.get('outbound_policy'))
            return {'will_send':True,'provider':provider,'model':d['model'],'destination':calm_llm.destination(tree['request']),'request':body,'request_sha256':request_hash,'input_modified':modified,'preview_receipt':receipt(TOKEN,d,d['analysis_route'],request_hash),'calm_tree':calm_score.describe(tree),'advisory_only':True}
        if f['quality']!='reference_consistent':return {'will_send':False,'reason':'Evidence gate: no provider request','advisory_only':True}
        body,request_hash,modified=prepare(f,provider,d['model'],d.get('outbound_policy'))
        return {'will_send':True,'provider':provider,'model':d['model'],'destination':'https://api.anthropic.com/v1/messages' if provider=='Anthropic' else 'https://api.openai.com/v1/chat/completions','request':body,'request_sha256':request_hash,'input_modified':modified,'preview_receipt':receipt(TOKEN,d,d['analysis_route'],request_hash),'advisory_only':True}
    if path == '/normalize':
        return {'normalized':f,'evidence_hash':digest(f),'advisory_only':True,'evidence_guidance':next_evidence(f)}
    common={'evidence_guidance':next_evidence(f),'contract':'calm-zap/1','source_alert_id':f['finding_id'],'source_message_id':f['trigger_id'],'session_id':f['session_id'],'evidence_hash':digest(f),'issues':f['issues'],'quality':f['quality'],'advisory_only':True,'source_hashes':f['hashes'],'provenance':f['integration_flags'],'source_reference_id':f['raw_alert'].get('sourceMessageId'),'engine_version':'calm-zap-bridge/0.2.10','prompt_sha256':hashlib.sha256((Path(CONFIG['prototype'])/'prompt.txt').read_bytes()).hexdigest()}
    if path == '/review':
        assert d.get('decision') in ['retain_for_review','needs_evidence','reviewed_advisory']
        result={**common,'decision':d['decision'],'note':redact(str(d.get('note','')))[:2000],'changes_ground_truth':False,'suppression':False}
        log(result); return result
    assert path in ['/analyze','/classify','/hybrid'], 'Unsupported endpoint'
    provider=d.get('provider',DEFAULT_PROVIDER)
    available=caps()
    assert provider in available, 'Unsupported provider'
    model=d.get('model') or available[provider]['model']
    assert model==available[provider]['model'], 'Use the configured model shown in health for the selected provider'
    p1=None;tree=trained(provider,model) if path in ['/analyze','/hybrid'] else None
    # With a CALM tree, /hybrid is already LLM + ZAP features in one model, so its verdict follows the CALM score and no
    # second classifier votes. Without one (untrained model, John's analyzer), the original agreement rule applies.
    p2=local_classify(f) if path=='/classify' or (path=='/hybrid' and tree is None) else None
    if tree:
        if not (f.get('trigger') or {}).get('requestHeader'): p1=advisory(f,None)
        else:
            outbound,request_hash,modified=trained_prepare(tree,f,d.get('outbound_policy'))
            if d.get('analysis_route')!=path or not isinstance(d.get('preview_receipt'),str) or not secrets.compare_digest(d['preview_receipt'],receipt(TOKEN,d,path,request_hash)):raise ValueError('Preview approval required for this exact evidence and selection')
            common.update({'outbound_request_sha256':request_hash,'outbound_input_modified':modified})
            reservation=BUDGETS.reserve(d['batch_id'],provider,path[1:]) if d.get('batch_id') else None
            try:prediction,actual_model=calm_llm.analyze(tree,outbound)
            except calm_llm.LLMError as e:raise ProviderError(str(e)) from None
            p1={'verdict':prediction['verdict'],'source':'live_llm_advisory','confidence':prediction['confidence'],'explanation':prediction['explanation'],'evidence':prediction['evidence'],'actual_model':actual_model or model,'request_style':'calm_training'}
    elif path in ['/analyze','/hybrid']:
        # Reuse the fixed prompt/schema and input budget; no research runner/ledger is executed.
        if provider=='Anthropic' and UA.enabled(CONFIG):
            outbound,request_hash,modified,_=UA.preview(CONFIG,f,d.get('outbound_policy'))
            if d.get('analysis_route')!=path or not isinstance(d.get('preview_receipt'),str) or not secrets.compare_digest(d['preview_receipt'],receipt(TOKEN,d,path,request_hash)):raise ValueError('Preview approval required for this exact evidence and selection')
            common.update({'outbound_request_sha256':request_hash,'outbound_input_modified':modified})
            reservation=BUDGETS.reserve(d['batch_id'],provider,path[1:]) if d.get('batch_id') else None
            prediction,meta=UA.analyze(CONFIG,f,d.get('outbound_policy'),request_hash)
            p1={'verdict':prediction['verdict'],'source':'claude_api_test','confidence':prediction['confidence'],'explanation':prediction['explanation'],'evidence':prediction['evidence'],'next_action':prediction['next'],'actual_model':meta['actual_model'],'analyzer':meta}
        elif f['quality'] != 'reference_consistent': p1=advisory(f,None)
        else:
            outbound,request_hash,modified=prepare(f,provider,model,d.get('outbound_policy'))
            if d.get('analysis_route')!=path or not isinstance(d.get('preview_receipt'),str) or not secrets.compare_digest(d['preview_receipt'],receipt(TOKEN,d,path,request_hash)):raise ValueError('Preview approval required for this exact evidence and selection')
            common.update({'outbound_request_sha256':request_hash,'outbound_input_modified':modified})
            reservation=BUDGETS.reserve(d['batch_id'],provider,path[1:]) if d.get('batch_id') else None
            prediction,actual_model=provider_analyze(f,provider,model,request=outbound)
            p1=advisory(f,prediction); p1['source']='live_llm_advisory'; p1['actual_model']=actual_model
    if path=='/classify':
        result={**p2,'confidence':None,'explanation':('No-LLM fallback (frozen 528-row model): low/medium/high band of its score. ' if FALLBACK else '')+'Exploratory classifier score; not a calibrated confidence or independently validated result.','evidence':[], 'recommended_next_action':'Review exact evidence and obtain missing comparison controls.'}
        if f['quality']!='reference_consistent': result['verdict']='UNCERTAIN'; result['explanation']='Evidence gate: '+result['explanation']
    elif path=='/analyze': result={**p1,'recommended_next_action':p1.get('next_action') or 'Human review required; retain alert and resolve evidence warnings.'}
    else:
        verdict=hybrid(p1['verdict'],p2['verdict'],f['quality']) if p2 else 'UNCERTAIN'  # with a tree: set from the CALM score below
        result={'verdict':verdict,'confidence':None,'explanation':'Exploratory hybrid requires evidence consistency and agreement. No calibrated hybrid confidence.','evidence':p1.get('evidence',[]),'phase1':p1,'phase2':p2,'recommended_next_action':'Retain alert for human review.'}
    result={'confidence':None,'evidence':[],**common,**result,'mode':path[1:],'provider':provider if p1 else None,'model':model if p1 else None,'classifier_sha256':local_classifier_sha256() if p2 else None}
    if p1 is not None:
        answered=p1.get('source') in ('live_llm_advisory','claude_api_test')
        if common.get('outbound_input_modified'):
            result['calm_score']={'status':'not_comparable','reason':'Evidence fields were omitted from the request, so the tree does not apply.'}
        else:
            result['calm_score']=calm_score.score(TREES,f,p1 if answered else None,p1.get('actual_model') or model,same_prompt=tree is not None)
    if path=='/hybrid' and tree is not None:
        sc=result.get('calm_score') or {}
        scored=sc.get('status')=='scored'
        result['verdict']=calm_fallback.VERDICT[sc['band']] if scored else 'UNCERTAIN'
        result['explanation']=('Hybrid verdict follows the CALM score of the %s tree (LLM verdict plus ZAP evidence features): %s.'%(sc.get('display_name'),sc['band']) if scored else 'No CALM score for this alert ('+str(sc.get('reason') or sc.get('status'))+'); retain for review.')
    if common.get('outbound_input_modified'):
        result['verdict']='UNCERTAIN';result['confidence']=None
        result['explanation']='User omitted outbound evidence fields; retain for review. '+result.get('explanation','')
    log(result); return result

class KeyRequestError(Exception):
    """keystore's safe message (never contains the key) for the UI."""

class LocalServer(ThreadingHTTPServer):
    # One thread per request, so the add-on's parallel batch requests (Parallel requests, 1 to 16) run at once.
    daemon_threads=True
    def get_request(self):
        connection,address=super().get_request();connection.settimeout(10);return connection,address

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send(self,status,data):
        raw=json.dumps(data,ensure_ascii=False).encode(); self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(raw)
    def authorized(self):
        supplied=self.headers.get_all('X-CALM-Token',[])
        return (self.headers.get_all('Host',[])==[f'127.0.0.1:{PORT}'] and not self.headers.get_all('Origin',[]) and len(supplied)==1 and bool(re.fullmatch(r'[0-9a-f]{64}',supplied[0])) and secrets.compare_digest(supplied[0],TOKEN))
    def do_GET(self):
        if not self.authorized():return self.send(403,{'error':'Local bridge authentication required; use CALM settings token file.'})
        if self.path!='/health':return self.send(404,{'error':'Unknown endpoint'})
        return self.send(200,execute('/health',{}))
    def do_POST(self):
        if not self.authorized():return self.send(403,{'error':'Local bridge authentication required'})
        try:
            lengths=self.headers.get_all('Content-Length',[])
            if self.headers.get_all('Transfer-Encoding',[]) or len(lengths)!=1 or not re.fullmatch(r'[0-9]+',lengths[0]):raise ValueError('Invalid framing')
            length=int(lengths[0])
            if not 0<length<=4_000_000:raise ValueError('Invalid body size')
            raw=self.rfile.read(length)
            if len(raw)!=length:raise ValueError('Incomplete body')
            d=json.loads(raw)
            if not isinstance(d,dict):raise ValueError('Expected object')
            result=execute(self.path,d); return self.send(200,result)
        except KeyRequestError as e:
            return self.send(400,{'error':str(e),'error_code':'KEY_REQUEST'})
        except BudgetLimitError as e:
            return self.send(429,{'error':str(e),'error_code':'BUDGET_LIMIT'})
        except ProviderError as e:
            return self.send(503,{'error':str(e)})
        except ValueError as e:
            if str(e)=='Unsupported endpoint':return self.send(404,{'error':'Unknown endpoint'})
            return self.send(400,{'error':'Invalid contract or provider output; no decision recorded'})
        except (AssertionError,KeyError) as e:
            return self.send(400,{'error':str(e)[:180] if isinstance(e,AssertionError) else 'Invalid contract or provider output; no decision recorded'})
        except Exception:
            return self.send(503,{'error':'Engine/provider unavailable. Check protected credential, network and configured model; no retry was performed.'})
if __name__=='__main__':
    (DATA/'runtime.pid').write_text(str(os.getpid()))
    print('CALM local engine; advisory only',flush=True)
    LocalServer(('127.0.0.1',PORT),Handler).serve_forever()

