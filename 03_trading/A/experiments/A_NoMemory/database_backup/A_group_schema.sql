--
-- PostgreSQL database dump
--

\restrict h5qrJiRznh2lTYVgjvOfjsvugPI7VEdX9Weo6Xw0e4vRFEVzg7yW7UTZ63DDdgJ

-- Dumped from database version 19.0
-- Dumped by pg_dump version 19.0

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: research_sim_v2; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA research_sim_v2;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: daily_decisions; Type: TABLE; Schema: research_sim_v2; Owner: -
--

CREATE TABLE research_sim_v2.daily_decisions (
    experiment_id text NOT NULL,
    run_id text NOT NULL,
    agent_id text NOT NULL,
    day_index integer NOT NULL,
    decision_date date NOT NULL,
    fill_date date NOT NULL,
    decision jsonb NOT NULL,
    request jsonb NOT NULL,
    response_raw text NOT NULL,
    CONSTRAINT daily_decisions_day_index_check CHECK ((day_index >= 0))
);


--
-- Name: error_logs; Type: TABLE; Schema: research_sim_v2; Owner: -
--

CREATE TABLE research_sim_v2.error_logs (
    experiment_id text NOT NULL,
    run_id text NOT NULL,
    agent_id text NOT NULL,
    day_index integer NOT NULL,
    error_type text NOT NULL,
    attempt text NOT NULL,
    detail text NOT NULL
);


--
-- Name: experiment_agents; Type: TABLE; Schema: research_sim_v2; Owner: -
--

CREATE TABLE research_sim_v2.experiment_agents (
    experiment_id text NOT NULL,
    agent_id text NOT NULL,
    profile jsonb NOT NULL
);


--
-- Name: experiment_config; Type: TABLE; Schema: research_sim_v2; Owner: -
--

CREATE TABLE research_sim_v2.experiment_config (
    experiment_id text NOT NULL,
    config jsonb NOT NULL
);


--
-- Name: market_snapshot_manifest; Type: TABLE; Schema: research_sim_v2; Owner: -
--

CREATE TABLE research_sim_v2.market_snapshot_manifest (
    experiment_id text NOT NULL,
    sha256 text NOT NULL,
    snapshot jsonb NOT NULL
);


--
-- Name: portfolio_daily; Type: TABLE; Schema: research_sim_v2; Owner: -
--

CREATE TABLE research_sim_v2.portfolio_daily (
    experiment_id text NOT NULL,
    run_id text NOT NULL,
    agent_id text NOT NULL,
    day_index integer NOT NULL,
    state jsonb NOT NULL,
    valuation jsonb NOT NULL
);


--
-- Name: simulation_runs; Type: TABLE; Schema: research_sim_v2; Owner: -
--

CREATE TABLE research_sim_v2.simulation_runs (
    experiment_id text NOT NULL,
    run_id text NOT NULL,
    seed integer NOT NULL,
    phase text NOT NULL
);


--
-- Name: transactions; Type: TABLE; Schema: research_sim_v2; Owner: -
--

CREATE TABLE research_sim_v2.transactions (
    experiment_id text NOT NULL,
    run_id text NOT NULL,
    agent_id text NOT NULL,
    day_index integer NOT NULL,
    execution jsonb NOT NULL
);


--
-- Name: daily_decisions daily_decisions_pkey; Type: CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.daily_decisions
    ADD CONSTRAINT daily_decisions_pkey PRIMARY KEY (experiment_id, run_id, agent_id, day_index);


--
-- Name: error_logs error_logs_pkey; Type: CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.error_logs
    ADD CONSTRAINT error_logs_pkey PRIMARY KEY (experiment_id, run_id, agent_id, day_index, error_type, attempt);


--
-- Name: experiment_agents experiment_agents_pkey; Type: CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.experiment_agents
    ADD CONSTRAINT experiment_agents_pkey PRIMARY KEY (experiment_id, agent_id);


