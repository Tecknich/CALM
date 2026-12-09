"""Dependency-free offline research inference. Does not modify CALM or contact a service."""
import argparse,hashlib,json,math
from pathlib import Path
from .features_v2 import extract,SCHEMA

def validate(model):
    if model.get('format')!='calm-research-model/1' or model.get('feature_schema')!=SCHEMA:raise ValueError('Unsupported model/schema')
    expected=list(extract({}))
    if model.get('feature_names')!=expected:raise ValueError('Feature order mismatch')
    if model.get('algorithm') not in ('logistic','extra_trees','gradient_boosting'):raise ValueError('Unknown model algorithm')
    if model.get('algorithm')=='logistic':
        for key in ('coef','mean','scale'):
            if len(model.get(key,[]))!=len(expected) or any(not math.isfinite(x) for x in model[key]):raise ValueError('Invalid coefficient vector')
        if any(x<=0 for x in model['scale']) or not math.isfinite(model['intercept']):raise ValueError('Invalid normalization')
        return
    trees=model.get('trees',[])
    if not 1<=len(trees)<=1000:raise ValueError('Invalid tree count')
    for t in trees:
        n=len(t.get('left',[]))
        if not 1<=n<=10000 or any(len(t.get(k,[]))!=n for k in ('right','feature','threshold','value')):raise ValueError('Invalid tree arrays')
        for i in range(n):
            if not math.isfinite(t['value'][i]) or not math.isfinite(t['threshold'][i]):raise ValueError('Nonfinite model value')
            l,r=t['left'][i],t['right'][i]
            if l==-1:
                if r!=-1:raise ValueError('Invalid leaf')
            elif not (i<l<n and i<r<n and 0<=t['feature'][i]<len(expected)):raise ValueError('Invalid or cyclic tree')

def score(model,vector):
    if any(not math.isfinite(x) for x in vector):raise ValueError('Nonfinite feature value')
    def leaf(t):
        j=0
        while t['left'][j]!=-1:j=t['left'][j] if vector[t['feature'][j]]<=t['threshold'][j] else t['right'][j]
        return t['value'][j]
    if model['algorithm']=='extra_trees':return sum(leaf(t) for t in model['trees'])/len(model['trees'])
    if model['algorithm']=='logistic':z=model['intercept']+sum(c*(v-a)/s for c,v,a,s in zip(model['coef'],vector,model['mean'],model['scale']))
    else:z=model['initial_log_odds']+model['learning_rate']*sum(leaf(t) for t in model['trees'])
    return 1/(1+math.exp(-max(-700,min(700,z))))

def predict(model,finding):
    validate(model)
    values=extract(finding);m=finding.get('trigger') or {}
    # This CLI has no production linkage-verification capability. It never pretends to
    # grant eligibility, approve evidence or replace CALM's production guards.
    if not m.get('requestHeader') or values['missing_response']:
        return {'status':'RESEARCH_INPUT_INCOMPLETE','verdict':'UNCERTAIN','inference_performed':False}
    p=score(model,[values[n] for n in model['feature_names']])
    return {'status':'OFFLINE_RESEARCH_ONLY','verdict':'TRUE_POSITIVE' if p>=.5 else 'FALSE_POSITIVE','score_tp':p,'score_is_calibrated':False,'inference_performed':True,'production_eligible':False,'note':'Forced research prediction, not a validated finding decision or permission to suppress an alert.'}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',type=Path,required=True);parser.add_argument('--finding',type=Path,required=True)
    args=parser.parse_args()
    if args.model.stat().st_size>10_000_000 or args.finding.stat().st_size>10_000_000:raise SystemExit('Input exceeds research size bound')
    model=json.loads(args.model.read_text(encoding='utf-8-sig'));finding=json.loads(args.finding.read_text(encoding='utf-8-sig'))
    result=predict(model,finding);result['model_sha256']=hashlib.sha256(args.model.read_bytes()).hexdigest()
    print(json.dumps(result,allow_nan=False))
