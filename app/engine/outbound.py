"""Local-only request preview and field omission; frozen inference code stays unchanged."""
import copy,hashlib,hmac,json
from providers import safe_payload,claude_request,ProviderError
FIELDS=('title','parameter','attack','evidence','trigger.id','trigger.requestHeader','trigger.requestBody','trigger.responseHeader','trigger.responseBody')
def serialized(value):return json.dumps(value,ensure_ascii=False).encode('utf-8')
def prepare(finding,provider,model,policy=None):
    policy={} if policy is None else policy
    if not isinstance(policy,dict) or set(policy)-{'omit'}:raise ValueError('Invalid outbound policy')
    omitted=policy.get('omit',[])
    if not isinstance(omitted,list) or len(omitted)>len(FIELDS) or any(not isinstance(v,str) or v not in FIELDS for v in omitted) or len(set(omitted))!=len(omitted):raise ValueError('Invalid omission fields')
    original=safe_payload(finding)
    data=json.loads(original['messages'][1]['content'])
    before=serialized(data)
    for field in omitted:
        if field.startswith('trigger.'):
            if isinstance(data.get('trigger'),dict):data['trigger'].pop(field.split('.')[1],None)
        else:data.pop(field,None)
    original['messages'][1]['content']=json.dumps(data,ensure_ascii=False)
    original['model']=model
    if provider=='OpenAI':request=original
    elif provider=='Anthropic':
        request=claude_request(finding,model)
        request['messages']=[original['messages'][1]]
    else:raise ValueError('Unsupported provider')
    raw=serialized(request)
    if len(raw)>40000:raise ProviderError('Outbound request exceeds 40 KB; split or omit fields deliberately.')
    return request,hashlib.sha256(raw).hexdigest(),before!=serialized(data)
def receipt(secret,data,route,request_hash):
    # Bind approval to original evidence, selected route/provider/model/policy AND final request.
    bound={k:v for k,v in data.items() if k not in ('preview_receipt','batch_id')}
    raw=json.dumps([route,bound,request_hash],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
    return hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
