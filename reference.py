"""CAPITRA deterministic and stochastic reference; all amounts INR million."""
from pathlib import Path
import json, math
import numpy as np
import pandas as pd
from scipy.special import ndtr, ndtri
P=Path(__file__).resolve().parent
SEED=5402
rng=np.random.default_rng(SEED)
tables={}
def save(name,df):
    df=pd.DataFrame(df); df.to_csv(P/(name+'.csv'),index=False,float_format='%.12g'); return df
def tab(name,df,kind='input'):
    df=pd.DataFrame(df); tables[name]={'kind':kind,'rows':[list(df.columns)]+df.astype(object).where(pd.notna(df),None).values.tolist()}
def rows(name,cols,items,kind='build'):
    # Guard deliberately undefined ratios; invalid denominators are rejected in app.
    for row in items:
        for j,x in enumerate(row):
            if isinstance(x,str) and x.startswith('=') and '/' in x and (name=='Capital ratios' or 'ratio' in cols[j].lower()):
                row[j]='=IFERROR('+x[1:]+',"n.a.")'
    tab(name,pd.DataFrame(items,columns=cols),kind)
def validate(p,lgd,m,ead):
    if not 0<p<1 or not 0<=lgd<=1 or not 1<=m<=5 or ead<0: raise ValueError('INVALID_IRB_INPUT')
def irb(p,lgd,m,ead):
    validate(p,lgd,m,ead)
    p=max(p,.0005); a=-math.expm1(-50*p)/(-math.expm1(-50)); r=.12*a+.24*(1-a)
    b=(.11852-.05478*math.log(p))**2
    k=max(0,lgd*(ndtr((ndtri(p)+math.sqrt(r)*ndtri(.999))/math.sqrt(1-r))-p)*(1+(m-2.5)*b)/(1-1.5*b))
    return r,b,k,12.5*k*ead
pos=pd.read_csv(P/'source/position_master.csv')
loan=pd.read_csv(P/'source/structura_loan_pool.csv').set_index('loan_id')
tr=pd.read_csv(P/'source/tranche_structure.csv').set_index('tranche')
balance=pd.read_csv(P/'source/bank_balance_sheet.csv')
# funded book unchanged in total: explicit reallocation of cash, not unrecorded assets
balance.loc[balance.category=='Cash and central bank','balance_inr_m']-=30
balance=pd.concat([balance,pd.DataFrame([['A','Goodwill',20],['A','DTA future profitability',10]],columns=balance.columns)],ignore_index=True)
balance=save('bank_balance_sheet',balance); tab('Balance sheet',balance)
tab('ALMORA positions',pos[['position_id','side','category','balance_inr_m','pd','lgd','source_loan_id']])
# equity 900 = issued 600 + retained 250 + reserves 50; 250 of existing bonds assumed eligible
capital=save('capital_components',pd.DataFrame([
 ['Common shares','CET1',600,0,'accounting equity'],['Retained earnings','CET1',250,0,'accounting equity'],['Disclosed reserves','CET1',50,0,'accounting equity'],
 ['Goodwill','CET1',0,20,'asset deduction'],['DTA future profitability','CET1',0,10,'full hypothetical deduction'],
 ['AT1 instrument','AT1',100,0,'existing issued bonds; assumed eligible perpetual debt'],['Tier 2 instrument','T2',150,0,'existing issued bonds; fully eligible at t0']],columns=['component','tier','gross_inr_m','deduction_inr_m','origin']))
tab('Capital inputs',capital)
assumptions={'cet1_min':.055,'tier1_min':.07,'total_min':.09,'ccb':.025,'ccyb':0.,'leverage_min':.035,'tax':.25,'rw_multiplier_cap':12.5,'market_charge_multiplier':1.5,'market_horizon_days':10,'market_es_conf':.975,'op_coefficient':.12,'ilm_base':1.,'mc_paths':30000,'mc_seed':SEED,'credit_correlation':.18,'annual_preimpairment_profit':200.,'annual_op_baseline':8.}
ass=save('assumptions',pd.DataFrame(assumptions.items(),columns=['parameter','value']));tab('Assumptions',ass)
aidx={k:i+6 for i,k in enumerate(assumptions)}
def ar(k):return f"'Assumptions'!$C${aidx[k]}"
cet1=870.;at1=100.;tier2=150.;total=1120.;tier1=970.
riskmap={'Cash':0.,'Sovereign':0.,'Bank':.20,'Corporate':1.,'Retail':.75,'Mortgage':.50,'SME':.85,'CRE':1.5,'Defaulted':1.5,'Derivative CCR':1.,'Securitisation':1.5}
rm=save('risk_weight_mapping',pd.DataFrame([(k,v,'stylised research mapping; not RBI eligibility') for k,v in riskmap.items()],columns=['risk_class','risk_weight','basis']));tab('Risk weights',rm)
# Cohort asset allocation, split select source positions explicitly.
ex=[]
def add(p,risk,amount,portion=1,default=False,trading=False):
    pid=p.position_id; source=str(p.source_loan_id) if pd.notna(p.source_loan_id) else ''
    pd0=float(p.pd); lgd=float(p.lgd); rating='NA'
    if source in loan.index: rating=str(loan.loc[source,'rating'])
    if risk in ['Cash','Sovereign']: pd0=0;lgd=0
    elif risk=='Bank': pd0=.005;lgd=.45
    elif risk=='Corporate' and pd0==0: pd0=.018;lgd=.45
    elif risk=='Mortgage': pd0=.015;lgd=.25
    elif risk=='CRE': pd0=.06;lgd=.50
    elif risk=='Defaulted': pd0=1.;lgd=.65
    elif risk=='Derivative CCR':pd0=.012;lgd=.45
    elif risk=='Securitisation':pd0=.03;lgd=.5;rating='unrated proxy'
    undrawn=amount*.15 if risk in ['Corporate','Retail','SME','CRE'] and p.category.endswith('loans') and not trading else 0
    ccf=.4 if undrawn else 0
    collateral=amount*.15 if risk in ['Corporate','SME','Mortgage'] else 0
    guarantee=amount*.10 if risk=='Corporate' else 0
    # collateral haircut and guarantee substitution; guarantee assigned 20% bank risk
    addon=amount*.25 if risk=='Derivative CCR' else 0
    ex.append([f'EX{len(ex)+1:03}',pid,p.category,risk,rating,amount,undrawn,ccf,addon,collateral,.2 if collateral else 0,guarantee,.2,pd0,lgd,max(1,min(5,p.contract_months/12)),int(default),int(trading),source,'STRUCTURA Senior' if risk=='Securitisation' else ''])
