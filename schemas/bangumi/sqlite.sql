-- SQLite export schema v1. JSON remains the authoritative source.
PRAGMA foreign_keys = ON;

CREATE TABLE subjects (
    subject_id INTEGER PRIMARY KEY CHECK (subject_id > 0),
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    name TEXT NOT NULL,
    name_cn TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('book', 'anime', 'music', 'game', 'real')),
    info TEXT NOT NULL,
    url TEXT NOT NULL,
    cover_source_url TEXT,
    cover_local_path TEXT
);

CREATE TABLE collections (
    subject_id INTEGER PRIMARY KEY REFERENCES subjects(subject_id),
    username TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status = 'done'),
    rating INTEGER CHECK (rating BETWEEN 1 AND 10),
    comment TEXT NOT NULL,
    date TEXT NOT NULL,
    date_raw TEXT NOT NULL,
    date_precision TEXT NOT NULL CHECK (date_precision = 'day'),
    private INTEGER NOT NULL CHECK (private = 0),
    source_method TEXT NOT NULL,
    source_url TEXT NOT NULL
);

CREATE TABLE collection_tags (
    subject_id INTEGER NOT NULL REFERENCES collections(subject_id),
    position INTEGER NOT NULL CHECK (position >= 0),
    tag TEXT NOT NULL,
    PRIMARY KEY (subject_id, position),
    UNIQUE (subject_id, tag)
);

CREATE INDEX collections_by_date ON collections(date DESC, subject_id);
CREATE INDEX collections_by_rating ON collections(rating);
CREATE INDEX tags_by_name ON collection_tags(tag, subject_id);

-- Reference subjects and character/person IDs belong to separate namespaces. The complete JSON
-- payload preserves infobox structure without inventing collection fields.
CREATE TABLE catalog_entities (
    entity_type TEXT NOT NULL CHECK (entity_type IN ('subject', 'character', 'person')),
    entity_id INTEGER NOT NULL CHECK (entity_id > 0),
    record_json TEXT NOT NULL,
    PRIMARY KEY (entity_type, entity_id)
);
