"""Read-only verification of saved CSV and XLSX reference outputs. No app testing."""
import pathlib, json, csv, zipfile
import numpy as np
import pandas as pd
import openpyxl
P=pathlib.Path(__file__).resolve().parent
r=lambda n:pd.read_csv(P/(n+'.csv'))
m=json.loads((P/'metrics.json').read_text()); b=m['base'];bs=r('bank_balance_sheet');cr=r('credit_risk_rwa');stress=r('expected_stress_results');proj=r('capital_projections');o=r('expected_optimisation_results');paths=r('monte_carlo_outputs');tr=r('validation_cases')
def close(a,b):np.testing.assert_allclose(a,b,atol=1e-6,rtol=1e-11)
for f in P.rglob('*.csv'):
 with f.open(newline='',encoding='utf-8') as stream:
    rd=csv.reader(stream); header=next(rd); assert len(set(header))==len(header), f
    assert all(len(row)==len(header) for row in rd), f
 pd.read_csv(f)
close(bs[bs.side=='A'].balance_inr_m.sum(),bs[bs.side!='A'].balance_inr_m.sum())
close(cr.drawn_inr_m.sum()+30,10000)
close(cr.ead,cr.drawn_inr_m+cr.undrawn_inr_m*cr.ccf+cr.pfe_inr_m)
close(cr.eligible_collateral+cr.guarantee_used+cr.unsecured_ead,cr.ead)
close(cr.credit_rwa,np.where(cr.trading_flag==1,0,cr.unsecured_ead*cr.risk_weight+cr.guarantee_used*cr.guarantor_rw))
close(cr.credit_rwa.sum(),b['credit_rwa'])
close(stress.total_rwa,stress.credit_rwa+stress.market_rwa+stress.operational_rwa)
close(stress.cet1,870-stress.total_cet1_loss)
close(proj.closing_equity,proj.opening_equity+proj.retained+proj.common_issue)
close(proj.cet1,proj.opening_cet1+proj.retained+proj.common_issue)
close(paths.total_rwa,paths.credit_rwa+paths.market_rwa+paths.op_rwa)
close(paths.cet1_ratio,paths.cet1/paths.total_rwa)
close((paths.shortfall>0).mean(),m['breach_probability'])
assert len(paths)==30000 and paths.path_id.is_unique and cr.exposure_id.is_unique and tr.test_id.is_unique
assert len(tr)>=600 and tr.application_actual.isna().all() and tr.application_status.isna().all()
w=openpyxl.load_workbook(P/'financial_model.xlsx',data_only=True)
assert len(w.sheetnames)==45
for sh in w:
 assert not any(c.data_type=='e' for row in sh for c in row),sh.title
for s,d,cols in [('Stress results',stress,{'F':'cet1','L':'total_rwa','M':'cet1_ratio','N':'total_ratio','O':'shortfall'}),('Projection build',proj,{'P':'closing_equity','Q':'cet1','S':'tier2','W':'total_rwa','X':'cet1_ratio','Y':'total_ratio'}),('Optimisation results',o,{'C':'cet1','F':'total_rwa','G':'cet1_ratio','H':'total_ratio'})]:
 for col,key in cols.items():close([w[s][f'{col}{i+6}'].value for i in range(len(d))],d[key])
for i,key in enumerate(['cet1','tier1','total_capital','credit_rwa','market_rwa','operational_rwa','total_rwa','cet1_ratio','tier1_ratio','total_ratio','leverage_ratio','headroom','shortfall'],8): close(w['Overview'][f'C{i}'].value,b[key])
for i in range(6,11):close(w['Checks'][f'C{i}'].value,0)
v=openpyxl.load_workbook(P/'financial_validation.xlsx',data_only=True)
assert v.active.max_row==len(tr)+5
for i in range(6,len(tr)+6):
 assert v.active[f'I{i}'].value in ('',None) and v.active[f'J{i}'].value in ('',None)
assert all(zipfile.ZipFile(f).testzip() is None for f in P.glob('*.xlsx'))
print(f'Checked {len(list(P.rglob("*.csv")))} CSVs, 45 sheets, {len(tr)} reference cases, {len(paths)} paths; no cached Excel error cells. All listed balances, RWA, stress, forecast and action comparisons reconcile within tolerances. Application-side status remains pending.')
