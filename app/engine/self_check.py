"""Local installation check. Never scans targets or contacts a model provider."""
import sys,json,hashlib,ssl
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
def main():
    import bridge
    from prototype_core import normalize,features
    from phase2 import predict
    checks={}
    checks['isolated_python_runtime']=bool(sys.flags.isolated)
    checks['tls_certificate_validation']=ssl.create_default_context().verify_mode==ssl.CERT_REQUIRED
    checks['frozen_model_available']=bool(bridge.MODEL.get('trees'))
    checks['prompt_available']=(ROOT/'prototype/prompt.txt').is_file()
    checks['no_llm_fallback_verified']=bridge.FALLBACK is not None or bridge.CONFIG.get('no_llm_model')=='prototype'
    fixture={'contract':'calm-zap/1','session_id':'installation-check','alert':{'id':'setup','pluginId':'90001','cweid':'89','alert':'Synthetic boolean SQL finding','url':'http://127.0.0.1:1/setup','method':'GET','param':'id','attack':"1'",'evidence':'SQL syntax error','messageId':'1','risk':2,'confidence':2},'messages':[{'id':'1','requestHeader':"GET http://127.0.0.1:1/setup?id=1%27 HTTP/1.1\r\nHost: 127.0.0.1:1\r\n",'responseHeader':'HTTP/1.1 500 Internal Server Error\r\nContent-Type: text/html\r\n','responseBody':'SQL syntax error (synthetic installation check; never requested)'}],'provenance':{'chain_complete':False}}
    n=bridge.execute('/normalize',fixture)['normalized']
    checks['missing_controls_preserved']='comparison_controls_missing' in n['issues'] and not n['controls']
    result=bridge.execute('/classify',fixture)
    checks['classifier_evidence_gate']=result['verdict']=='UNCERTAIN' and result['confidence'] is None
    checks['advisory_only']=result['advisory_only'] is True
    checks['local_authentication_ready']=len(bridge.TOKEN)>=32
    health=bridge.execute('/health',{})
    report={'ok':all(checks.values()),'checks':checks,'credential_configured':health['credential'].startswith('available'),'model':health['model'],'classifier':'Experimental; not independently validated','version':'0.2.10'}
    (bridge.DATA/'installation-check.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report));return 0 if report['ok'] else 1
if __name__=='__main__':
    try:raise SystemExit(main())
    except Exception as error:
        print(json.dumps({'ok':False,'error':'Local installation check failed','type':type(error).__name__}));raise SystemExit(1)

