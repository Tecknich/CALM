"""CALM: local advisory companion. No suppression or scanner mutation APIs."""
import json,re,hashlib,html,urllib.parse
from pathlib import Path
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()
def decode(x):return html.unescape(urllib.parse.unquote_plus(str(x)))
def normalize(alerts,messages):
 ids=[str(a.get('id','')) for a in alerts]
 if any(not k for k in ids) or len(set(ids))!=len(ids):raise ValueError('Missing or duplicate finding IDs')
 index={}
 for m in messages:
  k=str(m['id'])
  if k in index and index[k]!=m:raise ValueError('Conflicting duplicate message ID '+k)
  index[k]=m
 findings=[]
 for a in alerts:
  mid=str(a.get('messageId',''));m=index.get(mid);issues=[]
  req=(m or {}).get('requestHeader','')+'\n'+(m or {}).get('requestBody','');resp=(m or {}).get('responseHeader','')+'\n'+(m or {}).get('responseBody','')
  first=req.splitlines()[0] if req else '';parts=first.split();target=parts[1] if len(parts)>1 else ''
  if m is None:issues.append('missing_trigger')
  if m and a.get('method') and (not parts or parts[0]!=a['method']):issues.append('method_mismatch')
  if m and urllib.parse.urlsplit(target).path!=urllib.parse.urlsplit(a.get('url','')).path:issues.append('path_mismatch')
  if m and a.get('attack') and decode(a['attack']) not in decode(req):issues.append('attack_mismatch')
  if m and a.get('evidence') and decode(a['evidence']) not in decode(resp):issues.append('evidence_mismatch')
  comparative=bool(re.search(r'boolean|time.based|timing|more data|less data',a.get('alert','')+' '+a.get('other',''),re.I))
  if comparative:issues.append('comparison_controls_missing')
  status='insufficient' if not m else 'suspicious' if any(x.endswith('mismatch') for x in issues) else 'insufficient' if comparative else 'reference_consistent'
  findings.append({'finding_id':str(a.get('id','')),'scanner':'ZAP','rule':str(a.get('pluginId','')),'cwe':str(a.get('cweid','')),'title':a.get('alert',''),'url':a.get('url',''),'method':a.get('method',''),'parameter':a.get('param',''),'attack':a.get('attack',''),'evidence':a.get('evidence',''),'trigger_id':mid,'trigger':m,'source_reference':index.get(str(a.get('sourceMessageId',''))),'controls':[],'source_reference_is_control':False,'quality':status,'issues':issues,'full_event_provenance_verified':False,'hashes':{'alert':digest(a),'trigger':digest(m) if m else None},'raw_alert':a})
 return findings
FEATURES=['post','status_5xx','status_4xx','request_body_length','response_body_length','attack_length','evidence_length','attack_in_request','evidence_in_response','attack_in_response','has_sql_error','has_cookie_error','html_mime','trigger_missing']
def features(f):
 m=f.get('trigger') or {};a=f.get('raw_alert') or {};rq=m.get('requestHeader','')+'\n'+m.get('requestBody','');rs=m.get('responseHeader','')+'\n'+m.get('responseBody','');status=m.get('responseHeader','').splitlines();status=status[0] if status else '';attack=f.get('attack','');ev=f.get('evidence','')
 return [int(f.get('method')=='POST'),int(bool(re.search(r'HTTP/\S+ 5\d\d',status))),int(bool(re.search(r'HTTP/\S+ 4\d\d',status))),len(m.get('requestBody','').encode('utf-8')),len(m.get('responseBody','').encode('utf-8')),len(attack),len(ev),int(bool(attack) and decode(attack) in decode(rq)),int(bool(ev) and decode(ev) in decode(rs)),int(bool(attack) and decode(attack) in decode(rs)),int(bool(re.search(r'SQLSyntaxError|SQLException|SQL syntax',rs,re.I))),int('invalid path' in rs.lower() and 'cookie' in rs.lower()),int('text/html' in m.get('responseHeader','').lower()),int(not bool(m))]
def advisory(f,pred):
 if f['quality']!='reference_consistent':return {'verdict':'UNCERTAIN','source':'evidence_gate','explanation':'Resolve evidence association or missing controls before relying on a verdict.','cached_original':pred}
 if pred:return {'verdict':pred['verdict'],'source':'frozen_llm_replay','confidence':pred.get('confidence'),'explanation':pred.get('explanation',''),'evidence':pred.get('evidence',[])}
 return {'verdict':'UNCERTAIN','source':'no_prediction','explanation':'No exact replay match; run the bounded live runner after reviewing its redacted input.'}
def hybrid(p1,p2,quality):
 return p1 if quality=='reference_consistent' and p1==p2 else 'UNCERTAIN'
