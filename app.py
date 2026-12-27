from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import argparse,threading,webbrowser
from engine import *
from validate import run
def clean(x):
    if isinstance(x,dict):return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(list,tuple,np.ndarray)):return [clean(v) for v in x]
    if isinstance(x,np.generic):x=x.item()
    if isinstance(x,float) and not np.isfinite(x):return None
    return x
def rec(x):return x.to_dict('records')
@lru_cache
def data():
    return dict(base=base,capital=rec(capital),balance=rec(balance),assumptions=assumptions,exposures=rec(calc),market=rec(mk),market_corr=corr,market_metrics=dict(sd=sd,var=var,es=es,charge=mc_charge,rwa=mr),op_years=rec(annual),events=rec(op),bi=rec(bi),op_metrics=dict(bi=BI,bic=bic,lc=lc,ilm=ilm,rwa=orr),scenarios=rec(SC),stress=[stress(k)['summary'] for k in SC.scenario],active=stress(),drivers=rec(drivers),projections=[r for k in drivers.case for r in projection(k)],actions=rec(ac),optimisation=[action(k) for k in ac.action],simulation=base_sim(),validation=rec(run()),levexp=levexp)
def endpoint(op,p):
    if op=='stress':return stress(p.get('scenario','Base'),p.get('overrides'))
    if op=='projection':return projection(p.get('case','Base'),p.get('overrides'))
    if op=='action':return action(p['action'],p.get('overrides'))
    if op=='simulate':return simulate(p.get('paths',30000),p.get('seed',5402),p.get('rho',.18))
    if op=='irb':
        r,b,k,ra=irb(*[float(p[x]) for x in ['pd','lgd','m','ead']]);return dict(correlation=r,maturity_adjustment=b,k=k,rwa=ra)
    raise ValueError('unknown endpoint')
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw):super().__init__(*a,directory=str(Path(__file__).parent/'web'),**kw)
    def send(self,x,status=200):
        b=json.dumps(clean(x),allow_nan=False).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.path=='/api/data':
            try:self.send(data())
            except Exception as e:self.send({'error':str(e)},500)
        else:super().do_GET()
    def do_POST(self):
        try:
            n=int(self.headers.get('Content-Length',0))
            if n>1000000:raise ValueError('request too large')
            self.send(endpoint(self.path[5:],json.loads(self.rfile.read(n))))
        except Exception as e:self.send({'error':str(e)},422)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--port',type=int,default=8050);a.add_argument('--no-browser',action='store_true');p=a.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',p.port),Handler);url=f'http://127.0.0.1:{p.port}';print('CAPITRA — '+url,flush=True)
    if not p.no_browser:threading.Timer(.8,lambda:webbrowser.open(url)).start()
    try:server.serve_forever()
    except KeyboardInterrupt:server.server_close()
