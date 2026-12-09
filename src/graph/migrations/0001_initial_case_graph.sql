-- Migration 0001: Initial MedAgents Case Graph schema (cases, nodes, edges, events)
-- Mirrors SQLiteCaseGraphStore semantics with PostgreSQL JSONB, TIMESTAMPTZ, FKs, and indexes.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS cases (
    encounter_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL,
    data_json JSONB NOT NULL,
    version INTEGER NOT NULL CHECK (version >= 1),
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cases_patient_id
    ON cases (patient_id);

CREATE TABLE IF NOT EXISTS nodes (
    insertion_order BIGSERIAL NOT NULL,
    id TEXT NOT NULL,
    encounter_id TEXT NOT NULL,
    node_type TEXT NOT NULL,
    logical_key TEXT,
    data_json JSONB NOT NULL,
    version INTEGER NOT NULL CHECK (version >= 1),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (encounter_id, id),
    FOREIGN KEY (encounter_id) REFERENCES cases (encounter_id) ON DELETE RESTRICT
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_nodes_logical_key
    ON nodes (encounter_id, node_type, logical_key)
    WHERE logical_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_nodes_encounter_order
    ON nodes (encounter_id, insertion_order);

CREATE TABLE IF NOT EXISTS edges (
    insertion_order BIGSERIAL NOT NULL,
    id TEXT NOT NULL,
    encounter_id TEXT NOT NULL,
    edge_type TEXT NOT NULL,
    src TEXT NOT NULL,
    dst TEXT NOT NULL,
    data_json JSONB NOT NULL,
    version INTEGER NOT NULL CHECK (version >= 1),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (encounter_id, id),
    UNIQUE (encounter_id, edge_type, src, dst),
    FOREIGN KEY (encounter_id, src) REFERENCES nodes (encounter_id, id) ON DELETE RESTRICT,
    FOREIGN KEY (encounter_id, dst) REFERENCES nodes (encounter_id, id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_edges_encounter_order
    ON edges (encounter_id, insertion_order);

CREATE TABLE IF NOT EXISTS events (
    seq BIGSERIAL PRIMARY KEY,
    event_id TEXT UNIQUE NOT NULL,
    encounter_id TEXT NOT NULL,
    at TIMESTAMPTZ NOT NULL,
    actor TEXT NOT NULL,
    event_type TEXT NOT NULL,
    target_id TEXT NOT NULL,
    expected_version INTEGER,
    new_version INTEGER NOT NULL CHECK (new_version >= 1),
    payload_json JSONB NOT NULL,
    FOREIGN KEY (encounter_id) REFERENCES cases (encounter_id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_events_encounter_seq
    ON events (encounter_id, seq);
