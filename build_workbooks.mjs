import fs from 'node:fs/promises';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const P=process.env.CAPITRA_DIR || new URL('.',import.meta.url).pathname;
const letter=n=>{let s='';while(n){n--;s=String.fromCharCode(65+n%26)+s;n=Math.floor(n/26)}return s};
for(const [src,out] of [['workbook_tables','financial_model'],['validation_tables','financial_validation'],['dictionary_tables','data_dictionary']]){
 let data=JSON.parse(await fs.readFile(P+'/'+src+'.json','utf8'));let wb=Workbook.create({defaultFont:'Helvetica Neue'});
 wb.calculationSettings={...wb.calculationSettings,mode:'autoNoTable'};
 for(const name of Object.keys(data))wb.worksheets.add(name);
 for(const [name,obj] of Object.entries(data)){
  const sh=wb.worksheets.getItem(name);const rows=obj.rows; const nc=rows[0].length,nr=rows.length, last=letter(nc+1);sh.showGridLines=false;
  sh.getRange('B2').values=[[name==='Overview'?'CAPITRA — Bank capital and RWA':name]];
  sh.getRange('B3').values=[[name]];
  sh.getRange('B2:'+last+'2').format.borders={bottom:{style:'thin',color:'#677E9B'}};
  sh.getRange('B2').format.font={name:'Helvetica Neue',size:14,bold:true,color:'#28394D'};
  sh.getRange('B3').format.font={name:'Helvetica Neue',size:10,color:'#7C6856'};
  sh.getRange('A:A').format.columnWidth=2.83203125;
  let target=sh.getRange('B5:'+last+(nr+4));target.format.font={name:'Helvetica Neue',size:10,color:'#28394D'};target.format.rowHeight=14;
  // row write distinguishes formulas from input strings
  const vals=rows.map(r=>r.map(x=>typeof x==='string'&&x.startsWith('=')?null:x));
  target.values=vals;
  if(obj.kind==='build'||obj.kind==='output'){
   // contiguous formula runs per column: reduces API calls
   for(let col=0;col<nc;col++){
    let start=-1, run=[];
    for(let j=1;j<=nr;j++){let x=j<nr?rows[j][col]:null;
      if(typeof x==='string'&&x.startsWith('=')){if(start<0)start=j;run.push([x]);}
      else if(start>=0){let c=letter(col+2);let a=sh.getRange(c+(start+5)+':'+c+(start+run.length+4));a.formulas=run;a.format.font.color=run.some(z=>z[0].includes('!'))?'#167245':'#111827';start=-1;run=[]}
    }
   }
  }
  for(let i=0;i<nc;i++){
    let c=letter(i+2),label=String(rows[0][i]),sample=rows.slice(1,Math.min(31,nr)).map(r=>r[i]);let width=Math.max(14,Math.min(40,label.length+3,)); 
    if(name==='Validation cases' && ['inputs_json','formula'].includes(label))width=70;
    else if(name==='START.HERE'&&i===1)width=95;
    else if(name==='Assumptions'&&i===2)width=46;
    else if(sample.some(v=>typeof v==='string'&&!v.startsWith('=')))width=Math.max(width,Math.min(48,Math.max(...sample.map(v=>typeof v==='string'?v.length+2:0))));
    if(i===0&&name==='Overview')width=29;
    sh.getRange(c+':'+c).format.columnWidth=width;
    if(nr>1&&sample.some(v=>typeof v==='number'||(typeof v==='string'&&v.startsWith('=')))){
      const f=sh.getRange(c+'6:'+c+(nr+4));f.setNumberFormat('#,##0.0000;(#,##0.0000);0.0000');if(obj.kind==='input')f.format.font.color='#174EA6';
    }
  }
  const header=sh.getRange('B5:'+last+'5');header.format.fill='#28394D';header.format.font={name:'Helvetica Neue',size:10,bold:true,color:'#FFFFFF'};header.format.wrapText=true;header.format.rowHeight=28;
  if(nr>15)sh.freezePanes.freezeRows(5);
  if(name==='Overview'){sh.getRange('C6:C20').format.font.bold=true;sh.getRange('C15:C18').setNumberFormat('0.00%');} if(name==='Capital ratios')sh.getRange('C6:C10').setNumberFormat('0.00%');
  console.log(out,name,nr,nc);
 }
 wb.recalculate();
 if(out==='financial_model'){console.log((await wb.inspect({kind:'table',range:'Overview!B5:D20',include:'values,formulas',tableMaxRows:15,tableMaxCols:3})).ndjson);
 for(const name of ['Overview','Capital bridge','Capital ratios','Checks']){
  try{let blob=await wb.render({sheetName:name,range:'B2:D20',scale:1,format:'png'});await fs.writeFile(P+'/'+name+'.png',new Uint8Array(await blob.arrayBuffer()));}catch(e){console.log('Render warning',String(e))}
 }}
 let exportFile=await SpreadsheetFile.exportXlsx(wb);await exportFile.save(P+'/'+out+'.xlsx');
}