for p in pos[pos.side=='A'].itertuples():
    c=p.category; amt=p.balance_inr_m
    if c=='Cash and central bank':add(p,'Cash',amt-30 if p.position_id=='P001' else amt)
    elif c=='Government securities':add(p,'Sovereign',amt)
    elif c=='Corporate bonds':
        if p.position_id=='P009':add(p,'Securitisation',30);add(p,'Corporate',amt-30,trading=True)
        else:add(p,'Corporate',amt)
    elif c=='Retail loans':
        if p.position_id=='P013':add(p,'Mortgage',amt*.6);add(p,'Retail',amt*.4)
        else:add(p,'Retail',amt)
    elif c=='Corporate loans':
        if p.position_id=='P017':add(p,'CRE',amt*.25);add(p,'Corporate',amt*.75)
        else:add(p,'Corporate',amt)
    elif c=='SME loans':
        if p.position_id=='P021':add(p,'Defaulted',amt*.1,default=True);add(p,'SME',amt*.9)
        else:add(p,'SME',amt)
    elif c=='Interbank placements':add(p,'Bank',amt)
    else:add(p,'Derivative CCR',amt)
cols=['exposure_id','position_id','source_category','risk_class','rating','drawn_inr_m','undrawn_inr_m','ccf','pfe_inr_m','collateral_inr_m','haircut','guarantee_inr_m','guarantor_rw','pd','lgd','maturity_y','defaulted','trading_flag','source_loan_id','securitisation_link']
e=save('credit_exposure_inventory',pd.DataFrame(ex,columns=cols));tab('Credit inputs',e)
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
calc=save('credit_risk_rwa',calc)
cr=float(calc.credit_rwa.sum()); exposure=float(calc.ead.sum());el=float(calc.el.sum())
# market: sensitivities signed INR m per unit, volatility in same units; equ/commodity derivative underlying allocations illustrative
mk=save('market_risk_exposures',pd.DataFrame([
 ['IR','Interest rate',-.085,4.5,'bp'],['FX','FX',38,.006,'decimal FX return'],
 ['EQ','Equity',45,.014,'decimal return'],['CO','Commodity',22,.019,'decimal return'],
 ['CS','Trading issuer spread',-.032,6,'bp']],columns=['factor_id','factor','sensitivity','daily_vol','shock_unit']))
corr=np.array([[1,.15,.1,.1,.35],[.15,1,.25,.2,.1],[.1,.25,1,.3,.25],[.1,.2,.3,1,.15],[.35,.1,.25,.15,1]])
save('market_correlation',pd.DataFrame(corr,index=mk.factor_id,columns=mk.factor_id).reset_index());tab('Market factors',mk);tab('Market correlation',pd.read_csv(P/'market_correlation.csv'))
v=mk.sensitivity.to_numpy()*mk.daily_vol.to_numpy();sd=float(np.sqrt(v@corr@v));h=10;z=ndtri(.975);es=sd*np.sqrt(h)*math.exp(-z*z/2)/math.sqrt(2*math.pi)/.025
var=sd*np.sqrt(h)*ndtri(.99);mc_charge=1.5*es;mr=12.5*mc_charge
save('expected_market_risk_results',pd.DataFrame([dict(daily_sd=sd,var_99_10d=var,es_975_10d=es,capital_charge=mc_charge,market_rwa=mr)]))
# 10-year synthetic loss history; no empirical calibration
events=[]
for year in range(2017,2027):
    for j in range(int(rng.poisson(12))):
        gross=float(rng.lognormal(-.5,.85)); rec=gross*float(rng.uniform(0,.25))
        events.append([f'OP{len(events)+1:04}',year,['Fraud','Processing','IT','Conduct'][j%4],gross,rec,gross-rec])
op=save('operational_loss_events',pd.DataFrame(events,columns=['event_id','year','event_type','gross_loss','recovery','net_loss']));tab('Operational events',op)
annual=op.groupby('year').agg(event_count=('event_id','size'),net_loss=('net_loss','sum')).reindex(range(2017,2027),fill_value=0).reset_index()
annual=save('operational_loss_years',annual);tab('Operational years',annual)
bi=save('business_indicator_inputs',pd.DataFrame([[2024,340,45,65,45,20,10],[2025,370,44,70,48,23,13],[2026,395.987528044,46,75,52,25,15]],columns=['year','net_interest','dividend_income','fee_income','fee_expense','other_income','other_expense']))
# simplified assumed asset cap not binding; FC separately assumed 8/10/12
bi['financial_component']=[8,10,12];bi=save('business_indicator_inputs',bi);tab('BI inputs',bi)
bi['ildc']=bi.net_interest.abs()+bi.dividend_income;bi['sc']=bi[['fee_income','fee_expense']].max(axis=1)+bi[['other_income','other_expense']].max(axis=1);bi['bi']=bi.ildc+bi.sc+bi.financial_component
BI=bi.bi.mean();bic=.12*BI;lc=15*annual.net_loss.mean();ilm=math.log(math.e-1+(lc/bic)**.8);orc=bic;orr=12.5*orc
save('operational_risk_rwa',pd.DataFrame([dict(bi=BI,bic=bic,lc=lc,illustrative_ilm=ilm,applied_ilm=1,capital_charge=orc,rwa=orr)]))
rwa=cr+mr+orr;levexp=10000-30+float(calc.converted_commitment.sum()+calc.pfe_inr_m.sum())
def metrics(c,a,t,credit,market,oper,assets=10000,lev=levexp):
    R=credit+market+oper;T=c+a+t
    if R<=0 or assets<=0 or lev<=0: raise ValueError('INVALID_DENOMINATOR')
    req=max((.055+.025)*R-c,(.07+.025)*R-(c+a),(.09+.025)*R-T,.035*lev-(c+a))
    return dict(cet1=c,at1=a,tier2=t,tier1=c+a,total_capital=T,credit_rwa=credit,market_rwa=market,operational_rwa=oper,total_rwa=R,cet1_ratio=c/R,tier1_ratio=(c+a)/R,total_ratio=T/R,rwa_density=R/assets,leverage_ratio=(c+a)/lev,headroom=-req,shortfall=max(0,req),absorption_capacity=max(0,-req))
