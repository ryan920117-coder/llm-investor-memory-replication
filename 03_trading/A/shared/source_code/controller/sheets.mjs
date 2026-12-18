import {createRequire} from 'node:module';
import {pathToFileURL,fileURLToPath} from 'node:url';
import {homedir} from 'node:os';
import {join,dirname} from 'node:path';
import fs from 'node:fs/promises';
const here=dirname(fileURLToPath(import.meta.url)), root=dirname(here);
const require=createRequire(join(homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node','workspace.cjs'));
const {Workbook,SpreadsheetFile}=await import(pathToFileURL(require.resolve('@oai/artifact-tool')).href);
async function book(name,sheets){
  const wb=Workbook.create();
  for(const [title,rows] of Object.entries(sheets)){
    const sh=wb.worksheets.add(title), n=rows[0].length;
    sh.getRangeByIndexes(0,0,rows.length,n).values=rows;
    const head=sh.getRangeByIndexes(0,0,1,n);
    head.format.fill='#173B4F';head.format.font.color='#FFFFFF';head.format.font.bold=true;head.format.rowHeight=28;
    for(let j=0;j<n;j++){
      const len=Math.max(...rows.map(r=>[...String(r[j]??'')].reduce((v,ch)=>v+(ch.codePointAt(0)>255?2:1),0)));
      sh.getRangeByIndexes(0,j,rows.length,1).format.columnWidth=Math.min(75,Math.max(12,len+3));
    }
    sh.freezePanes.freezeRows(1);
  }
  wb.recalculate();
  await (await SpreadsheetFile.exportXlsx(wb)).save(join(root,name+'.xlsx'));
  await fs.rm(join(root,name+'.xlsx.inspect.ndjson'),{force:true});
}
const read=async name=>JSON.parse(await fs.readFile(join(root,name),'utf8'));
if(process.argv[2]==='results'){
  const data=await read('frozen/report_tables.json');
  for(const [name,tables] of Object.entries(data))await book(name,tables);
}else{
  const m=await read('frozen/market.json'),p=await read('frozen/agents.json'),c=await read('01_Experiment_Config.json');
  const facts='人物與財務背景',risks='風險特質控制值（1 至 5 分）';
  await book('02_Persona_Manifest',{人格來源:[['Agent','年齡組','分組','初始可投資現金','人格輸入 SHA256','參照問卷文字版本','G&L 參照','凱基參照','驗證範圍'],...p.map(x=>[x.agent_id,x.年齡組代碼,x.控制碼,x.initial_cash,x.input_sha256,x.survey_reference.version,x.survey_reference.gl.join('/'),x.survey_reference.kyc.join('/'),x.survey_reference.scope])],
    人物與財務背景:[['Agent',...Object.keys(p[0].agent_input[facts])],...p.map(x=>[x.agent_id,...Object.values(x.agent_input[facts])])],
    風險特質控制值:[['Agent',...Object.keys(p[0].agent_input[risks])],...p.map(x=>[x.agent_id,...Object.values(x.agent_input[risks])])]});
  await book('03_Market_Data_Manifest',{行情覆蓋率:[['代號','預期交易日','資料庫有效日','未調整價有效日','首日','末日','快照 SHA256'],...m.ids.map(id=>[id,m.days.length,m.days.filter(d=>m.adjusted_db_quotes[d][id]).length,m.days.filter(d=>m.bars[d][id]).length,m.days[0],m.days.at(-1),c.market_sha256])],
    決策與成交日:[['序號','決策日收盤後','模擬成交日'],...c.decision_dates.map((d,i)=>[i+1,d,c.execution_dates[i]])],
    配息:[['代號','除息日','發放日','每股現金（元）'],...m.events.map(e=>[e.symbol,e.ex_date,e.pay_date,Number(e.per_share)])]});
  await book('04_Instrument_Universe',{共同商品池:[['代號','名稱','市場','商品類型','可交易天數','賣出稅率','最小交易股數'],...m.stocks.map(s=>[s.stock_id,s.stock_name,s.market_type,m.instruments[s.stock_id],60,Number(c.fees.sell_tax_by_type[m.instruments[s.stock_id]]),1])]});
}
