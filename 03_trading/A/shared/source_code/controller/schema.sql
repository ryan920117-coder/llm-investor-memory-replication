CREATE SCHEMA IF NOT EXISTS research_sim_v2;
CREATE TABLE IF NOT EXISTS research_sim_v2.experiment_config (
 experiment_id text PRIMARY KEY, config jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS research_sim_v2.experiment_agents (
 experiment_id text REFERENCES research_sim_v2.experiment_config,agent_id text,profile jsonb NOT NULL,
 PRIMARY KEY(experiment_id,agent_id));
CREATE TABLE IF NOT EXISTS research_sim_v2.market_snapshot_manifest (
 experiment_id text PRIMARY KEY REFERENCES research_sim_v2.experiment_config, sha256 text NOT NULL, snapshot jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS research_sim_v2.simulation_runs (
 experiment_id text REFERENCES research_sim_v2.experiment_config,run_id text,seed int NOT NULL,phase text NOT NULL,
 PRIMARY KEY(experiment_id,run_id));
CREATE TABLE IF NOT EXISTS research_sim_v2.daily_decisions (
 experiment_id text,run_id text,agent_id text,day_index int CHECK(day_index>=0),decision_date date NOT NULL,
 fill_date date NOT NULL, decision jsonb NOT NULL, request jsonb NOT NULL, response_raw text NOT NULL,
 PRIMARY KEY(experiment_id,run_id,agent_id,day_index),
 FOREIGN KEY(experiment_id,run_id) REFERENCES research_sim_v2.simulation_runs,
 FOREIGN KEY(experiment_id,agent_id) REFERENCES research_sim_v2.experiment_agents);
CREATE TABLE IF NOT EXISTS research_sim_v2.transactions (
 experiment_id text,run_id text,agent_id text,day_index int,execution jsonb NOT NULL,
 PRIMARY KEY(experiment_id,run_id,agent_id,day_index),
 FOREIGN KEY(experiment_id,run_id,agent_id,day_index) REFERENCES research_sim_v2.daily_decisions);
CREATE TABLE IF NOT EXISTS research_sim_v2.portfolio_daily (
 experiment_id text,run_id text,agent_id text,day_index int,state jsonb NOT NULL,valuation jsonb NOT NULL,
 PRIMARY KEY(experiment_id,run_id,agent_id,day_index),
 FOREIGN KEY(experiment_id,run_id,agent_id,day_index) REFERENCES research_sim_v2.daily_decisions);
CREATE TABLE IF NOT EXISTS research_sim_v2.error_logs (
 experiment_id text REFERENCES research_sim_v2.experiment_config,run_id text,agent_id text,day_index int,
 error_type text,attempt text,detail text NOT NULL,
 PRIMARY KEY(experiment_id,run_id,agent_id,day_index,error_type,attempt));
