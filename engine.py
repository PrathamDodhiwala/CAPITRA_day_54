"""CAPITRA model adapted from the collaborator's supplied mathematical specification."""
from pathlib import Path
import math,json
from functools import lru_cache
import numpy as np,pandas as pd
from scipy.special import ndtr,ndtri
P=Path(__file__).parent/'finance'
def read(n):return pd.read_csv(P/(n+'.csv'))
balance=read('bank_balance_sheet');capital=read('capital_components')
assumptions=read('assumptions').set_index('parameter').value.to_dict()
cet1=float((capital[capital.tier=='CET1'].gross_inr_m-capital[capital.tier=='CET1'].deduction_inr_m).sum())
at1=float(capital[capital.tier=='AT1'].gross_inr_m.sum());tier2=float(capital[capital.tier=='T2'].gross_inr_m.sum())
riskmap=read('risk_weight_mapping').set_index('risk_class').risk_weight.to_dict()
e=read('credit_exposure_inventory')
def validate_exposures(d):
    if d.exposure_id.isna().any() or d.exposure_id.duplicated().any() or not d.risk_class.isin(riskmap).all():raise ValueError('INVALID_EXPOSURE')
    for k in ['drawn_inr_m','undrawn_inr_m','pfe_inr_m','collateral_inr_m','guarantee_inr_m','guarantor_rw','ccf','haircut','pd','lgd','maturity_y']:
        if not np.isfinite(d[k]).all() or (d[k]<0).any():raise ValueError('INVALID_EXPOSURE')
    for k in ['ccf','haircut','pd','lgd']:
        if not d[k].between(0,1).all():raise ValueError('INVALID_EXPOSURE')
validate_exposures(e)
def validate(p,lgd,m,ead):
    if not 0<p<1 or not 0<=lgd<=1 or not 1<=m<=5 or ead<0: raise ValueError('INVALID_IRB_INPUT')
def irb(p,lgd,m,ead):
    validate(p,lgd,m,ead)
    p=max(p,.0005); a=-math.expm1(-50*p)/(-math.expm1(-50)); r=.12*a+.24*(1-a)
    b=(.11852-.05478*math.log(p))**2
    k=max(0,lgd*(ndtr((ndtri(p)+math.sqrt(r)*ndtri(.999))/math.sqrt(1-r))-p)*(1+(m-2.5)*b)/(1-1.5*b))
    return r,b,k,12.5*k*ead
calc=e.copy()
calc['converted_commitment']=calc.undrawn_inr_m*calc.ccf
calc['ead']=calc.drawn_inr_m+calc.converted_commitment+calc.pfe_inr_m
calc['eligible_collateral']=np.minimum(calc.ead,calc.collateral_inr_m*(1-calc.haircut))
calc['guarantee_used']=np.minimum(calc.ead-calc.eligible_collateral,calc.guarantee_inr_m)
calc['unsecured_ead']=calc.ead-calc.eligible_collateral-calc.guarantee_used
calc['risk_weight']=calc.risk_class.map(riskmap)
calc['credit_rwa']=calc.unsecured_ead*calc.risk_weight+calc.guarantee_used*calc.guarantor_rw
# trading corporate debt excluded from banking credit charge; issuer risk proxy in market module; derivative CCR kept
calc.loc[calc.trading_flag==1,'credit_rwa']=0
calc['el']=calc.ead*calc.pd*calc.lgd
calc.loc[calc.trading_flag==1,'el']=0
calc['irb_rwa']=np.nan;calc['irb_k']=np.nan
for j,r in calc.iterrows():
    if r.risk_class in ['Corporate','SME','Bank'] and not r.trading_flag:
        _,_,k,rwa=irb(r.pd,r.lgd,r.maturity_y,r.ead);calc.loc[j,['irb_k','irb_rwa']]=[k,rwa]
