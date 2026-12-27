"""Test app endpoints and all key calculated outputs against supplied fixtures."""
import json,subprocess,sys,time,urllib.request,urllib.error
from pathlib import Path
from engine import *
p=subprocess.Popen([sys.executable,'app.py','--no-browser','--port','8066'],cwd=Path(__file__).parent,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
url='http://127.0.0.1:8066'
try:
    for _ in range(120):
        try:
            with urllib.request.urlopen(url,timeout=.5) as r:assert b'CAPITRA' in r.read()
            break
        except OSError:time.sleep(.25)
    else:raise RuntimeError('Server failed to start')
    def get(path):
        with urllib.request.urlopen(url+path,timeout=120) as r:return r.read()
    def call(op,v):
        req=urllib.request.Request(url+'/api/'+op,data=json.dumps(v).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=120) as r:return json.load(r)
    assert b'function overview' in get('/app.js') and b'--cobalt' in get('/style.css')
    d=json.loads(get('/api/data'));assert len(d['exposures'])==36 and len(d['stress'])==21
    assert len(d['validation'])==737 and all(x['status']=='PASS' for x in d['validation'])
    a=call('stress',{'scenario':'Combined adverse'});assert a['summary']['shortfall']>500
    b=call('stress',{'overrides':{'other_market_loss':100}});assert b['summary']['cet1']==770
    z=call('projection',{'case':'Adverse'});assert len(z)==5
    v=call('action',{'action':'Common issuance'});assert v['cet1']>d['base']['cet1']
    i=call('irb',{'pd':.02,'lgd':.4,'m':2.5,'ead':100});assert i['rwa']>0
    r=call('simulate',{'paths':1000,'seed':7,'rho':.3});assert r['paths']==1000
    for op,x in [('stress',{'overrides':{'t2_redemption':151}}),('irb',{'pd':0,'lgd':.4,'m':2,'ead':100}),('simulate',{'paths':1000,'rho':1})]:
        try:call(op,x)
        except urllib.error.HTTPError as e:assert e.code==422
        else:raise AssertionError('Invalid input accepted')
    print('HTTP smoke tests passed.')
finally:p.terminate();p.wait()
def compare(df,ref,skip):
    for k in ref.columns:
        if k in skip:continue
        np.testing.assert_allclose(df[k],ref[k],atol=1e-6,rtol=1e-9,equal_nan=True)
compare(pd.DataFrame([stress(k)['summary'] for k in SC.scenario]),read('expected_stress_results'),['scenario'])
compare(pd.DataFrame([r for k in drivers.case for r in projection(k)]),read('capital_projections'),['case'])
compare(pd.DataFrame([action(k) for k in ac.action]),read('expected_optimisation_results'),['action'])
compare(pd.DataFrame(base_sim()['summary']),read('simulation_summary'),['metric'])
print('21 stress scenarios, 15 projection rows, 10 actions and seeded simulation summary reconciled.')
