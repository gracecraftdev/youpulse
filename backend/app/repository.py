import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID

from .models import AnalysisResult, AnalysisSummary, Dashboard, Event, IncidentRecord, Severity


class AnalysisRepository:
    def __init__(self, path: Path) -> None:
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS analyses (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS analyses_created_at
                ON analyses (created_at DESC, id DESC)
            """)
            connection.execute("BEGIN IMMEDIATE")
            legacy = connection.execute("""
                SELECT payload FROM analyses
                WHERE EXISTS (
                    SELECT 1 FROM json_each(payload, '$.incidents')
                    WHERE json_type(value, '$.id') IS NULL
                )
            """).fetchall()
            for (payload,) in legacy:
                result = AnalysisResult.model_validate_json(payload)
                connection.execute(
                    "UPDATE analyses SET payload = ? WHERE id = ?",
                    (result.model_dump_json(), str(result.id)),
                )
            connection.execute("""
                CREATE VIEW IF NOT EXISTS event_snapshots AS
                SELECT json_extract(event.value, '$.id') AS id, event.value AS payload,
                       json_extract(event.value, '$.observed_at') AS observed_at,
                       analyses.created_at AS analysis_created_at, analyses.id AS analysis_id
                FROM analyses, json_each(analyses.payload, '$.events') AS event
            """)
            connection.execute("""
                CREATE VIEW IF NOT EXISTS incident_records AS
                SELECT json_extract(incident.value, '$.id') AS id,
                       json_extract(incident.value, '$.severity') AS severity,
                       json_set(incident.value, '$.analysis_id', analyses.id) AS payload,
                       analyses.created_at AS analysis_created_at
                FROM analyses, json_each(analyses.payload, '$.incidents') AS incident
            """)

    def ping(self) -> None:
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("SELECT 1 FROM analyses LIMIT 1").fetchone()

    def save(self, result: AnalysisResult) -> None:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                "INSERT INTO analyses (id, created_at, payload) VALUES (?, ?, ?)",
                (str(result.id), result.created_at.isoformat(timespec="microseconds"), result.model_dump_json()),
            )

    def get(self, analysis_id: UUID) -> AnalysisResult | None:
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                "SELECT payload FROM analyses WHERE id = ?", (str(analysis_id),)
            ).fetchone()
        return AnalysisResult.model_validate_json(row[0]) if row else None

    def list(self, limit: int, offset: int) -> list[AnalysisSummary]:
        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute(
                "SELECT payload FROM analyses ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [AnalysisSummary.model_validate_json(payload) for (payload,) in rows]

    def latest_events(self) -> list[Event]:
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                "SELECT payload FROM analyses ORDER BY created_at DESC, id DESC LIMIT 1"
            ).fetchone()
        return AnalysisResult.model_validate_json(row[0]).events if row else []

    def list_events(self, limit: int, offset: int) -> list[Event]:
        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute("""
                WITH ranked AS (
                    SELECT id, payload, observed_at, row_number() OVER (
                        PARTITION BY id ORDER BY analysis_created_at DESC, analysis_id DESC
                    ) AS position
                    FROM event_snapshots
                )
                SELECT payload FROM ranked WHERE position = 1
                ORDER BY julianday(observed_at) DESC, id DESC LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()
        return [Event.model_validate_json(payload) for (payload,) in rows]

    def list_incidents(self, limit: int, offset: int) -> list[IncidentRecord]:
        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute("""
                SELECT payload FROM incident_records
                ORDER BY analysis_created_at DESC, id DESC LIMIT ? OFFSET ?
            """, (limit, offset)).fetchall()
        return [IncidentRecord.model_validate_json(payload) for (payload,) in rows]

    def get_incident(self, incident_id: UUID) -> IncidentRecord | None:
        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                "SELECT payload FROM incident_records WHERE id = ?", (str(incident_id),)
            ).fetchone()
        return IncidentRecord.model_validate_json(row[0]) if row else None

    def dashboard(self) -> Dashboard:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("BEGIN")
            total_analyses, total_simulations = connection.execute("""
                SELECT count(*), count(json_extract(payload, '$.scenario')) FROM analyses
            """).fetchone()
            (total_events,) = connection.execute("SELECT count(DISTINCT id) FROM event_snapshots").fetchone()
            groups = connection.execute(
                "SELECT severity, count(*) FROM incident_records GROUP BY severity"
            ).fetchall()
            latest = connection.execute(
                "SELECT payload FROM analyses ORDER BY created_at DESC, id DESC LIMIT 1"
            ).fetchone()

        counts = {severity: 0 for severity in Severity}
        counts.update({Severity(severity): count for severity, count in groups})
        return Dashboard(
            total_events=total_events,
            total_incidents=sum(counts.values()),
            total_analyses=total_analyses,
            total_simulations=total_simulations,
            incidents_by_severity=counts,
            latest_analysis=AnalysisSummary.model_validate_json(latest[0]) if latest else None,
        )

    def reset(self) -> None:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute("DELETE FROM analyses")
