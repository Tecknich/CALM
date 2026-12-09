"""Provider adaptation outside frozen inference code. Standard library only."""
import json, math, os, re, urllib.request, urllib.error
from live_triage import payload

class ProviderError(Exception):
    """Safe UI-facing error. Never include provider bodies, evidence or credentials."""

def missing_key(provider):
    if os.name=='nt':return 'missing: configure '+provider+' in CALM Setup, then restart ZAP'
    return 'missing: restart with launch.py --provider '+provider+' --ask-key'

def safe_payload(finding):
    # The Java adapter also retains raw-byte/base64 evidence for local provenance.
    # Those encoded duplicates bypass text redaction and must not be sent to a provider.
    copy=dict(finding)
    if isinstance(copy.get('trigger'),dict):
        copy['trigger']={k:v for k,v in copy['trigger'].items() if k in ('id','requestHeader','requestBody','responseHeader','responseBody')}
    return payload(copy)

def capabilities(config):
    return {
        'OpenAI': {'model':config['model'], 'credential':'available (process memory)' if os.environ.get('OPENAI_API_KEY','').strip() else missing_key('OpenAI')},
        'Anthropic': {'model':config['anthropic_model'], 'credential':'available (process memory)' if os.environ.get('ANTHROPIC_API_KEY','').strip() else missing_key('Anthropic')},
        'Gemini': {'model':config['gemini_model'], 'credential':'available (process memory)' if os.environ.get('GEMINI_API_KEY','').strip() else missing_key('Gemini')},
    }

def validate_prediction(value):
    if not isinstance(value,dict) or set(value)!={'verdict','confidence','explanation','evidence'}: raise ProviderError('Invalid provider result; no decision recorded.')
    if value['verdict'] not in ('TRUE_POSITIVE','FALSE_POSITIVE','UNCERTAIN'): raise ProviderError('Invalid provider verdict; no decision recorded.')
    c=value['confidence']
    if type(c) not in (int,float) or not math.isfinite(c) or not 0<=c<=1: raise ProviderError('Invalid provider confidence; no decision recorded.')
    if not isinstance(value['explanation'],str) or not isinstance(value['evidence'],list) or not all(isinstance(e,str) for e in value['evidence']): raise ProviderError('Invalid provider evidence; no decision recorded.')
    return value

def claude_request(finding,model):
    # Reuse the existing evidence allowlist, redaction, prompt and schema verbatim.
    original=safe_payload(finding)
    body={'model':model,'max_tokens':700,'stream':False,
          'system':original['messages'][0]['content'],
          'messages':[original['messages'][1]],
          'output_config':{'format':{'type':'json_schema','schema':original['response_format']['json_schema']['schema']}}}
    if len(json.dumps(body,ensure_ascii=False).encode('utf-8'))>40000: raise ProviderError('Claude request exceeds 40 KB; evidence was not truncated.')
    return body

def parse_claude(raw):
    if not isinstance(raw,dict) or raw.get('stop_reason')!='end_turn': raise ProviderError('Claude refused, stopped early or reached its output limit; no decision recorded. No retry was performed.')
    content=raw.get('content')
    if not isinstance(content,list) or not content: raise ProviderError('Claude returned no result; no decision recorded.')
    if any(not isinstance(b,dict) or b.get('type')!='text' or not isinstance(b.get('text'),str) for b in content): raise ProviderError('Unexpected Claude content; no decision recorded.')
    try: value=json.loads(''.join(b['text'] for b in content))
    except (ValueError,TypeError): raise ProviderError('Invalid Claude JSON; no decision recorded.') from None
    return validate_prediction(value)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def openai_transport(request):
    """Bounded live transport outside the preserved research runner; never redirect/retry."""
    key=os.environ.get('OPENAI_API_KEY','').strip()
    if not key:raise ProviderError('OpenAI key '+missing_key('OpenAI')+'.')
    req=urllib.request.Request('https://api.openai.com/v1/chat/completions',json.dumps(request,ensure_ascii=False).encode('utf-8'),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=60) as response:
            data=response.read(1_000_001)
        if len(data)>1_000_000:raise ProviderError('OpenAI response exceeds size limit; no decision recorded.')
        return json.loads(data)
    except urllib.error.HTTPError as error:
        error.close()
        raise ProviderError('OpenAI API request failed; no decision recorded. No retry was performed.') from None
    except ProviderError:raise
    except Exception:raise ProviderError('OpenAI network/TLS/response failure; no decision recorded. No retry was performed.') from None