cr=float(calc.credit_rwa.sum()); exposure=float(calc.ead.sum());el=float(calc.el.sum())
mk=read('market_risk_exposures')
corr=read('market_correlation').iloc[:,1:].to_numpy(float)
v=mk.sensitivity.to_numpy()*mk.daily_vol.to_numpy();sd=float(np.sqrt(v@corr@v));h=10;z=ndtri(.975);es=sd*np.sqrt(h)*math.exp(-z*z/2)/math.sqrt(2*math.pi)/.025
var=sd*np.sqrt(h)*ndtri(.99);mc_charge=1.5*es;mr=12.5*mc_charge
op=read('operational_loss_events')
annual=op.groupby('year').agg(event_count=('event_id','size'),net_loss=('net_loss','sum')).reindex(range(2017,2027),fill_value=0).reset_index()
bi=read('business_indicator_inputs')
bi['ildc']=bi.net_interest.abs()+bi.dividend_income;bi['sc']=bi[['fee_income','fee_expense']].max(axis=1)+bi[['other_income','other_expense']].max(axis=1);bi['bi']=bi.ildc+bi.sc+bi.financial_component
BI=bi.bi.mean();bic=.12*BI;lc=15*annual.net_loss.mean();ilm=math.log(math.e-1+(lc/bic)**.8);orc=bic;orr=12.5*orc
rwa=cr+mr+orr;levexp=10000-30+float(calc.converted_commitment.sum()+calc.pfe_inr_m.sum())
def metrics(c,a,t,credit,market,oper,assets=10000,lev=levexp):
    R=credit+market+oper;T=c+a+t
    if R<=0 or assets<=0 or lev<=0: raise ValueError('INVALID_DENOMINATOR')
    req=max((.055+.025)*R-c,(.07+.025)*R-(c+a),(.09+.025)*R-T,.035*lev-(c+a))
    return dict(cet1=c,at1=a,tier2=t,tier1=c+a,total_capital=T,credit_rwa=credit,market_rwa=market,operational_rwa=oper,total_rwa=R,cet1_ratio=c/R,tier1_ratio=(c+a)/R,total_ratio=T/R,rwa_density=R/assets,leverage_ratio=(c+a)/lev,headroom=-req,shortfall=max(0,req),absorption_capacity=max(0,-req))
base=metrics(cet1,at1,tier2,cr,mr,orr)

SC=read('stress_scenarios');drivers=read('projection_assumptions');ac=read('optimisation_inputs')
group=np.where(calc.risk_class.isin(['Corporate','CRE']),'corporate',np.where(calc.risk_class.isin(['Retail','Mortgage']),'retail',np.where(calc.risk_class=='SME','sme','other')))
def stress(name='Base',overrides=None):
    d=SC[SC.scenario==name]
    if d.empty:raise ValueError('unknown scenario')
    x=d.iloc[0].to_dict()
    for k,v in (overrides or {}).items():
        if k not in x or k=='scenario':raise ValueError('unknown assumption '+k)
        v=float(v)
        if not np.isfinite(v) or (k!='rate_bp' and v<0) or (k=='t2_redemption' and v>tier2) or (k.endswith('_mult') and v>20):raise ValueError('invalid '+k)
        x[k]=v
    from types import SimpleNamespace
    rr=SimpleNamespace(**x)
    multipliers=np.select([group=='corporate',group=='retail',group=='sme'],[rr.corporate_pd_mult,rr.retail_pd_mult,rr.sme_pd_mult],default=1)
    stressed=np.minimum(1,calc.pd*multipliers)*np.minimum(1,calc.lgd*rr.lgd_mult)*calc.ead
    stressed=np.where(calc.trading_flag==1,0,stressed);delta=stressed-calc.el
    loss=float(delta.sum());rate_loss=-float(mk.sensitivity.iloc[0])*rr.rate_bp
    capital_loss=loss+rate_loss+rr.other_market_loss+rr.op_loss+rr.profit_reduction+rr.dividends+rr.securitisation_loss
    mm=metrics(cet1-capital_loss,at1,tier2-rr.t2_redemption,cr*(1+rr.credit_rwa_inflation),mr*(1+rr.market_rwa_inflation),orr)
    return dict(summary=dict(scenario=name,incremental_credit_loss=loss,rate_loss=rate_loss,total_cet1_loss=capital_loss,**mm),detail=[dict(exposure_id=i,stressed_el=a,incremental_el=b) for i,a,b in zip(calc.exposure_id,stressed,delta)],inputs=x)
