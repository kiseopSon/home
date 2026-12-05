CREATE TABLE detail_queue (
  source TEXT NOT NULL,
  external_id TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('queued','running','done','error')),
  queued_at TEXT NOT NULL,
  started_at TEXT,
  token TEXT,
  result TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY(source,external_id),
  FOREIGN KEY(source,external_id) REFERENCES jobs(source,external_id)
);
--> statement-breakpoint
CREATE INDEX detail_queue_state ON detail_queue(state,queued_at);