base=metrics(cet1,at1,tier2,cr,mr,orr)
save('expected_calculation_results',pd.DataFrame(base.items(),columns=['metric','value']))
# scenario input losses are incremental above already absorbed provisioning, no tax credit on standalone stress losses
scenarios=[
 ('Base',1,1,1,1,0,0,0,0,0,0,0,0),('Economic recession',1.5,1.5,1.5,1.1,0,8,5,40,0,0,.08,.10),
 ('Severe recession',2.5,2.2,2.3,1.3,0,25,15,100,0,0,.2,.25),('Corporate default surge',2.6,1,1,1,0,0,0,0,0,0,.10,0),
 ('Retail default surge',1,2.8,1,1,0,0,0,0,0,0,.08,0),('SME deterioration',1,1,3,1.1,0,0,0,0,0,0,.10,0),
 ('Mortgage downturn',1,2,1,1.3,0,0,0,0,0,0,.07,0),('Higher LGD',1,1,1,1.5,0,0,0,0,0,0,.03,0),
 ('Ratings downgrade',1,1,1,1,0,0,0,0,0,0,.15,0),('Risk weight inflation',1,1,1,1,0,0,0,0,0,0,.25,0),
 ('Rates up',1,1,1,1,100,0,0,10,0,0,0,.10),('Rates down',1,1,1,1,-100,0,0,15,0,0,0,.05),
 ('Equity crash',1,1,1,1,0,22,0,0,0,0,0,.3),('Currency depreciation',1,1,1,1,0,14,0,0,0,0,0,.15),
 ('Operational event',1,1,1,1,0,0,95,0,0,0,0,0),('Securitisation impairment',1,1,1,1,0,0,0,0,0,0,0,0),
 ('Funding stress',1,1,1,1,0,0,0,55,0,0,0,.05),('Profitability decline',1,1,1,1,0,0,0,80,0,0,0,0),
 ('Excess dividends',1,1,1,1,0,0,0,0,140,0,0,0),('Capital redemption',1,1,1,1,0,0,0,0,0,150,0,0),
 ('Combined adverse',2.8,2.5,3,1.5,150,45,70,110,50,100,.35,.5)]
scols=['scenario','corporate_pd_mult','retail_pd_mult','sme_pd_mult','lgd_mult','rate_bp','other_market_loss','op_loss','profit_reduction','dividends','t2_redemption','credit_rwa_inflation','market_rwa_inflation']
s=save('stress_scenarios',pd.DataFrame(scenarios,columns=scols));s['securitisation_loss']=np.where(s.scenario=='Securitisation impairment',18,np.where(s.scenario=='Combined adverse',10,0));s=save('stress_scenarios',s);tab('Stress inputs',s)
group=np.where(calc.risk_class.isin(['Corporate','CRE']),'corporate',np.where(calc.risk_class.isin(['Retail','Mortgage']),'retail',np.where(calc.risk_class=='SME','sme','other')))
st=[];sdeta=[]
for rr in s.itertuples():
    multipliers=np.select([group=='corporate',group=='retail',group=='sme'],[rr.corporate_pd_mult,rr.retail_pd_mult,rr.sme_pd_mult],default=1)
    stressed=np.minimum(1,calc.pd*multipliers)*np.minimum(1,calc.lgd*rr.lgd_mult)*calc.ead
    stressed=np.where(calc.trading_flag==1,0,stressed)
    delta=stressed-calc.el
    loss=float(delta.sum());rate_loss=-float(mk.sensitivity.iloc[0])*rr.rate_bp
    capital_loss=loss+rate_loss+rr.other_market_loss+rr.op_loss+rr.profit_reduction+rr.dividends+rr.securitisation_loss
    mm=metrics(cet1-capital_loss,at1,tier2-rr.t2_redemption,cr*(1+rr.credit_rwa_inflation),mr*(1+rr.market_rwa_inflation),orr)
    st.append(dict(scenario=rr.scenario,incremental_credit_loss=loss,rate_loss=rate_loss,total_cet1_loss=capital_loss,**mm))
    for j,x in enumerate(delta):sdeta.append([rr.scenario,calc.exposure_id.iloc[j],float(stressed[j]),float(x)])
st=save('expected_stress_results',pd.DataFrame(st));save('stress_credit_detail',pd.DataFrame(sdeta,columns=['scenario','exposure_id','stressed_el','incremental_el']))
# annual projections: PBT before impairment calibrated as hypothetical, tax only positive; no double charging
drivers=save('projection_assumptions',pd.DataFrame([['Base',.07,.08,.08,.08,200,.04,.35,0,0,0],['Optimistic',.10,.12,.10,.11,230,.025,.40,0,0,0],['Adverse',.025,.015,.10,.02,130,.10,.10,50,0,30]],columns=['case','asset_growth','loan_growth','credit_rwa_growth','other_rwa_growth','preimpairment_profit_y1','impairment_rate_on_loans','payout','annual_common_issue','annual_at1_issue','annual_t2_redeem']))
tab('Projection drivers',drivers)
proj=[]
for d in drivers.itertuples():
    A=10000.;L=5800.;C=cet1;AA=at1;T=tier2;CR=cr;MR=mr;OR=orr;equity=900.;re=250.
    for yr in range(1,6):
        openc=C;opening=equity;openre=re;A*=1+d.asset_growth;L*=1+d.loan_growth
        ppi=d.preimpairment_profit_y1*(1+d.asset_growth)**(yr-1);imp=L*d.impairment_rate_on_loans; pbt=ppi-imp;tax=max(pbt,0)*.25; net=pbt-tax;div=max(net,0)*d.payout;ret=net-div;equity+=ret+d.annual_common_issue;re+=ret;C+=ret+d.annual_common_issue;AA+=d.annual_at1_issue;redeem=min(T,d.annual_t2_redeem);T-=redeem;CR*=1+d.credit_rwa_growth;MR*=1+d.other_rwa_growth;OR*=1+d.other_rwa_growth
        m=metrics(C,AA,T,CR,MR,OR,A,levexp*A/10000)
        proj.append(dict(case=d.case,year=yr,assets=A,loans=L,opening_equity=opening,preimpairment_profit=ppi,impairment=imp,pbt=pbt,tax=tax,net_profit=net,dividend=div,retained=ret,opening_retained_earnings=openre,closing_retained_earnings=re,common_issue=d.annual_common_issue,at1_issue=d.annual_at1_issue,t2_redeem=redeem,closing_equity=equity,opening_cet1=openc,**m))