--
-- Name: experiment_config experiment_config_pkey; Type: CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.experiment_config
    ADD CONSTRAINT experiment_config_pkey PRIMARY KEY (experiment_id);


--
-- Name: market_snapshot_manifest market_snapshot_manifest_pkey; Type: CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.market_snapshot_manifest
    ADD CONSTRAINT market_snapshot_manifest_pkey PRIMARY KEY (experiment_id);


--
-- Name: portfolio_daily portfolio_daily_pkey; Type: CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.portfolio_daily
    ADD CONSTRAINT portfolio_daily_pkey PRIMARY KEY (experiment_id, run_id, agent_id, day_index);


--
-- Name: simulation_runs simulation_runs_pkey; Type: CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.simulation_runs
    ADD CONSTRAINT simulation_runs_pkey PRIMARY KEY (experiment_id, run_id);


--
-- Name: transactions transactions_pkey; Type: CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.transactions
    ADD CONSTRAINT transactions_pkey PRIMARY KEY (experiment_id, run_id, agent_id, day_index);


--
-- Name: daily_decisions daily_decisions_experiment_id_agent_id_fkey; Type: FK CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.daily_decisions
    ADD CONSTRAINT daily_decisions_experiment_id_agent_id_fkey FOREIGN KEY (experiment_id, agent_id) REFERENCES research_sim_v2.experiment_agents(experiment_id, agent_id);


--
-- Name: daily_decisions daily_decisions_experiment_id_run_id_fkey; Type: FK CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.daily_decisions
    ADD CONSTRAINT daily_decisions_experiment_id_run_id_fkey FOREIGN KEY (experiment_id, run_id) REFERENCES research_sim_v2.simulation_runs(experiment_id, run_id);


--
-- Name: error_logs error_logs_experiment_id_fkey; Type: FK CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.error_logs
    ADD CONSTRAINT error_logs_experiment_id_fkey FOREIGN KEY (experiment_id) REFERENCES research_sim_v2.experiment_config(experiment_id);


--
-- Name: experiment_agents experiment_agents_experiment_id_fkey; Type: FK CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.experiment_agents
    ADD CONSTRAINT experiment_agents_experiment_id_fkey FOREIGN KEY (experiment_id) REFERENCES research_sim_v2.experiment_config(experiment_id);


--
-- Name: market_snapshot_manifest market_snapshot_manifest_experiment_id_fkey; Type: FK CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.market_snapshot_manifest
    ADD CONSTRAINT market_snapshot_manifest_experiment_id_fkey FOREIGN KEY (experiment_id) REFERENCES research_sim_v2.experiment_config(experiment_id);


--
-- Name: portfolio_daily portfolio_daily_experiment_id_run_id_agent_id_day_index_fkey; Type: FK CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.portfolio_daily
    ADD CONSTRAINT portfolio_daily_experiment_id_run_id_agent_id_day_index_fkey FOREIGN KEY (experiment_id, run_id, agent_id, day_index) REFERENCES research_sim_v2.daily_decisions(experiment_id, run_id, agent_id, day_index);


--
-- Name: simulation_runs simulation_runs_experiment_id_fkey; Type: FK CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.simulation_runs
    ADD CONSTRAINT simulation_runs_experiment_id_fkey FOREIGN KEY (experiment_id) REFERENCES research_sim_v2.experiment_config(experiment_id);


--
-- Name: transactions transactions_experiment_id_run_id_agent_id_day_index_fkey; Type: FK CONSTRAINT; Schema: research_sim_v2; Owner: -
--

ALTER TABLE ONLY research_sim_v2.transactions
    ADD CONSTRAINT transactions_experiment_id_run_id_agent_id_day_index_fkey FOREIGN KEY (experiment_id, run_id, agent_id, day_index) REFERENCES research_sim_v2.daily_decisions(experiment_id, run_id, agent_id, day_index);


--
-- PostgreSQL database dump complete
--

\unrestrict h5qrJiRznh2lTYVgjvOfjsvugPI7VEdX9Weo6Xw0e4vRFEVzg7yW7UTZ63DDdgJ