def claude_transport(request):
    key=os.environ.get('ANTHROPIC_API_KEY','').strip()
    if not key: raise ProviderError('Claude key '+missing_key('Anthropic')+'.')
    headers={'Authorization':'Bearer '+key,'anthropic-version':'2026-10-21','Content-Type':'application/json'}
    workspace=os.environ.get('ANTHROPIC_WORKSPACE_ID','').strip()
    if workspace:
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,200}',workspace): raise ProviderError('Invalid Anthropic workspace ID.')
        headers['anthropic-workspace-id']=workspace
    req=urllib.request.Request('https://api.anthropic.com/v1/messages',json.dumps(request,ensure_ascii=False).encode('utf-8'),headers=headers,method='POST')
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=60) as response:
            data=response.read(1_000_001)
        if len(data)>1_000_000: raise ProviderError('Claude response exceeds size limit; no decision recorded.')
        raw=json.loads(data)
    except urllib.error.HTTPError as error:
        messages={401:'Claude rejected the API key.',403:'Claude access denied; check key permissions and workspace.',404:'Claude model unavailable; check the configured model and account access.',429:'Claude rate limit or quota reached.'}
        status=error.code;error.close()
        raise ProviderError(messages.get(status,'Claude API request failed.')+' No decision recorded; no retry was performed.') from None
    except ProviderError: raise
    except Exception: raise ProviderError('Claude network/TLS/response failure; no decision recorded. No retry was performed.') from None
    return raw


def analyze(finding,provider,model,transport=None,request=None):
    if provider=='OpenAI':
        request=request if request is not None else safe_payload(finding);request['model']=model
        try:
            raw=transport(request) if transport else openai_transport(request)
            message=raw['choices'][0]['message']
            if message.get('refusal') or raw['choices'][0].get('finish_reason','stop')!='stop': raise ProviderError('OpenAI refused or stopped early; no decision recorded.')
            prediction=validate_prediction(json.loads(message['content']))
        except ProviderError: raise
        except Exception: raise ProviderError('OpenAI unavailable or returned invalid output; no decision recorded. No retry was performed.') from None
    elif provider=='Anthropic':
        request=request if request is not None else claude_request(finding,model)
        if transport: raw=transport(request)
        else:
            raw=claude_transport(request)
        prediction=parse_claude(raw)
    else: raise ProviderError('Unsupported provider.')
    return prediction,raw.get('model',model)

def connection_test(provider,model,transport=None):
    """Exactly one synthetic request. No finding, report or user note is accepted here."""
    schema={'type':'object','additionalProperties':False,'required':['ok'],'properties':{'ok':{'type':'boolean'}}}
    prompt='Synthetic CALM connection check only. Return the JSON object {"ok":true}.'
    if provider=='OpenAI':
        request={'model':model,'max_completion_tokens':64,'store':False,'messages':[{'role':'user','content':prompt}],'response_format':{'type':'json_schema','json_schema':{'name':'calm_connection','strict':True,'schema':schema}}}
        raw=transport(request) if transport else openai_transport(request)
        try:
            choice=raw['choices'][0]
            if choice.get('finish_reason')!='stop' or choice['message'].get('refusal'):raise ValueError()
            value=json.loads(choice['message']['content'])
        except Exception:raise ProviderError('Connection response was refused, incomplete or invalid. Connection not verified; no retry was performed.') from None
    elif provider=='Anthropic':
        request={'model':model,'max_tokens':64,'stream':False,'messages':[{'role':'user','content':prompt}],'output_config':{'format':{'type':'json_schema','schema':schema}}}
        raw=transport(request) if transport else claude_transport(request)
        try:
            if raw.get('stop_reason')!='end_turn':raise ValueError()
            content=raw['content']
            if not content or any(item.get('type')!='text' for item in content):raise ValueError()
            value=json.loads(''.join(item['text'] for item in content))
        except Exception:raise ProviderError('Connection response was refused, incomplete or invalid. Connection not verified; no retry was performed.') from None
    elif provider=='Gemini':
        import urllib.parse
        key=os.environ.get('GEMINI_API_KEY','').strip()
        if not key:raise ProviderError('Gemini key '+missing_key('Gemini')+'.')
        request={'contents':[{'role':'user','parts':[{'text':prompt}]}],'generationConfig':{'maxOutputTokens':256,'responseMimeType':'application/json','responseJsonSchema':schema}}
        if transport:raw=transport(request)
        else:
            req=urllib.request.Request('https://generativelanguage.googleapis.com/v1beta/models/'+urllib.parse.quote(model,safe='')+':generateContent',json.dumps(request).encode('utf-8'),headers={'x-goog-api-key':key,'Content-Type':'application/json'},method='POST')
            try:
                with urllib.request.build_opener(NoRedirect).open(req,timeout=60) as response:raw=json.loads(response.read(1_000_001))
            except urllib.error.HTTPError as error:
                error.close();raise ProviderError('Gemini API request failed; connection not verified. No retry was performed.') from None
            except Exception:raise ProviderError('Gemini network/TLS/response failure; connection not verified.') from None
        try:
            first=raw['candidates'][0]
            if first.get('finishReason')!='STOP':raise ValueError()
            value=json.loads(''.join(p.get('text','') for p in first['content']['parts'] if not p.get('thought')))
        except Exception:raise ProviderError('Connection response was refused, incomplete or invalid. Connection not verified; no retry was performed.') from None
        raw={'model':raw.get('modelVersion',model)}
    else:raise ProviderError('Unsupported provider.')
    if value!={'ok':True} or type(value.get('ok')) is not bool:raise ProviderError('Connection response did not match the synthetic check. Connection not verified.')
    actual=raw.get('model',model)
    if not isinstance(actual,str) or len(actual)>200:raise ProviderError('Invalid connection model metadata.')
    return {'connected':True,'provider':provider,'configured_model':model,'actual_model':actual,'synthetic_only':True,'provider_attempts':1}
