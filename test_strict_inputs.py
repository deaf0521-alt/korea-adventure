"""Local malformed JSON regression checks. Run against disposable DB only."""
import os, tempfile
from unittest.mock import patch
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="ka-strict-")
os.environ.pop("ALLOW_X_USER", None)
import app as m

def create(code):
    a, b = m.app.test_client(), m.app.test_client()
    a.post('/api/room/create',json={'code':code,'name':'A'})
    b.post('/api/room/join',json={'code':code,'name':'B'})
    return a

def state(a, code):
    return a.get('/api/room/state?code='+code).get_json()

def action(a, code, ver, **fields):
    return a.post('/api/room/action',json=dict(code=code,ver=ver,**fields))

def start(a,code,**fields):
    return a.post('/api/room/start',json=dict(code=code,**fields))

checks=[]
def check(name, condition):
    checks.append(bool(condition))
    print(('PASS ' if condition else 'FAIL ')+name)

a=create('STR1')
old=state(a,'STR1')
r=start(a,'STR1',fillAI='false')
check('string fillAI rejected without changing state',r.status_code==400 and state(a,'STR1')['ver']==old['ver'])
a=create('STR2')
s=start(a,'STR2',fillAI=False).get_json()
v=s['ver']
check('real false starts two-player game',len(s['state']['players'])==2)
for fields in ({'action':'unknown'},{'action':'decide','accept':False}):
    old=state(a,'STR2')
    r=action(a,'STR2',old['ver'],**fields)
    check(str(fields)+' rejected without mutation',r.status_code in (400,409) and state(a,'STR2')['ver']==old['ver'])
v=state(a,'STR2')['ver']
with patch.object(m.random,'randint',side_effect=[1,6]):
    r=action(a,'STR2',v,action='roll').get_json()
tile=r['state']['pending']['tileId']
check('1+6 creates purchase pending at tile 7',tile==7)
# Use separate rooms so the original version can be tested without cascading failures.
for i,fields in enumerate([{'accept':'false'},{'accept':True,'level':True},{'accept':True,'level':1.5},{'accept':True,'level':'1'}]):
    c=f'BUY{i}'
    x=create(c); s=start(x,c).get_json()
    with patch.object(m.random,'randint',side_effect=[1,6]):
        p=action(x,c,s['ver'],action='roll').get_json()
    res=action(x,c,p['ver'],action='decide',**fields)
    after=state(x,c)
    check(str(fields)+' rejected; version/cash/owner unchanged',res.status_code==400 and after['ver']==p['ver'] and after['state']['players'][0]['cash']==p['state']['players'][0]['cash'] and after['state']['tiles'][7].get('owner') is None)
for i,accept in enumerate([False,True]):
    c=f'OKB{i}'
    x=create(c); s=start(x,c).get_json()
    with patch.object(m.random,'randint',side_effect=[1,6]):
        p=action(x,c,s['ver'],action='roll').get_json()
    res=action(x,c,p['ver'],action='decide',accept=accept,level=1)
    q=res.get_json()
    check('boolean accept='+str(accept),res.status_code==200 and (q['state']['tiles'][7].get('owner') is not None)==accept)
print(f'{sum(checks)}/{len(checks)} PASS')
raise SystemExit(0 if all(checks) else 1)