proj=save('capital_projections',pd.DataFrame(proj))
# hypothetical instant actions, cost hits CET1; no actual recommendations
ac=save('optimisation_inputs',pd.DataFrame([
 ['Retain earnings',50,0,0,0,0],['Restrict dividends',30,0,0,0,0],['Common issuance',150,0,0,0,5],['AT1 issuance',0,100,0,0,3],['Portfolio rebalance',0,0,0,350,12],['RWA reduction',0,0,0,500,18],['Collateral enhancement',0,0,0,160,4],['Guarantee / CRM',0,0,0,200,6],['Securitisation',0,0,0,300,20],['Lending mix change',0,0,0,250,10]],columns=['action','cet1_add','at1_add','tier2_add','credit_rwa_reduction','oneoff_cost']))
opt=[]
for x in ac.itertuples():
    opt.append(dict(action=x.action,oneoff_cost=x.oneoff_cost,**metrics(cet1+x.cet1_add-x.oneoff_cost,at1+x.at1_add,tier2+x.tier2_add,cr-x.credit_rwa_reduction,mr,orr)))
opt=save('expected_optimisation_results',pd.DataFrame(opt));tab('Optimisation inputs',ac)
# Monte Carlo correlated shocks; defaults conditionally independent within equal obligors per cohort
R=np.array([[1,.30,.15,-.45,.55],[.30,1,.15,-.25,.30],[.15,.15,1,-.15,.20],[-.45,-.25,-.15,1,-.40],[.55,.30,.20,-.40,1]])
factors=['Credit adversity','Market loss','Operational severity','Earnings','Migration']
save('simulation_correlation',pd.DataFrame(R,index=factors,columns=factors).rename_axis('factor').reset_index())
N=30000;g=np.random.default_rng(SEED);Z=g.standard_normal((N,5))@np.linalg.cholesky(R).T
loss=np.zeros(N)
for r in calc.itertuples():
    if r.trading_flag or r.pd==0: continue
    pcond=np.ones(N) if r.pd==1 else ndtr((ndtri(r.pd)+np.sqrt(.18)*Z[:,0])/np.sqrt(.82))
    n=40;defaults=g.binomial(n,pcond);loss+=r.ead*r.lgd*defaults/n
market=sd*np.sqrt(252)*Z[:,1];counts=g.poisson(annual.event_count.mean(),N);amount=np.zeros(N)
for j in range(int(counts.max())):amount+=np.where(counts>j,g.lognormal(-.5,.85,N)*.875,0)
oper=amount*np.exp(.25*Z[:,2]-.5*.25**2);earn=200+45*Z[:,3];pbt=earn-loss-market-oper;tax=np.maximum(pbt,0)*.25;net=pbt-tax
C=cet1+net;CR=cr*np.clip(1+.08*Z[:,4],.65,1.5);MR=mr*np.clip(1+.12*Z[:,1],.65,1.7);OR=np.full(N,orr);RW=CR+MR+OR
short=np.maximum.reduce([np.zeros(N),.08*RW-C,.095*RW-(C+at1),.115*RW-(C+at1+tier2),np.full(N,.035*levexp)-(C+at1)])
paths=save('monte_carlo_outputs',pd.DataFrame(dict(path_id=np.arange(1,N+1),credit_factor=Z[:,0],market_factor=Z[:,1],op_factor=Z[:,2],earnings_factor=Z[:,3],migration_factor=Z[:,4],credit_loss=loss,market_loss=market,op_loss=oper,preimpairment_earnings=earn,pbt=pbt,tax=tax,net_profit=net,cet1=C,credit_rwa=CR,market_rwa=MR,op_rwa=OR,total_rwa=RW,cet1_ratio=C/RW,tier1_ratio=(C+at1)/RW,total_ratio=(C+at1+tier2)/RW,shortfall=short)))
summary=[]
for col in ['credit_loss','market_loss','op_loss','cet1','total_rwa','cet1_ratio','tier1_ratio','total_ratio','shortfall']:
    x=paths[col];summary.append([col,float(x.mean()),float(x.std(ddof=1)),*np.quantile(x,[.01,.05,.5,.95,.99])])
