-- The index, schema version 1 (docs/design/service.md, section 2): created inside one schema of its own
-- (idx_<generation>), which a rebuild makes from nothing and then makes the live one. Each table's columns are the ones
-- index_rows.TABLES derives, in that order (tests/test_index_schema.py). Every row names its record by sha256; the
-- index is never evidence.

CREATE TABLE index_meta (
    schema_version integer NOT NULL,
    store_prefix text NOT NULL,
    generation bigint NOT NULL,
    built_at timestamptz NOT NULL,
    built_from bigint NOT NULL
);

CREATE TABLE runs (
    run_key text NOT NULL,
    run_id text NOT NULL,
    chain_head text NOT NULL,
    team text NOT NULL,
    pipeline_label text NOT NULL,
    received_at text NOT NULL,
    arrival integer NOT NULL,
    verdict text NOT NULL,
    records_agree text NOT NULL,
    word text NOT NULL,
    rerun text NOT NULL,
    record_sha256 text NOT NULL,
    entry jsonb NOT NULL,
    PRIMARY KEY (run_key)
);

CREATE TABLE steps (
    run_key text NOT NULL,
    ordinal integer NOT NULL,
    stage text NOT NULL,
    outcome text NOT NULL,
    outputs jsonb NOT NULL,
    PRIMARY KEY (run_key, ordinal)
);

CREATE TABLE comparisons (
    comparison_key text NOT NULL,
    run_a text NOT NULL,
    run_b text NOT NULL,
    first_difference text NOT NULL,
    unread boolean NOT NULL,
    document_sha256 text NOT NULL,
    PRIMARY KEY (comparison_key)
);

CREATE TABLE teams (
    team text NOT NULL,
    run_key text NOT NULL,
    PRIMARY KEY (team, run_key)
);

CREATE TABLE search_terms (
    run_key text NOT NULL,
    term text NOT NULL,
    value text NOT NULL,
    PRIMARY KEY (run_key, term)
);

CREATE INDEX search_terms_by_value ON search_terms (term, value);

-- Every run indexed, in the order it was indexed: a rebuild reads past the sequence it started at, and indexes each
-- run that arrived while it read the store.
CREATE TABLE arrivals (
    sequence bigserial PRIMARY KEY,
    run_key text NOT NULL,
    received_at text NOT NULL
);
