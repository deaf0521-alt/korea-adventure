"""Disposable DB only. Additional Muse review and input boundary cases."""
import json,os,tempfile
from unittest.mock import patch
os.environ["DATA_DIR"]=tempfile.mkdtemp(prefix="ka-boundary-")
os.environ.pop("ALLOW_X_USER",None)
import app as m
m.app.config['TESTING']=True
checks=[]
def check(name,cond):
    checks.append(bool(cond)); print(('PASS ' if cond else 'FAIL ')+name)
def state(a,c): return a.get('/api/room/state?code='+c).get_json()
def post(a,path,**kw): return a.post('/api/room/'+path,json=kw)
def create(c,start=True):
    a,b=m.app.test_client(),m.app.test_client()
    assert post(a,'create',code=c,name='A').status_code==200
    assert post(b,'join',code=c,name='B').status_code==200
    if start: assert post(a,'start',code=c).status_code==200
    return a
def reject(a,c,fields,what,expected=400,route='action'):
    s=state(a,c); r=post(a,route,code=c,ver=s['ver'],**fields); after=state(a,c)
    check(what,r.status_code==expected and after['ver']==s['ver'] and after['state']==s['state'])
def pending(c,dt=(1,6)):
    a=create(c); s=state(a,c)
    with patch.object(m.random,'randint',side_effect=list(dt)):
        r=post(a,'action',code=c,ver=s['ver'],action='roll')
    assert r.status_code==200
    assert state(a,c)['state']['pending']['type']=='buy'
    return a
# Existing string guards tested across all POST endpoints
a=create('BASE',False)
for route in ('create','join','options','start','action'):
    for malformed in (123,[]):
        r=post(a,route,code=malformed)
        check(route+' invalid code '+str(malformed),r.status_code==400)
for name in (123,[]):
    check('invalid name '+str(name),post(a,'create',code='BADN',name=name).status_code==400)
# Existing city purchase level checks and pending tile coherence.
a=pending('BUYB')
for value in (0,-1,4,999):
    reject(a,'BUYB',dict(action='decide',accept=True,level=value),'city level '+str(value))
a=pending('MISB'); reject(a,'MISB',dict(action='decide',accept=True,level=1,tileId=6),'mismatched purchase tile')
a=pending('NACB'); reject(a,'NACB',dict(action='decide',level=1),'missing accept')
a=pending('DECB'); s=state(a,'DECB'); r=post(a,'action',code='DECB',ver=s['ver'],action='decide',accept=False)
check('explicit decline still works',r.status_code==200 and state(a,'DECB')['state']['tiles'][7].get('owner') is None)
a=pending('RESB',(1,4))
reject(a,'RESB',dict(action='decide',accept=True,level=3),'resort cannot accept city level')
a=pending('RESC',(1,4)); s=state(a,'RESC'); r=post(a,'action',code='RESC',ver=s['ver'],action='decide',accept=True,level=0)
check('resort explicit level 0 works',r.status_code==200 and state(a,'RESC')['state']['tiles'][5].get('owner')==0)
# Airport pending fixture via disposable DB: not an end-to-end route test.
def airport(c):
    a=create(c)
    db=m.get_db(); row=db.execute('SELECT state_json FROM rooms WHERE code=?',(c,)).fetchone(); s=json.loads(row[0]); s['players'][0]['pos']=24; s['pending']={'type':'airport','isDouble':False};db.execute('UPDATE rooms SET state_json=? WHERE code=?',(json.dumps(s),c));db.commit();db.close()
    return a
for i,fields in enumerate(({}, {'tileId':24},{'tileId':-1},{'tileId':32})):
    c='AIR'+str(i); a=airport(c)
    reject(a,c,dict(action='decide',**fields),'airport invalid '+str(fields))
a=airport('AIRV'); s=state(a,'AIRV'); r=post(a,'action',code='AIRV',ver=s['ver'],action='decide',tileId=7)
check('airport valid move to 7',r.status_code==200 and state(a,'AIRV')['state']['players'][0]['pos']==7)
a=create('RNDB',False)
for v in (False,10.0,-1,11,'20'):
    check('create rounds invalid '+repr(v),post(a,'create',code='BADR',rounds=v).status_code==400)
    reject(a,'RNDB',dict(rounds=v),'options rounds invalid '+repr(v),route='options')
for v in (0,10,15,20,30):
    r=post(a,'options',code='RNDB',rounds=v)
    check('options rounds valid '+str(v),r.status_code==200 and state(a,'RNDB')['state']['maxRounds']==v)
print(f'{sum(checks)}/{len(checks)} PASS')
raise SystemExit(0 if all(checks) else 1)
