#!/usr/bin/env python3
"""Launch ZAP with an optional session-only provider key."""
import argparse,getpass,os,shutil,subprocess
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ask-key',action='store_true')
    p.add_argument('--provider',choices=['Anthropic','OpenAI','Gemini'],default='Anthropic',help='Provider used when CALM first opens; Classifier remains key-free')
    p.add_argument('command',nargs=argparse.REMAINDER,help='Optional ZAP command after --')
    args=p.parse_args();cmd=args.command
    if cmd and cmd[0]=='--':cmd=cmd[1:]
    if not cmd:
        exe=shutil.which('zaproxy') or shutil.which('zap.sh')
        if not exe: raise SystemExit('ZAP launcher not found. Supply it after --, for example: -- /opt/zaproxy/zap.sh')
        cmd=[exe]
    env=os.environ.copy()
    env['CALM_PROVIDER']=args.provider
    if args.ask_key:
        key=getpass.getpass(args.provider+' API key (hidden; not saved): ').strip()
        if not key:raise SystemExit('No key supplied.')
        env[{'Anthropic':'ANTHROPIC_API_KEY','OpenAI':'OPENAI_API_KEY','Gemini':'GEMINI_API_KEY'}[args.provider]]=key
    raise SystemExit(subprocess.call(cmd,env=env))
if __name__=='__main__':main()