summ=save('simulation_summary',pd.DataFrame(summary,columns=['metric','mean','sd','p01','p05','p50','p95','p99']));tab('Simulation distribution',summ,'output')
prob=float((short>0).mean());stat=save('simulation_breaches',pd.DataFrame([['any buffered threshold or leverage',prob,math.sqrt(prob*(1-prob)/N),short.mean(),short[short>0].mean() if (short>0).any() else 0]],columns=['threshold','breach_probability','binomial_se','unconditional_shortfall','conditional_shortfall']));tab('Simulation breaches',stat,'output')
tab('Simulation correlation',pd.read_csv(P/'simulation_correlation.csv'))
# formula-driven workbook builds; Excel B5 header, data at row 6
rows('Capital bridge',['Metric','INR m'],[['Accounting equity',"=SUMIF('Balance sheet'!B6:B23,\"E\",'Balance sheet'!D6:D23)"],['CET1 gross',"=SUM('Capital inputs'!D6:D8)"],['Deductions',"=SUM('Capital inputs'!E9:E10)"],['CET1','=C7-C8'],['AT1',"='Capital inputs'!D11-'Capital inputs'!E11"],['Tier 2',"='Capital inputs'!D12-'Capital inputs'!E12"],['Tier 1','=C9+C10'],['Total capital','=C12+C11'],['Common equity residual','=C6-C7']])
rows('EAD build',['Exposure','Drawn','Undrawn','CCF','PFE','Converted','EAD'],[[f"='Credit inputs'!B{i}",f"='Credit inputs'!G{i}",f"='Credit inputs'!H{i}",f"='Credit inputs'!I{i}",f"='Credit inputs'!J{i}",f'=D{i}*E{i}',f'=C{i}+G{i}+F{i}'] for i in range(6,6+len(e))])
rows('CRM build',['Exposure','EAD','Collateral','Haircut','Guarantee','Eligible collateral','Guarantee used','Residual EAD'],[[f"='EAD build'!B{i}",f"='EAD build'!H{i}",f"='Credit inputs'!K{i}",f"='Credit inputs'!L{i}",f"='Credit inputs'!M{i}",f'=MIN(C{i},D{i}*(1-E{i}))',f'=MIN(C{i}-G{i},F{i})',f'=C{i}-G{i}-H{i}'] for i in range(6,6+len(e))])
rows('Standardised RWA',['Exposure','Risk class','Residual EAD','Guarantee used','RW','Guarantee RW','Trading flag','RWA'],[[f"='Credit inputs'!B{i}",f"='Credit inputs'!E{i}",f"='CRM build'!I{i}",f"='CRM build'!H{i}",f"='Risk weights'!C{6+list(riskmap).index(r.risk_class)}",f"='Credit inputs'!N{i}",f"='Credit inputs'!S{i}",f'=IF(H{i}=1,0,D{i}*F{i}+E{i}*G{i})'] for i,r in enumerate(calc.itertuples(),6)])
rows('Expected loss',['Exposure','EAD','PD','LGD','Trading','EL'],[[f"='Credit inputs'!B{i}",f"='EAD build'!H{i}",f"='Credit inputs'!O{i}",f"='Credit inputs'!P{i}",f"='Credit inputs'!S{i}",f'=IF(F{i}=1,0,C{i}*D{i}*E{i})'] for i in range(6,6+len(e))])
rows('IRB comparison',['Exposure','Class','PD','LGD','Maturity','EAD','K reference','IRB RWA'],[[r.exposure_id,r.risk_class,r.pd,r.lgd,r.maturity_y,r.ead,r.irb_k,f'=H{i}*G{i}*{ar("rw_multiplier_cap")}'] for i,r in enumerate(calc[calc.irb_k.notna()].itertuples(),6)])
# aggregation views
end=5+len(e)
rows('Credit by class',['Class','Drawn','EAD','RWA','EL'],[[k,f'=SUMIF(\'Credit inputs\'!E6:E{end},B{i},\'Credit inputs\'!G6:G{end})',f'=SUMIF(\'Standardised RWA\'!C6:C{end},B{i},\'EAD build\'!H6:H{end})',f'=SUMIF(\'Standardised RWA\'!C6:C{end},B{i},\'Standardised RWA\'!I6:I{end})',f'=SUMIF(\'Standardised RWA\'!C6:C{end},B{i},\'Expected loss\'!G6:G{end})'] for i,k in enumerate(riskmap,6)])
rows('Securitisation',['Tranche','Attachment','Detachment','Book holding','RW','RWA'],[['Senior',float(tr.loc['Senior','attachment']),float(tr.loc['Senior','detachment']),30,riskmap['Securitisation'],'=E6*F6']])
rows('Market covariance',['Factor','Scaled sensitivity','Cov contribution'],[[r.factor_id,f"='Market factors'!D{i}*'Market factors'!E{i}",'='+ '+'.join(f"C{i}*C{j}*'Market correlation'!{chr(67+j-6)}{i}" for j in range(6,11))] for i,r in enumerate(mk.itertuples(),6)])
rows('Market charge',['Metric','Value'],[['Daily variance','=SUM(\'Market covariance\'!D6:D10)'],['Daily volatility','=SQRT(C6)'],['10d 99% VaR',f'=C7*SQRT({ar("market_horizon_days")})*{ndtri(.99)}'],['10d 97.5% ES',f'=C7*SQRT({ar("market_horizon_days")})*{math.exp(-z*z/2)/math.sqrt(2*math.pi)/.025}'],['Market charge',f'=C9*{ar("market_charge_multiplier")}'],['Market RWA',f'=C10*{ar("rw_multiplier_cap")}']])
rows('Business indicator',['Year','ILDC','SC','FC','BI'],[[f"='BI inputs'!B{i}",f"=ABS('BI inputs'!C{i})+'BI inputs'!D{i}",f"=MAX('BI inputs'!E{i},'BI inputs'!F{i})+MAX('BI inputs'!G{i},'BI inputs'!H{i})",f"='BI inputs'!I{i}",f'=SUM(C{i}:E{i})'] for i in range(6,9)])
rows('Operational capital',['Metric','Value'],[['BI',"=AVERAGE('Business indicator'!F6:F8)"],['BIC',f'=C6*{ar("op_coefficient")}'],['LC',"=15*AVERAGE('Operational years'!D6:D15)"],['Illustrative ILM','=LN(EXP(1)-1+(C8/C7)^0.8)'],['Applied ILM',f'={ar("ilm_base")}'],['Capital charge','=C7*C10'],['Operational RWA',f'=C11*{ar("rw_multiplier_cap")}']])
rows('RWA total',['Risk','INR m'],[['Credit',f"=SUM('Standardised RWA'!I6:I{end})"],['Market',"='Market charge'!C11"],['Operational',"='Operational capital'!C12"],['Total','=SUM(C6:C8)']])
rows('Leverage exposure',['Metric','INR m'],[['Assets',"=SUMIF('Balance sheet'!B6:B23,\"A\",'Balance sheet'!D6:D23)"],['Deducted assets',"='Capital bridge'!C8"],['Converted commitments',f"=SUM('EAD build'!G6:G{end})"],['Potential future exposure',f"=SUM('EAD build'!F6:F{end})"],['Exposure proxy','=C6-C7+C8+C9']])
rows('Capital ratios',['Metric','Value'],[['CET1 ratio',"='Capital bridge'!C9/'RWA total'!C9"],['Tier 1 ratio',"='Capital bridge'!C12/'RWA total'!C9"],['Total ratio',"='Capital bridge'!C13/'RWA total'!C9"],['RWA density',"='RWA total'!C9/'Leverage exposure'!C6"],['Leverage ratio',"='Capital bridge'!C12/'Leverage exposure'!C10"]])
rows('Capital thresholds',['Measure','Minimum','Buffer','Target','Capital','Denominator','Headroom'],[[k,f'={ar(x)}',f'={ar("ccb")}+{ar("ccyb")}' if j<3 else 0,f'=C{i}+D{i}',f"='Capital bridge'!C{y}",f"='RWA total'!C9" if j<3 else "='Leverage exposure'!C10",f'=F{i}-E{i}*G{i}'] for j,(k,x,y) in enumerate([('CET1','cet1_min',9),('Tier 1','tier1_min',12),('Total','total_min',13),('Leverage','leverage_min',12)]) for i in [6+j]])
rows('Capital headroom',['Metric','Value'],[['Binding headroom',"=MIN('Capital thresholds'!H6:H9)"],['Common restoration at fixed RWA','=MAX(0,-C6)'],['Absorption capacity','=MAX(0,C6)']])
# stress credit detail formula build per scenario/exposure, precise by source
stressrows=[]
for si,rr in enumerate(s.itertuples(),6):
 for ei,x in enumerate(calc.itertuples(),6):
    ri=6+len(stressrows); mult={'corporate':'C','retail':'D','sme':'E'}.get(group[ei-6]);mf=f"'Stress inputs'!{mult}{si}" if mult else '1'
    stressrows.append([rr.scenario,x.exposure_id,f"='EAD build'!H{ei}",f"='Credit inputs'!O{ei}",f"='Credit inputs'!P{ei}",f"=MIN(1,E{ri}*{mf})",f"=MIN(1,F{ri}*'Stress inputs'!F{si})",f"=IF('Credit inputs'!S{ei}=1,0,D{ri}*G{ri}*H{ri})",f"='Expected loss'!G{ei}",f'=I{ri}-J{ri}'])
