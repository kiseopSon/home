import { DatabaseSync } from 'node:sqlite';
import { mkdirSync, readdirSync, readFileSync } from 'node:fs';
import { dirname } from 'node:path';

export function openDatabase(file) {
  mkdirSync(dirname(file), { recursive: true, mode: 0o700 });
  const sqlite = new DatabaseSync(file);
  sqlite.exec('PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000; PRAGMA foreign_keys=ON');
  sqlite.exec('CREATE TABLE IF NOT EXISTS server_migrations (name TEXT PRIMARY KEY)');
  const migrations = new URL('../drizzle/', import.meta.url);

  function transaction(action) {
    sqlite.exec('BEGIN IMMEDIATE');
    try {
      const result = action();
      sqlite.exec('COMMIT');
      return result;
    } catch (error) {
      sqlite.exec('ROLLBACK');
      throw error;
    }
  }

  transaction(() => {
    const seen = sqlite.prepare('SELECT 1 FROM server_migrations WHERE name=?');
    const mark = sqlite.prepare('INSERT INTO server_migrations VALUES (?)');
    for (const name of readdirSync(migrations).filter(name => name.endsWith('.sql')).sort()) {
      if (seen.get(name)) continue;
      sqlite.exec(readFileSync(new URL(name, migrations), 'utf8'));
      mark.run(name);
    }
  });

  function statement(sql, params = []) {
    const query = sqlite.prepare(sql);
    return {
      bind: (...values) => statement(sql, values),
      first: () => query.get(...params) ?? null,
      all: () => ({ results: query.all(...params) }),
      run() {
        if (query.columns().length) {
          return { results: query.all(...params), meta: { changes: 0 } };
        }
        const { changes, lastInsertRowid } = query.run(...params);
        return { results: [], meta: { changes, last_row_id: lastInsertRowid } };
      },
    };
  }

  return {
    prepare: statement,
    batch: statements => transaction(() => statements.map(query => query.run())),
    close: () => sqlite.close(),
  };
}
