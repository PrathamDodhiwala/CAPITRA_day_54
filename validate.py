from engine import *
def execute(g,f,x):
    if g=='Exposure':
        r=calc[calc.exposure_id==x['id']].iloc[0]
        return r[{'undrawn*ccf':'converted_commitment','drawn+undrawn*ccf+pfe':'ead','min(EAD,collateral*(1-haircut))':'eligible_collateral','min(EAD-eligible collateral,guarantee)':'guarantee_used','EAD-eligible collateral-guarantee used':'unsecured_ead','if trading 0 else residual*rw+guarantee used*guarantor_rw':'credit_rwa','if trading 0 else EAD*PD*LGD':'el'}[f]]
    if g=='IRB':
        r=calc[calc.exposure_id==x['id']].iloc[0];return r.irb_rwa
    if g in ['Invalid IRB','IRB boundary']:return irb(x['pd'],x['lgd'],x['m'],x['ead'])[3]
    if g=='Invalid denominator':return metrics(0,0,0,x['RWA'],0,0)
    if g=='Stress':
        r=stress(x['scenario'])['summary'];return r[{'sum incremental EL':'incremental_credit_loss','CET1 after losses':'cet1','Tier 2 after redemption':'tier2','credit RWA':'credit_rwa','market RWA':'market_rwa','operational RWA':'operational_rwa','RWA sum':'total_rwa','CET1/RWA':'cet1_ratio','Tier1/RWA':'tier1_ratio','total capital/RWA':'total_ratio','common restoration at fixed denominators':'shortfall'}[f]]
    if g=='Projection':
        r=projection(x['case'])[x['year']-1];return r[{'assets rollforward':'assets','loans rollforward':'loans','PBT':'pbt','tax':'tax','retained':'retained','closing equity':'closing_equity','CET1':'cet1','total RWA':'total_rwa','total ratio':'total_ratio','shortfall':'shortfall'}[f]]
    if g=='Action':return action(x['action'])[{'CET1':'cet1','RWA':'total_rwa','total ratio':'total_ratio','shortfall':'shortfall'}[f]]
    if g=='Capital base':return base[f]
    if g=='Loss allocation':return max(0,x['loss']-x['capital'])
    if g=='Reconciliation':return {'balance residual':balance[balance.side=='A'].balance_inr_m.sum()-balance[balance.side!='A'].balance_inr_m.sum(),'drawn bridge':calc.drawn_inr_m.sum()+30-10000,'market VaR':var,'market ES':es,'BIC':bic,'ILM sensitivity':ilm,'OP RWA':orr}[f]
    if g=='Simulation':
        r=base_sim()
        if f=='path count':return r['paths']
        if f.startswith('breach probability'):return r['breach_probability']
        if f.startswith('mean credit loss'):return next(z['mean'] for z in r['summary'] if z['metric']=='credit_loss')
        return r['unconditional_shortfall']
    raise ValueError('unknown group')
@lru_cache
def run():
    rows=[]
    for r in read('validation_cases').itertuples():
        actual=None;ok=False
        try:
            actual=execute(r.group,r.formula,json.loads(r.inputs_json));ok=pd.isna(r.expected_error) and abs(actual-float(r.expected))<=r.absolute_tolerance
        except ValueError as e:
            actual=str(e);ok=actual==r.expected_error
        rows.append(dict(test_id=r.test_id,category=r.group,expected=r.expected if pd.isna(r.expected_error) else r.expected_error,actual=actual,tolerance=r.absolute_tolerance,status='PASS' if ok else 'FAIL'))
    return pd.DataFrame(rows)
if __name__=='__main__':
    r=run();r.to_csv('validation_results.csv',index=False);print(r.status.value_counts());print(r[r.status=='FAIL'].head(10))