def projection(name='Base',overrides=None):
    from types import SimpleNamespace
    q=drivers[drivers.case==name]
    if q.empty:raise ValueError('unknown projection')
    x=q.iloc[0].to_dict()
    for k,v in (overrides or {}).items():
        if k not in x or k=='case':raise ValueError('unknown driver')
        v=float(v)
        if not np.isfinite(v) or (k.endswith('growth') and not -.95<v<=2) or (not k.endswith('growth') and v<0) or (k in ['payout','impairment_rate_on_loans'] and v>1):raise ValueError('invalid '+k)
        x[k]=v
    d=SimpleNamespace(**x);proj=[]
    A=10000.;L=5800.;C=cet1;AA=at1;T=tier2;CR=cr;MR=mr;OR=orr;equity=900.;re=250.
    for yr in range(1,6):
        openc=C;opening=equity;openre=re;A*=1+d.asset_growth;L*=1+d.loan_growth
        ppi=d.preimpairment_profit_y1*(1+d.asset_growth)**(yr-1);imp=L*d.impairment_rate_on_loans; pbt=ppi-imp;tax=max(pbt,0)*.25; net=pbt-tax;div=max(net,0)*d.payout;ret=net-div;equity+=ret+d.annual_common_issue;re+=ret;C+=ret+d.annual_common_issue;AA+=d.annual_at1_issue;redeem=min(T,d.annual_t2_redeem);T-=redeem;CR*=1+d.credit_rwa_growth;MR*=1+d.other_rwa_growth;OR*=1+d.other_rwa_growth
        mm=metrics(C,AA,T,CR,MR,OR,A,levexp*A/10000)
        proj.append(dict(case=d.case,year=yr,assets=A,loans=L,opening_equity=opening,preimpairment_profit=ppi,impairment=imp,pbt=pbt,tax=tax,net_profit=net,dividend=div,retained=ret,opening_retained_earnings=openre,closing_retained_earnings=re,common_issue=d.annual_common_issue,at1_issue=d.annual_at1_issue,t2_redeem=redeem,closing_equity=equity,opening_cet1=openc,**mm))
    return proj
def action(name,overrides=None):
    q=ac[ac.action==name]
    if q.empty:raise ValueError('unknown action')
    x=q.iloc[0].to_dict()
    for k,v in (overrides or {}).items():
        if k not in x or k=='action':raise ValueError('unknown action input')
        v=float(v)
        if not np.isfinite(v) or v<0 or (k=='credit_rwa_reduction' and v>cr):raise ValueError('invalid '+k)
        x[k]=v
    return dict(action=name,oneoff_cost=x['oneoff_cost'],**metrics(cet1+x['cet1_add']-x['oneoff_cost'],at1+x['at1_add'],tier2+x['tier2_add'],cr-x['credit_rwa_reduction'],mr,orr))
def simulate(paths=30000,seed=5402,rho=.18):
    N=int(paths);seed=int(seed);rho=float(rho)
    if not 1000<=N<=50000 or seed<0 or not 0<=rho<1:raise ValueError('invalid simulation config')
    R=read('simulation_correlation').iloc[:,1:].to_numpy(float)
    g=np.random.default_rng(seed);Z=g.standard_normal((N,5))@np.linalg.cholesky(R).T
    loss=np.zeros(N)
    for r in calc.itertuples():
        if r.trading_flag or r.pd==0:continue
        pcond=np.ones(N) if r.pd==1 else ndtr((ndtri(r.pd)+np.sqrt(rho)*Z[:,0])/np.sqrt(1-rho))
        defaults=g.binomial(40,pcond);loss+=r.ead*r.lgd*defaults/40
    market=sd*np.sqrt(252)*Z[:,1];counts=g.poisson(annual.event_count.mean(),N);amount=np.zeros(N)
    for j in range(int(counts.max())):amount+=np.where(counts>j,g.lognormal(-.5,.85,N)*.875,0)
    oper=amount*np.exp(.25*Z[:,2]-.5*.25**2);earn=200+45*Z[:,3];pbt=earn-loss-market-oper;tax=np.maximum(pbt,0)*.25;net=pbt-tax
    C=cet1+net;CR=cr*np.clip(1+.08*Z[:,4],.65,1.5);MR=mr*np.clip(1+.12*Z[:,1],.65,1.7);RW=CR+MR+orr
    short=np.maximum.reduce([np.zeros(N),.08*RW-C,.095*RW-(C+at1),.115*RW-(C+at1+tier2),np.full(N,.035*levexp)-(C+at1)])
    data=dict(credit_loss=loss,market_loss=market,op_loss=oper,cet1=C,total_rwa=RW,cet1_ratio=C/RW,tier1_ratio=(C+at1)/RW,total_ratio=(C+at1+tier2)/RW,shortfall=short)
    summary=[];hist={}
    for k,v in data.items():
        q=np.quantile(v,[.01,.05,.5,.95,.99]);summary.append(dict(metric=k,mean=v.mean(),sd=v.std(ddof=1),p01=q[0],p05=q[1],p50=q[2],p95=q[3],p99=q[4]))
        count,edges=np.histogram(v,bins=44);hist[k]=dict(counts=count,edges=edges)
    prob=float((short>0).mean())
    return dict(paths=N,seed=seed,rho=rho,summary=summary,hist=hist,breach_probability=prob,binomial_se=math.sqrt(prob*(1-prob)/N),unconditional_shortfall=short.mean(),conditional_shortfall=short[short>0].mean() if (short>0).any() else 0)
@lru_cache
def base_sim():return simulate()