rows('Stress credit build',['Scenario','Exposure','EAD','PD','LGD','Stress PD','Stress LGD','Stress EL','Base EL','Incremental EL'],stressrows)
srend=5+len(stressrows)
sr=[]
for i,r in enumerate(s.itertuples(),6):
 sr.append([r.scenario,f'=SUMIF(\'Stress credit build\'!B6:B{srend},B{i},\'Stress credit build\'!K6:K{srend})',f"=-'Market factors'!D6*'Stress inputs'!G{i}",f"=C{i}+D{i}+SUM('Stress inputs'!H{i}:K{i})+'Stress inputs'!O{i}",f"='Capital bridge'!C9-E{i}",f"='Capital bridge'!C10",f"='Capital bridge'!C11-'Stress inputs'!L{i}",f"='RWA total'!C6*(1+'Stress inputs'!M{i})",f"='RWA total'!C7*(1+'Stress inputs'!N{i})","='RWA total'!C8",f'=SUM(I{i}:K{i})',f'=F{i}/L{i}',f'=(F{i}+G{i}+H{i})/L{i}',f'=MAX(0,({ar("cet1_min")}+{ar("ccb")}+{ar("ccyb")})*L{i}-F{i},({ar("tier1_min")}+{ar("ccb")}+{ar("ccyb")})*L{i}-F{i}-G{i},({ar("total_min")}+{ar("ccb")}+{ar("ccyb")})*L{i}-F{i}-G{i}-H{i},{ar("leverage_min")}*\'Leverage exposure\'!C10-F{i}-G{i})'])
rows('Stress results',['Scenario','Credit loss','Rate loss','CET1 loss','CET1','AT1','T2','Credit RWA','Market RWA','Op RWA','RWA','CET1 ratio','Total ratio','Restoration'],sr)
# one forecast build all 3 named projections explicitly requested; user specifies comparative outputs
pr=[]
for i,r in enumerate(proj.itertuples(),6):
 drow=6+list(drivers.case).index(r.case); first=r.year==1; prev=i-1
 pr.append([r.case,r.year,f'=10000*(1+\'Projection drivers\'!C{drow})' if first else f'=D{prev}*(1+\'Projection drivers\'!C{drow})',f'=5800*(1+\'Projection drivers\'!D{drow})' if first else f'=E{prev}*(1+\'Projection drivers\'!D{drow})',f"='Projection drivers'!G{drow}*(1+'Projection drivers'!C{drow})^(C{i}-1)",f"=E{i}*'Projection drivers'!H{drow}",f'=F{i}-G{i}',f'=MAX(0,H{i})*{ar("tax")}',f'=H{i}-I{i}',f"=MAX(0,J{i})*'Projection drivers'!I{drow}",f'=J{i}-K{i}',f"='Projection drivers'!J{drow}",f"='Projection drivers'!K{drow}",f"=MIN({'\'Capital bridge\'!C11' if first else 'S'+str(prev)},'Projection drivers'!L{drow})",f"={'\'Capital bridge\'!C6' if first else 'P'+str(prev)}+L{i}+M{i}",f"={'\'Capital bridge\'!C9' if first else 'Q'+str(prev)}+L{i}+M{i}",f"={'\'Capital bridge\'!C10' if first else 'R'+str(prev)}+N{i}",f"={'\'Capital bridge\'!C11' if first else 'S'+str(prev)}-O{i}",f"={'\'RWA total\'!C6' if first else 'T'+str(prev)}*(1+'Projection drivers'!E{drow})",f"={'\'RWA total\'!C7' if first else 'U'+str(prev)}*(1+'Projection drivers'!F{drow})",f"={'\'RWA total\'!C8' if first else 'V'+str(prev)}*(1+'Projection drivers'!F{drow})",f'=SUM(T{i}:V{i})',f'=Q{i}/W{i}',f'=SUM(Q{i}:S{i})/W{i}'])
rows('Projection build',['Case','Year','Assets','Loans','Pre-imp profit','Impairment','PBT','Tax','Net profit','Dividend','Retained','Common issue','AT1 issue','T2 redemption','Equity','CET1','AT1','T2','Credit RWA','Market RWA','Op RWA','RWA','CET1 ratio','Total ratio'],pr)
# optimisation workbook
orows=[]
for i,r in enumerate(ac.itertuples(),6):
 orows.append([r.action,f"='Capital bridge'!C9+'Optimisation inputs'!C{i}-'Optimisation inputs'!G{i}",f"='Capital bridge'!C10+'Optimisation inputs'!D{i}",f"='Capital bridge'!C11+'Optimisation inputs'!E{i}",f"='RWA total'!C9-'Optimisation inputs'!F{i}",f'=C{i}/F{i}',f'=SUM(C{i}:E{i})/F{i}',f"='Optimisation inputs'!G{i}"])
