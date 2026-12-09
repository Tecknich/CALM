#!/usr/bin/env python3
"""Per-user CALM installation. Uses only the Python standard library."""
import argparse, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    if sys.platform!='linux': raise SystemExit('Run this installer on Linux.')
    if sys.version_info<(3,10): raise SystemExit('Python 3.10 or newer is required.')
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--zap-home',type=Path,default=Path.home()/'.ZAP',help='ZAP home (not the program folder); use the actual home for weekly, Flatpak, or custom profiles')
    ap.add_argument('--port',type=int,default=8876)
    ap.add_argument('--zap-closed',action='store_true',help='Confirm all ZAP windows using this profile are closed')
    ap.add_argument('--analyzer-dir',type=Path,default=None,help='Claude analyzer project (claude_api_test.py + calm_adapter.py + .venv); default: a sibling CALM folder if present. Use --analyzer-dir none to keep the built-in Claude path')
    args=ap.parse_args()
    if not args.zap_closed: raise SystemExit('Close ZAP, then repeat with --zap-closed. This prevents add-on replacement while ZAP is running.')
    if not 1024<=args.port<=65535: raise SystemExit('Port must be between 1024 and 65535.')
    zap=args.zap_home.expanduser().resolve()
    if not zap.is_dir(): raise SystemExit('ZAP home was not found. Start ZAP once, close it, then specify its home using --zap-home.')
    manifest=json.loads((HERE/'SHA256SUMS.json').read_text())
    # build.sh pins the locally built add-on in a gitignored file, so builds leave tracked files alone.
    local=HERE/'SHA256SUMS.local.json'
    if local.is_file(): manifest.update(json.loads(local.read_text()))
    if 'calm-alpha-0.2.11.zap' not in manifest: raise SystemExit('No hash for calm-alpha-0.2.11.zap. Run sh build.sh first, or use a release package.')
    for name,expected in manifest.items():
        p=HERE/name
        if not p.is_file() or digest(p)!=expected: raise SystemExit('Package integrity check failed: '+name)
    java=shutil.which('java')
    if not java: raise SystemExit('Java 17+ must be available on PATH. Install the runtime appropriate for your ZAP distribution.')
    result=subprocess.run([java,'-version'],capture_output=True,text=True)
    import re
    match=re.search(r'version "(\d+)',result.stderr+result.stdout)
    if result.returncode or not match or int(match[1])<17: raise SystemExit('Java 17+ is required.')
    os.umask(0o077)
    root=Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share')))/'calm'
    root.mkdir(parents=True,exist_ok=True);root.chmod(0o700)
    plugins=zap/'plugin';plugins.mkdir(exist_ok=True)
    # Preserve previous packages outside the ZAP plugin directory before replacement.
    backup=root/'backups';backup.mkdir(exist_ok=True)
    old=list(plugins.glob('calm-*.zap'))
    for p in old: shutil.copy2(p,backup/(p.name+'.'+digest(p)[:12]+'.bak'))
    shutil.copytree(HERE/'app',root/'app',dirs_exist_ok=True)
    analyzer=args.analyzer_dir
    if analyzer is None:
        analyzer=HERE.parent/'CALM' if (HERE.parent/'CALM'/'calm_adapter.py').is_file() else None
    elif str(analyzer).lower()=='none':
        analyzer=None
    if analyzer is not None:
        analyzer=analyzer.expanduser().resolve()
        if not (analyzer/'calm_adapter.py').is_file() or not (analyzer/'.venv'/'bin'/'python').exists():
            raise SystemExit('Analyzer folder needs calm_adapter.py and a .venv with the anthropic package: '+str(analyzer))
    engine_config=root/'app'/'engine'/'engine.json'
    config=json.loads(engine_config.read_text());config['claude_analyzer_dir']=str(analyzer) if analyzer else ''
    engine_config.write_text(json.dumps(config,indent=2)+'\n')
    shutil.copy2(HERE/'launch.py',root/'launch.py')
    (root/'settings.properties').write_text('port='+str(args.port)+'\n')
    env=os.environ.copy();env['CALM_DATA']=str(root/'data');env['CALM_PORT']=str(args.port)
    check=subprocess.run([sys.executable,'-I','-B',str(root/'app/engine/self_check.py')],env=env)
    if check.returncode: raise SystemExit('Engine check failed. Existing ZAP add-ons were retained.')
    package=HERE/'calm-alpha-0.2.11.zap'
    target=plugins/package.name
    temp=plugins/(package.name+'.tmp');shutil.copy2(package,temp);temp.replace(target)
    for p in old:
        if p!=target: p.unlink()
    (root/'installation.json').write_text(json.dumps({'version':'0.2.11','zap_home':str(zap),'package':str(target)},indent=2))
    print('Installed CALM. Start ZAP and open the CALM tab. Classifier mode requires no API key.')
    if analyzer: print('LLM mode with provider Anthropic uses your analyzer: '+str(analyzer/'claude_api_test.py'))
    print('For LLM / Hybrid, add your provider key in ZAP under Tools > Options > CALM > API keys (kept in your OS keyring).')
if __name__=='__main__': main()
