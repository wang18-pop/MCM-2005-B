"""Read-only Git checks and safe feature branch setup. Python 3.11+."""
import argparse, subprocess, sys, os, json
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
roles={'A':'feature/paper','B':'feature/simulation','C':'feature/web'}
dirs={'A':('paper/',),'B':('src/','tests/','results/'),'C':('web/','scripts/','figures/')}
root={'C':('requirements.txt','.gitignore','RUN.md')}
needs={'B':['results/'+s for s in ['runs.csv','summary.csv','best.csv','manifest.json','verification.md','demo.json']]+['src/engine.py','src/batch.py','src/requirements.txt'],
'C':['figures/'+s+'.png' for s in ['total_time','delay_split','sensitivity']]+['RUN.md','web/app.py','requirements.txt','scripts/generate_figures.py'],
'A':['paper/main.tex','paper/main.pdf','paper/核对表.md','paper/build_tables.py']}
def git(*args):
    return subprocess.check_output(['git',*args]).decode().strip()
def check(test,msg):
    if not test: sys.exit(msg)
def has(ref):
    return subprocess.run(['git','rev-parse','-q','--verify',ref],stdout=subprocess.DEVNULL).returncode==0
p=argparse.ArgumentParser()
p.add_argument('action',choices=['start','status','staged','ready'])
p.add_argument('role',choices=roles)
a=p.parse_args()
r=a.role
branch=roles[r]
cfg=json.loads(Path('configs/default.json').read_text(encoding='utf8'))
check(cfg['version']=='1.0','Check configuration version')
if a.action=='start':
    check(not git('status','--porcelain'),'Working tree is not clean. Preserve existing work.')
    check(git('branch','--show-current') in ['main',branch],'Check current branch')
    git('fetch','origin')
    check(has('refs/remotes/origin/main'),'Missing origin/main')
    if has('refs/heads/'+branch): git('switch',branch)
    elif has('refs/remotes/origin/'+branch):git('switch','--track','origin/'+branch)
    else:git('switch','--no-track','-c',branch,'origin/main')
check(git('branch','--show-current')==branch,'Wrong branch for '+r)
print(r,branch,git('rev-parse','--short','HEAD'))
if a.action=='staged':
    paths=git('diff','--cached','--name-only','--no-renames','-z').strip(chr(0)).split(chr(0))
    check(any(paths),'No staged changes')
    bad=[f for f in paths if not (f.startswith(dirs[r]) or f in root.get(r,()))]
    check(not bad,'Outside role: '+repr(bad))
    print('Staged paths OK',len(paths))
else:
    for u in 'BCA'[:'BCA'.index(r)]:
        missing=[f for f in needs[u] if not has('origin/main:'+f)]
        print(u,'missing on origin/main: '+', '.join(missing) if missing else 'files present on origin/main')
        if a.action=='ready':check(not missing,'Upstream missing')
    if a.action=='ready':
        check(not git('status','--porcelain'),'Commit reviewed changes first')
        check(git('merge-base','HEAD','origin/main')==git('rev-parse','origin/main'),'Sync origin/main first')
        for f in needs[r]: check(has('HEAD:'+f),'Not committed: '+f)
        paths=git('diff','--name-only','--no-renames','-z','origin/main...HEAD').strip(chr(0)).split(chr(0))
        check(all(f.startswith(dirs[r]) or f in root.get(r,()) for f in paths),'Review branch path scope')
        print('Branch and paths OK. Run role-specific tests separately.')
