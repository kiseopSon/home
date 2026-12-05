CREATE TABLE runs (id TEXT PRIMARY KEY, source TEXT NOT NULL, mode TEXT NOT NULL, started TEXT NOT NULL, finished TEXT, status TEXT NOT NULL, fetched INTEGER NOT NULL DEFAULT 0, added INTEGER NOT NULL DEFAULT 0);
--> statement-breakpoint
CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, time TEXT NOT NULL, stage TEXT NOT NULL, detail TEXT NOT NULL);
--> statement-breakpoint
CREATE TABLE jobs (source TEXT NOT NULL, external_id TEXT NOT NULL, title TEXT NOT NULL, company TEXT NOT NULL, url TEXT NOT NULL, published TEXT, first_seen TEXT NOT NULL, first_run_id TEXT NOT NULL, PRIMARY KEY(source,external_id));
--> statement-breakpoint
CREATE INDEX jobs_first_seen ON jobs(first_seen);
--> statement-breakpoint
CREATE TABLE job_tags (source TEXT NOT NULL, external_id TEXT NOT NULL, tag TEXT NOT NULL, PRIMARY KEY(source,external_id,tag), FOREIGN KEY(source,external_id) REFERENCES jobs(source,external_id));
--> statement-breakpoint
CREATE TABLE leases (source TEXT PRIMARY KEY, token TEXT NOT NULL, expires TEXT NOT NULL);
