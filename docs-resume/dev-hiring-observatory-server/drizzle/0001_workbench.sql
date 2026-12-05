CREATE TABLE approved_ips (ip TEXT PRIMARY KEY, approved_at TEXT NOT NULL);
--> statement-breakpoint
CREATE TABLE posting_inputs (source TEXT NOT NULL, external_id TEXT NOT NULL, raw TEXT NOT NULL, PRIMARY KEY(source,external_id));
--> statement-breakpoint
CREATE TABLE posting_analysis (source TEXT NOT NULL, external_id TEXT NOT NULL, processed TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(source,external_id));
--> statement-breakpoint
CREATE TABLE extraction_targets (id TEXT PRIMARY KEY, owner TEXT NOT NULL, url TEXT NOT NULL, created TEXT NOT NULL, state TEXT NOT NULL, result TEXT NOT NULL DEFAULT '{}');
--> statement-breakpoint
CREATE TABLE resumes (owner TEXT PRIMARY KEY, content TEXT NOT NULL, edited TEXT NOT NULL);
--> statement-breakpoint
CREATE TABLE applications (id TEXT PRIMARY KEY, owner TEXT NOT NULL, source TEXT NOT NULL, external_id TEXT NOT NULL, title TEXT NOT NULL, role TEXT NOT NULL, mode TEXT NOT NULL, resume TEXT NOT NULL, submitted TEXT NOT NULL, status TEXT NOT NULL, first_read TEXT, reason TEXT, UNIQUE(owner,source,external_id));
--> statement-breakpoint
CREATE TABLE application_history (id INTEGER PRIMARY KEY AUTOINCREMENT, application_id TEXT NOT NULL, status TEXT NOT NULL, time TEXT NOT NULL, reason TEXT, FOREIGN KEY(application_id) REFERENCES applications(id));
--> statement-breakpoint
CREATE TABLE processing_cycles (id TEXT PRIMARY KEY, started TEXT NOT NULL, finished TEXT, count INTEGER NOT NULL DEFAULT 0);