rows('Optimisation results',['Action','CET1','AT1','T2','RWA','CET1 ratio','Total ratio','Cost'],orows)
# additional useful views
tab('Forecast comparison',proj[['case','year','closing_equity','cet1','total_capital','total_rwa','cet1_ratio','total_ratio','shortfall']],'output')
tab('Stress comparison',st[['scenario','cet1','total_rwa','cet1_ratio','tier1_ratio','total_ratio','shortfall']],'output')
tab('IRB parameters',pd.DataFrame([['PD floor',.0005],['confidence',.999],['min maturity',1],['max maturity',5],['scope','corporate, SME, banks; no SME size adjustment; no add-on']],columns=['parameter','value']))
tab('Source loan links',loan.reset_index()[loan.reset_index().loan_id.isin(calc.source_loan_id)][['loan_id','facility_id','borrower_id','rating','annual_pd','lgd','principal_inr_m']])
tab('Capital instruments',pd.DataFrame([['AT1',100,'Perpetual','hypothetical eligibility; discretionary coupons; trigger terms required'],['T2',150,'10 years','hypothetical eligibility; amortisation in final five years not modelled'],['Ordinary debt',600,'mixed','not capital']],columns=['instrument','amount','term','eligibility']))
rows('Loss waterfall',['Illustrative loss','CET1 used','AT1 used','T2 used','Uncovered'],[[x,f'=MIN(B{i},\'Capital bridge\'!C9)',f'=MIN(MAX(0,B{i}-C{i}),\'Capital bridge\'!C10)',f'=MIN(MAX(0,B{i}-C{i}-D{i}),\'Capital bridge\'!C11)',f'=MAX(0,B{i}-SUM(C{i}:E{i}))'] for i,x in enumerate([0,100,870,900,970,1120,1300],6)])
tab('Simulation configuration',pd.DataFrame([['paths',N],['seed',SEED],['cohort obligors',40],['asset corr',.18],['annual earnings mean',200],['annual earnings sd',45],['migration sd',.08],['operational severity log mean',-.5],['operational severity log sd',.85]],columns=['parameter','value']))
rows('Checks',['Reconciliation','Residual'],[['Assets minus liabilities and equity',"='Leverage exposure'!C6-SUMIF('Balance sheet'!B6:B23,\"L\",'Balance sheet'!D6:D23)-'Capital bridge'!C6"],['Drawn plus deductions minus assets',f"=SUM('Credit inputs'!G6:G{end})+'Capital bridge'!C8-'Leverage exposure'!C6"],['Eligible capital bridge',"='Capital bridge'!C13-'Capital bridge'!C9-'Capital bridge'!C10-'Capital bridge'!C11"],['RWA bridge',"='RWA total'!C9-SUM('RWA total'!C6:C8)"],['Base credit expected vs build',f"='RWA total'!C6-{cr:.12f}"]])
rows('Overview',['Measure','Value','Unit'],[['Book assets',"='Leverage exposure'!C6",'INR m'],['Accounting equity',"='Capital bridge'!C6",'INR m'],['CET1',"='Capital bridge'!C9",'INR m'],['Tier 1',"='Capital bridge'!C12",'INR m'],['Total eligible capital',"='Capital bridge'!C13",'INR m'],['Credit RWA',"='RWA total'!C6",'INR m'],['Market RWA',"='RWA total'!C7",'INR m'],['Operational RWA',"='RWA total'!C8",'INR m'],['Total RWA',"='RWA total'!C9",'INR m'],['CET1 ratio',"='Capital ratios'!C6",'decimal'],['Tier 1 ratio',"='Capital ratios'!C7",'decimal'],['Total ratio',"='Capital ratios'!C8",'decimal'],['Leverage ratio',"='Capital ratios'!C10",'decimal'],['Capital headroom',"='Capital headroom'!C6",'INR m'],['Restoration',"='Capital headroom'!C7",'INR m']],'output')
# tests: independently calculable exposure rows, stress reconciliation, projection, input cases
tests=[]
def test(group,inputs,formula,expected,tol=1e-8,error=''):
    tests.append([f'CAP{len(tests)+1:04}',group,json.dumps(inputs,separators=(',',':'),default=str),formula,expected,tol,error,'',''])
for r in calc.itertuples():
 i=dict(id=r.exposure_id,drawn=r.drawn_inr_m,undrawn=r.undrawn_inr_m,ccf=r.ccf,pfe=r.pfe_inr_m,collateral=r.collateral_inr_m,haircut=r.haircut,guarantee=r.guarantee_inr_m,guarantor_rw=r.guarantor_rw,rw=r.risk_weight,pd=r.pd,lgd=r.lgd,trading=r.trading_flag)
 for form,expected in [('undrawn*ccf',r.converted_commitment),('drawn+undrawn*ccf+pfe',r.ead),('min(EAD,collateral*(1-haircut))',r.eligible_collateral),('min(EAD-eligible collateral,guarantee)',r.guarantee_used),('EAD-eligible collateral-guarantee used',r.unsecured_ead),('if trading 0 else residual*rw+guarantee used*guarantor_rw',r.credit_rwa),('if trading 0 else EAD*PD*LGD',r.el)]:test('Exposure',i,form,expected)
 if pd.notna(r.irb_rwa):test('IRB',dict(i,maturity=r.maturity_y),'corporate IRB-style 12.5*K*EAD',r.irb_rwa,1e-6)
for r in st.itertuples():
 i=s[s.scenario==r.scenario].iloc[0].to_dict()
 for f,x in [('sum incremental EL',r.incremental_credit_loss),('CET1 after losses',r.cet1),('Tier 2 after redemption',r.tier2),('credit RWA',r.credit_rwa),('market RWA',r.market_rwa),('operational RWA',r.operational_rwa),('RWA sum',r.total_rwa),('CET1/RWA',r.cet1_ratio),('Tier1/RWA',r.tier1_ratio),('total capital/RWA',r.total_ratio),('common restoration at fixed denominators',r.shortfall)]:test('Stress',i,f,x,1e-6)
for r in proj.itertuples():
 i={'case':r.case,'year':r.year}
 for f,x in [('assets rollforward',r.assets),('loans rollforward',r.loans),('PBT',r.pbt),('tax',r.tax),('retained',r.retained),('closing equity',r.closing_equity),('CET1',r.cet1),('total RWA',r.total_rwa),('total ratio',r.total_ratio),('shortfall',r.shortfall)]:test('Projection',i,f,x,1e-6)
