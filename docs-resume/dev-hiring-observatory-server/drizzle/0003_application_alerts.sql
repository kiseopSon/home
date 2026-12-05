CREATE TABLE application_alert_reads (
  history_id INTEGER PRIMARY KEY REFERENCES application_history(id) ON DELETE CASCADE,
  read_at TEXT NOT NULL
);
--> statement-breakpoint
CREATE INDEX application_alert_history ON application_history(application_id,id);
--> statement-breakpoint
CREATE INDEX application_alert_owner ON applications(owner,mode,id);
