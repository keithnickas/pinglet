CREATE INDEX IF NOT EXISTS idx_jobs_source ON jobs(source);
CREATE INDEX IF NOT EXISTS idx_jobs_company ON jobs(company);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_jobs_alignment_score ON jobs(alignment_score);
CREATE INDEX IF NOT EXISTS idx_jobs_created_at ON jobs(created_at);
