"""Offline research features. No target URLs, IDs, labels or source code as predictors."""
import html,math,re
from html.parser import HTMLParser
from urllib.parse import unquote_plus,urlsplit,quote

SCHEMA='calm-http-evidence-research/2'
def decode(s):return html.unescape(unquote_plus(s))
def text(x):
    if x is None:return ''
    if not isinstance(x,str):raise ValueError('Evidence fields must be strings')
    if len(x)>2_000_000:raise ValueError('Evidence field too large')
    return x
class Context(HTMLParser):
    def __init__(self,payload):
        super().__init__(convert_charrefs=False);self.payload=payload;self.values=dict(script=0,event_attribute=0,url_attribute=0,inert_text=0,script_text=0,comment=0,escaped_text=0);self.inert=0;self.script=0
    def handle_starttag(self,tag,attrs):
        if tag in ('textarea','title','noscript','template'):self.inert+=1
        if tag=='script':self.script+=1
        # Structural signals are restricted to tags/attributes containing the payload
        # or its executable expression; HTML structure is evidence, not execution proof.
        raw=self.get_starttag_text() or ''
        related=bool(self.payload and (self.payload in raw or ('alert(' in raw.lower() and 'alert(' in self.payload.lower())))
        if related:
            if tag=='script':self.values['script']=1
            for k,v in attrs:
                if k.startswith('on') and v:self.values['event_attribute']=1
                if k in ('src','href','action','data') and v and ('javascript:' in v.lower() or self.payload in v):self.values['url_attribute']=1
    def handle_endtag(self,tag):
        if tag in ('textarea','title','noscript','template'):self.inert=max(0,self.inert-1)
        if tag=='script':self.script=max(0,self.script-1)
    def handle_data(self,data):
        if self.payload and self.payload in data:
            if self.inert:self.values['inert_text']=1
            if self.script:self.values['script_text']=1
    def handle_comment(self,data):
        if self.payload and self.payload in data:self.values['comment']=1

def extract(f):
    m=f.get('trigger') or {};a=text(f.get('attack'));e=text(f.get('evidence'))
    qh=text(m.get('requestHeader'));qb=text(m.get('requestBody'));rh=text(m.get('responseHeader'));rb=text(m.get('responseBody'))
    first=rh.splitlines()[0] if rh else '';match=re.match(r'^HTTP/\S+\s+(\d{3})(?:\s|$)',first);status=int(match[1]) if match else 0
    hdr={}
    for line in rh.splitlines()[1:]:
        if ':' in line:
            k,v=line.split(':',1);hdr.setdefault(k.strip().lower(),[]).append(v.strip())
    ct=hdr.get('content-type',[]);mime=ct[0].split(';')[0].lower() if len(ct)==1 else ''
    contains=lambda n,h:int(bool(n) and n in h)
    d={
      'post':int(qh.startswith('POST ')), 'status_2xx':int(200<=status<300),'status_3xx':int(300<=status<400),'status_4xx':int(400<=status<500),'status_5xx':int(500<=status<600),
      'html':int(mime in ('text/html','application/xhtml+xml')),'json':int(mime=='application/json' or mime.endswith('+json')),'plain':int(mime=='text/plain'),'mime_unknown':int(not mime),
      'request_body_log':math.log1p(len(qb)),'response_body_log':math.log1p(len(rb)),'payload_log':math.log1p(len(a)),'evidence_log':math.log1p(len(e)),
      'payload_in_request':contains(decode(a),decode(qh+'\n'+qb)),'payload_in_response':contains(a,rb),'decoded_payload_in_response':contains(decode(a),decode(rb)),
      'evidence_in_response':contains(e,rh+'\n'+rb),'payload_html_escaped':int(bool(a) and html.escape(a,quote=True)!=a and html.escape(a,quote=True) in rb),
      'payload_url_escaped':int(bool(a) and quote(a,safe='')!=a and quote(a,safe='').lower() in rb.lower()),
      'sql_error':int(bool(re.search(r'SQLSyntaxError|SQLException|SQL syntax|SQLSTATE\[|ORA-\d{5}|org\.hsql|unterminated quoted string|sqlite3?\.(?:Operational|Programming)Error|mysql_fetch|ODBC SQL|PostgreSQL.*ERROR',rb,re.I))),
      'sql_error_in_payload':int(bool(re.search(r'SQLSyntaxError|SQLException|SQL syntax|SQLSTATE\[|ORA-\d{5}',a,re.I))),
      'unix_identity':int(bool(re.search(r'\buid=\d+\([^\n]+\).*\bgid=\d+',rb))),
      'passwd_record':int(bool(re.search(r'(?m)^root:[^:\n]*:0:0:[^\n]*',rb))),
      'ini_record':int(bool(re.search(r'\[(?:fonts|extensions|boot loader)\]',rb,re.I))),
      'explicit_rejection':int(bool(re.search(r'invalid (?:input|parameter)|not permitted|not allowed|blocked|access denied|forbidden|validation (?:failed|error)|syntax error',rb,re.I))),
      'missing_request':int(not qh),'missing_response':int(not status),'missing_payload':int(not a),
    }
    parser=Context(a)
    if len(rb)<=2_000_000:parser.feed(rb)
    for k,v in parser.values.items():d['html_'+k]=v
    # Locations are compared by parsed authority, never URL substring alone.
    loc=hdr.get('location',[]);dest=loc[0] if len(loc)==1 else ''
    attack_host=urlsplit(a).netloc.lower() if a.startswith(('http://','https://','//')) else ''
    destination_host=urlsplit(dest).netloc.lower()
    d.update(location_present=int(bool(dest)),location_external_payload_authority=int(bool(attack_host) and attack_host==destination_host),location_payload_substring=contains(a,dest))
    return d