for r in opt.itertuples():
 for f,x in [('CET1',r.cet1),('RWA',r.total_rwa),('total ratio',r.total_ratio),('shortfall',r.shortfall)]:test('Action',{'action':r.action},f,x,1e-6)
for k,v0 in base.items():test('Capital base',{'CET1':cet1,'AT1':at1,'T2':tier2,'credit':cr,'market':mr,'operational':orr,'lev':levexp},k,v0,1e-6)
for p0,l,m0,ead0 in [(0,.4,2,100),(1,.4,2,100),(.1,-.1,2,100),(.1,1.1,2,100),(.1,.4,.5,100),(.1,.4,6,100),(.1,.4,2,-1)]:
 try:irb(p0,l,m0,ead0);raise AssertionError('invalid accepted')
 except ValueError:test('Invalid IRB',dict(pd=p0,lgd=l,m=m0,ead=ead0),'reject invalid domain','',0,'INVALID_IRB_INPUT')
for p0,l,m0,ead0 in [(.00001,.4,1,100),(.01,0,2,100),(.01,1,5,100),(.1,.4,2,0),(.1,.4,5,100)]:
 test('IRB boundary',dict(pd=p0,lgd=l,m=m0,ead=ead0),'corporate IRB-style',irb(p0,l,m0,ead0)[3],1e-6)
for val in [0,-1]:
 test('Invalid denominator',{'RWA':val},'reject nonpositive RWA','',0,'INVALID_DENOMINATOR')
for x in [0,100,870,900,970,1120,1300]:
 test('Loss allocation',{'loss':x,'capital':1120},'max(0,loss-capital)',max(0,x-1120))
for label,x in [('balance residual',balance[balance.side=='A'].balance_inr_m.sum()-balance[balance.side!='A'].balance_inr_m.sum()),('drawn bridge',calc.drawn_inr_m.sum()+30-10000),('market VaR',var),('market ES',es),('BIC',bic),('ILM sensitivity',ilm),('OP RWA',orr)]:test('Reconciliation',{'metric':label},label,x,1e-6)
# MC fixed seed reproducibility vs independent statistical criteria
test('Simulation',{'seed':SEED,'n':N},'path count',N,0)
test('Simulation',{'seed':SEED,'n':N},'breach probability; independent runs accept within 4 standard errors',prob,max(.001,4*math.sqrt(2*prob*(1-prob)/N)))
test('Simulation',{'seed':SEED,'n':N},'mean credit loss; independent runs within 4 combined standard errors',loss.mean(),4*loss.std(ddof=1)*math.sqrt(2/N))
test('Simulation',{'seed':SEED,'n':N},'unconditional expected shortfall',short.mean(),4*short.std(ddof=1)*math.sqrt(2/N))
validation=save('validation_cases',pd.DataFrame(tests,columns=['test_id','group','inputs_json','formula','expected','absolute_tolerance','expected_error','application_actual','application_status']))
assert len(validation)>=600
# dictionary: explicit schema types and common semantics
dd=[]
for file in sorted(P.glob('*.csv')):
 df=pd.read_csv(file)
 for c in df.columns:
    unit='INR million' if ('inr_m' in c or c in ['ead','credit_rwa','market_rwa','operational_rwa','total_rwa','cet1','at1','tier2','tier1','total_capital','el','shortfall','headroom','assets','loans','net_profit','pbt','tax','dividend','credit_loss','market_loss','op_loss']) else 'decimal' if any(k in c for k in ['ratio','pd','lgd','ccf','haircut','risk_weight','probability','growth','mult']) else 'as named'
    dd.append([file.name,c,str(df[c].dtype),unit,'blank = unavailable/not applicable; never impute 0' if df[c].isna().any() else 'required','synthetic or calculated from synthetic'])
dictionary=save('data_dictionary',pd.DataFrame(dd,columns=['file','field','dtype','unit','missing_policy','provenance']))
# order model tabs
order=['Overview','Assumptions','Balance sheet','Capital inputs','Capital bridge','Capital instruments','Loss waterfall','Risk weights','Credit inputs','EAD build','CRM build','Standardised RWA','Expected loss','Credit by class','IRB parameters','IRB comparison','Securitisation','Market factors','Market correlation','Market covariance','Market charge','BI inputs','Business indicator','Operational events','Operational years','Operational capital','RWA total','Leverage exposure','Capital ratios','Capital thresholds','Capital headroom','Projection drivers','Projection build','Forecast comparison','Stress inputs','Stress credit build','Stress results','Stress comparison','Optimisation inputs','Optimisation results','Simulation configuration','Simulation correlation','Simulation distribution','Simulation breaches','Checks']
assert len(order)==45
(P/'workbook_tables.json').write_text(json.dumps({k:tables[k] for k in order},allow_nan=False,default=lambda x:x.item()))
def single(name,df):
 return {name:{'kind':'input','rows':[list(df.columns)]+df.astype(object).where(pd.notna(df),None).values.tolist()}}
(P/'validation_tables.json').write_text(json.dumps(single('Validation cases',validation),allow_nan=False,default=lambda x:x.item()))
(P/'dictionary_tables.json').write_text(json.dumps(single('Data dictionary',dictionary),allow_nan=False,default=lambda x:x.item()))
assert abs(balance[balance.side=='A'].balance_inr_m.sum()-balance[balance.side!='A'].balance_inr_m.sum())<1e-9
assert abs(calc.drawn_inr_m.sum()+30-10000)<1e-9
assert np.linalg.eigvalsh(R).min()>0 and np.linalg.eigvalsh(corr).min()>0
assert np.allclose(st.iloc[0].total_rwa,rwa) and np.allclose(st.iloc[0].cet1,cet1)
assert np.allclose(paths.total_rwa,paths.credit_rwa+paths.market_rwa+paths.op_rwa)
assert len(set(validation.test_id))==len(validation)
(P/'metrics.json').write_text(json.dumps(dict(base=base,bi=BI,bic=bic,lc=lc,ilm=ilm,es=es,var=var,market_sd=sd,credit_el=el,levexp=levexp,tests=len(validation),exposures=len(e),paths=N,breach_probability=prob,expected_shortfall=float(short.mean()),combined=st.iloc[-1].to_dict(),projection_end=proj.groupby('case').tail(1).to_dict('records')),indent=2))
print((P/'metrics.json').read_text())
