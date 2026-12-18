BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
select 'experiment_config' as tbl,row_to_json(s)::text as payload from (select experiment_id::text as experiment_id,config::text as config from research_sim_v2.experiment_config where experiment_id='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8') s
union all
select 'experiment_agents' as tbl,row_to_json(s)::text as payload from (select experiment_id::text as experiment_id,agent_id::text as agent_id,profile::text as profile from research_sim_v2.experiment_agents where experiment_id='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8') s
union all
select 'market_snapshot_manifest' as tbl,row_to_json(s)::text as payload from (select experiment_id::text as experiment_id,sha256::text as sha256,snapshot::text as snapshot from research_sim_v2.market_snapshot_manifest where experiment_id='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8') s
union all
select 'simulation_runs' as tbl,row_to_json(s)::text as payload from (select experiment_id::text as experiment_id,run_id::text as run_id,seed::text as seed,phase::text as phase from research_sim_v2.simulation_runs where experiment_id='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8' and run_id in ('R1','R2','R3')) s
union all
select 'daily_decisions' as tbl,row_to_json(s)::text as payload from (select experiment_id::text as experiment_id,run_id::text as run_id,agent_id::text as agent_id,day_index::text as day_index,decision_date::text as decision_date,fill_date::text as fill_date,decision::text as decision,request::text as request,response_raw::text as response_raw from research_sim_v2.daily_decisions where experiment_id='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8' and run_id in ('R1','R2','R3')) s
union all
select 'transactions' as tbl,row_to_json(s)::text as payload from (select experiment_id::text as experiment_id,run_id::text as run_id,agent_id::text as agent_id,day_index::text as day_index,execution::text as execution from research_sim_v2.transactions where experiment_id='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8' and run_id in ('R1','R2','R3')) s
union all
select 'portfolio_daily' as tbl,row_to_json(s)::text as payload from (select experiment_id::text as experiment_id,run_id::text as run_id,agent_id::text as agent_id,day_index::text as day_index,state::text as state,valuation::text as valuation from research_sim_v2.portfolio_daily where experiment_id='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8' and run_id in ('R1','R2','R3')) s
union all
select 'error_logs' as tbl,row_to_json(s)::text as payload from (select experiment_id::text as experiment_id,run_id::text as run_id,agent_id::text as agent_id,day_index::text as day_index,error_type::text as error_type,attempt::text as attempt,detail::text as detail from research_sim_v2.error_logs where experiment_id='ETFMEM_V2_A_NOMEMORY_QWEN38_Q8' and run_id in ('R1','R2','R3')) s
union all
select 'columns',row_to_json(s)::text from (select c.relname as tbl,a.attnum,a.attname,pg_catalog.format_type(a.atttypid,a.atttypmod) as typ,a.attnotnull,coalesce(pg_get_expr(d.adbin,d.adrelid),'') as def from pg_class c join pg_namespace n on n.oid=c.relnamespace join pg_attribute a on a.attrelid=c.oid left join pg_attrdef d on d.adrelid=c.oid and d.adnum=a.attnum where n.nspname='research_sim_v2' and c.relkind='r' and a.attnum>0 and not a.attisdropped order by 1,2) s
union all
select 'constraints',row_to_json(s)::text from (select c.relname as tbl,con.conname,pg_get_constraintdef(con.oid) as definition from pg_constraint con join pg_class c on c.oid=con.conrelid join pg_namespace n on n.oid=c.relnamespace where n.nspname='research_sim_v2' order by 1,2) s
union all
select 'indexes',row_to_json(s)::text from (select tablename,indexname,indexdef from pg_indexes where schemaname='research_sim_v2' order by 1,2) s
union all
select 'snapshot',row_to_json(s)::text from (select current_database() as db, statement_timestamp() as captured,pg_current_snapshot() as snapshot,version() server,current_setting('transaction_read_only') read_only) s;
COMMIT;

