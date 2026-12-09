"""Durable per-batch provider-attempt ceilings; failed calls still consume a reservation."""
import json,os,re,secrets,threading
from pathlib import Path

class BudgetLimitError(Exception):
    pass

class BudgetStore:
    def __init__(self,root):
        self.root=Path(root);self.lock=threading.Lock()

    def _path(self,batch_id):
        if not isinstance(batch_id,str) or not re.fullmatch(r'[0-9a-f]{32}',batch_id):raise ValueError('Invalid batch identifier')
        return self.root/(batch_id+'.json')

    def _save(self,batch_id,state):
        self.root.mkdir(parents=True,exist_ok=True)
        if self.root.is_symlink():raise ValueError('Invalid budget directory')
        if os.name!='nt':self.root.chmod(0o700)
        temp=self.root/(secrets.token_hex(16)+'.tmp')
        try:
            with temp.open('x',encoding='utf-8') as out:json.dump(state,out)
            if os.name!='nt':temp.chmod(0o600)
            temp.replace(self._path(batch_id))
        finally:
            temp.unlink(missing_ok=True)

    def start(self,limit,provider,mode):
        if type(limit) is not int or not 0<=limit<=1000:raise ValueError('Provider call limit must be 0 to 1000')
        if provider not in ('OpenAI','Anthropic','Gemini') or mode not in ('analyze','hybrid'):raise ValueError('Invalid batch provider/mode')
        batch_id=secrets.token_hex(16)
        with self.lock:self._save(batch_id,{'batch_id':batch_id,'limit':limit,'reserved':0,'provider':provider,'mode':mode})
        return {'batch_id':batch_id,'limit':limit,'reserved':0}

    def reserve(self,batch_id,provider,mode):
        with self.lock:
            path=self._path(batch_id)
            if path.is_symlink():raise ValueError('Invalid budget file')
            state=json.loads(path.read_text())
            if not isinstance(state,dict) or type(state.get('limit')) is not int or type(state.get('reserved')) is not int or not 0<=state['reserved']<=state['limit']<=1000 or state.get('batch_id')!=batch_id:raise ValueError('Invalid budget state')
            if state['provider']!=provider or state['mode']!=mode:raise ValueError('Batch provider/mode mismatch')
            if state['reserved']>=state['limit']:raise BudgetLimitError('Batch provider-call limit reached; this finding was not sent. Resume with a new limit to continue.')
            state['reserved']+=1
            self._save(batch_id,state)
            return state['reserved']

    def status(self,batch_id):
        with self.lock:
            path=self._path(batch_id)
            if path.is_symlink():raise ValueError('Invalid budget file')
            state=json.loads(path.read_text())
            if not isinstance(state,dict) or type(state.get('limit')) is not int or type(state.get('reserved')) is not int or not 0<=state['reserved']<=state['limit']<=1000 or state.get('batch_id')!=batch_id:raise ValueError('Invalid budget state')
            return {key:state[key] for key in ('batch_id','limit','reserved')}
