# Database schema snapshot

This directory retains only `toirprof_2026-11-10_schema.sql`, a schema-only
PostgreSQL snapshot with no table rows.

Full SQL/custom backups from a local database are intentionally excluded from
Git history because they may contain user records. Keep any local backup outside
the repository. The reproducible demo database is created from the project
sources in `db/sql/01_schema.sql` through `04_seed.sql`; run `05_verify.sql` to
check it.

## Restore the schema snapshot

The archive snapshot is intended for a new, empty database:

```text
docker exec toirprof-postgres psql -X -U toirprof -d postgres -c "CREATE DATABASE toirprof_restored;"
docker exec toirprof-postgres psql -X -U toirprof -d toirprof_restored -v ON_ERROR_STOP=1 -f /sql/toirprof_2026-11-10_schema.sql
```

For development and demo setup, prefer the current source SQL files under
`db/sql/`; this snapshot may not reflect later schema changes.
