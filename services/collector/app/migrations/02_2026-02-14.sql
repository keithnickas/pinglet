ALTER TABLE jobs ADD COLUMN source_job_id TEXT;
ALTER TABLE jobs ADD COLUMN raw_payload_json TEXT;
ALTER TABLE jobs ADD COLUMN normalized_job_json TEXT;
ALTER TABLE jobs ADD COLUMN alignment_result_json TEXT;
ALTER TABLE jobs ADD COLUMN alignment_score INTEGER;
ALTER TABLE jobs ADD COLUMN alignment_version TEXT;
ALTER TABLE jobs ADD COLUMN normalized_at INTEGER;
ALTER TABLE jobs ADD COLUMN aligned_at INTEGER;
