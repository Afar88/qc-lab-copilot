from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from app.config import Settings
from app.data.dairy_specs import HISTORICAL_SEED_LOTS
from app.data.haccp_sops import HACCP_SOP_DOCUMENTS
from app.models import RunState, SOPCitation
from app.services.embeddings import EMBEDDING_DIM, cosine_similarity, embed_text, local_deterministic_embedding


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _vector_literal(vec: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in vec) + "]"


class StorageRepository:
    """Unified persistence and vector memory layer.

    Uses PostgreSQL + pgvector when DATABASE_URL is configured (e.g., Neon free tier),
    and falls back automatically to local SQLite + exact cosine similarity for zero-config
    local development and automated tests.
    """

    def __init__(self, settings: Settings):
        self.settings = settings
        self.use_postgres = settings.use_postgres
        self.backend_name = "postgresql+pgvector" if self.use_postgres else "sqlite+vector-fallback"

    def _pg_connect(self):
        import psycopg

        return psycopg.connect(self.settings.database_url, autocommit=True)

    def _sqlite_connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.settings.sqlite_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        if self.use_postgres:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                    cur.execute(
                        f"""
                        CREATE TABLE IF NOT EXISTS sop_documents (
                            doc_id TEXT PRIMARY KEY,
                            title TEXT NOT NULL,
                            section TEXT NOT NULL,
                            content TEXT NOT NULL,
                            embedding vector({EMBEDDING_DIM}) NOT NULL
                        );
                        """
                    )
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS lot_history (
                            lot_id TEXT PRIMARY KEY,
                            product_code TEXT NOT NULL,
                            production_line TEXT NOT NULL,
                            sampled_at TEXT NOT NULL,
                            disposition TEXT NOT NULL,
                            analytes_json JSONB NOT NULL
                        );
                        """
                    )
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS workflow_runs (
                            run_id TEXT PRIMARY KEY,
                            lot_id TEXT NOT NULL,
                            product_code TEXT NOT NULL,
                            status TEXT NOT NULL,
                            final_disposition TEXT,
                            state_json JSONB NOT NULL,
                            created_at TEXT NOT NULL,
                            updated_at TEXT NOT NULL
                        );
                        """
                    )
                    cur.execute(
                        """
                        CREATE TABLE IF NOT EXISTS run_checkpoints (
                            id SERIAL PRIMARY KEY,
                            run_id TEXT NOT NULL,
                            node_name TEXT NOT NULL,
                            attempt INTEGER NOT NULL,
                            state_json JSONB NOT NULL,
                            created_at TEXT NOT NULL
                        );
                        """
                    )
        else:
            with self._sqlite_connect() as conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS sop_documents (
                        doc_id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        section TEXT NOT NULL,
                        content TEXT NOT NULL,
                        embedding_json TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS lot_history (
                        lot_id TEXT PRIMARY KEY,
                        product_code TEXT NOT NULL,
                        production_line TEXT NOT NULL,
                        sampled_at TEXT NOT NULL,
                        disposition TEXT NOT NULL,
                        analytes_json TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS workflow_runs (
                        run_id TEXT PRIMARY KEY,
                        lot_id TEXT NOT NULL,
                        product_code TEXT NOT NULL,
                        status TEXT NOT NULL,
                        final_disposition TEXT,
                        state_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE TABLE IF NOT EXISTS run_checkpoints (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id TEXT NOT NULL,
                        node_name TEXT NOT NULL,
                        attempt INTEGER NOT NULL,
                        state_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    """
                )
                conn.commit()

    async def seed_initial_data(self, allow_remote_embeddings: bool = False) -> None:
        """Seed HACCP SOP corpus and historical dairy lots idempotently."""
        for doc in HACCP_SOP_DOCUMENTS:
            text_for_embed = f"{doc['title']} {doc['section']} {doc['content']}"
            if allow_remote_embeddings:
                vec, _ = await embed_text(text_for_embed, self.settings, allow_remote=True)
            else:
                vec = local_deterministic_embedding(text_for_embed, EMBEDDING_DIM)

            if self.use_postgres:
                with self._pg_connect() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO sop_documents (doc_id, title, section, content, embedding)
                            VALUES (%s, %s, %s, %s, %s::vector)
                            ON CONFLICT (doc_id) DO NOTHING;
                            """,
                            (doc["doc_id"], doc["title"], doc["section"], doc["content"], _vector_literal(vec)),
                        )
            else:
                with self._sqlite_connect() as conn:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO sop_documents (doc_id, title, section, content, embedding_json)
                        VALUES (?, ?, ?, ?, ?);
                        """,
                        (doc["doc_id"], doc["title"], doc["section"], doc["content"], json.dumps(vec)),
                    )
                    conn.commit()

        for lot in HISTORICAL_SEED_LOTS:
            self.record_lot_history(
                lot_id=lot["lot_id"],
                product_code=lot["product_code"],
                production_line=lot["production_line"],
                sampled_at=lot["sampled_at"],
                disposition=lot["disposition"],
                analytes=lot["analytes"],
                overwrite=False,
            )

    async def search_sops(
        self, query_text: str, top_k: int = 3, allow_remote: bool = False
    ) -> list[SOPCitation]:
        """Semantic vector search over HACCP SOPs & historical CAPAs."""
        if allow_remote:
            q_vec, _ = await embed_text(query_text, self.settings, allow_remote=True)
        else:
            q_vec = local_deterministic_embedding(query_text, EMBEDDING_DIM)

        if self.use_postgres:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT doc_id, title, section, content,
                               1 - (embedding <=> %s::vector) AS similarity
                        FROM sop_documents
                        ORDER BY embedding <=> %s::vector
                        LIMIT %s;
                        """,
                        (_vector_literal(q_vec), _vector_literal(q_vec), top_k),
                    )
                    rows = cur.fetchall()
            return [
                SOPCitation(
                    doc_id=r[0],
                    title=r[1],
                    section=r[2],
                    snippet=r[3][:280] + ("..." if len(r[3]) > 280 else ""),
                    similarity=round(float(r[4]), 4),
                )
                for r in rows
            ]

        # SQLite vector similarity fallback
        with self._sqlite_connect() as conn:
            rows = conn.execute(
                "SELECT doc_id, title, section, content, embedding_json FROM sop_documents;"
            ).fetchall()

        scored: list[tuple[float, Any]] = []
        for r in rows:
            doc_vec = json.loads(r["embedding_json"])
            sim = cosine_similarity(q_vec, doc_vec)
            scored.append((sim, r))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            SOPCitation(
                doc_id=r["doc_id"],
                title=r["title"],
                section=r["section"],
                snippet=r["content"][:280] + ("..." if len(r["content"]) > 280 else ""),
                similarity=round(float(sim), 4),
            )
            for sim, r in scored[:top_k]
        ]

    def record_lot_history(
        self,
        lot_id: str,
        product_code: str,
        production_line: str,
        sampled_at: str,
        disposition: str,
        analytes: dict[str, float],
        overwrite: bool = True,
    ) -> None:
        payload = json.dumps(analytes)
        if self.use_postgres:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    if overwrite:
                        cur.execute(
                            """
                            INSERT INTO lot_history (lot_id, product_code, production_line, sampled_at, disposition, analytes_json)
                            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                            ON CONFLICT (lot_id) DO UPDATE SET
                                disposition = EXCLUDED.disposition,
                                analytes_json = EXCLUDED.analytes_json,
                                sampled_at = EXCLUDED.sampled_at;
                            """,
                            (lot_id, product_code, production_line, sampled_at, disposition, payload),
                        )
                    else:
                        cur.execute(
                            """
                            INSERT INTO lot_history (lot_id, product_code, production_line, sampled_at, disposition, analytes_json)
                            VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                            ON CONFLICT (lot_id) DO NOTHING;
                            """,
                            (lot_id, product_code, production_line, sampled_at, disposition, payload),
                        )
        else:
            with self._sqlite_connect() as conn:
                sql = (
                    """
                    INSERT OR REPLACE INTO lot_history
                        (lot_id, product_code, production_line, sampled_at, disposition, analytes_json)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """
                    if overwrite
                    else """
                    INSERT OR IGNORE INTO lot_history
                        (lot_id, product_code, production_line, sampled_at, disposition, analytes_json)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """
                )
                conn.execute(sql, (lot_id, product_code, production_line, sampled_at, disposition, payload))
                conn.commit()

    def get_historical_lots(
        self, product_code: str, production_line: str | None = None, limit: int = 12
    ) -> list[dict]:
        """Return historical lots ordered oldest -> newest for drift analysis."""
        if self.use_postgres:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    if production_line:
                        cur.execute(
                            """
                            SELECT lot_id, product_code, production_line, sampled_at, disposition, analytes_json
                            FROM lot_history
                            WHERE product_code = %s AND production_line = %s
                            ORDER BY sampled_at ASC
                            LIMIT %s;
                            """,
                            (product_code, production_line, limit),
                        )
                    else:
                        cur.execute(
                            """
                            SELECT lot_id, product_code, production_line, sampled_at, disposition, analytes_json
                            FROM lot_history
                            WHERE product_code = %s
                            ORDER BY sampled_at ASC
                            LIMIT %s;
                            """,
                            (product_code, limit),
                        )
                    rows = cur.fetchall()
            return [
                {
                    "lot_id": r[0],
                    "product_code": r[1],
                    "production_line": r[2],
                    "sampled_at": r[3],
                    "disposition": r[4],
                    "analytes": r[5] if isinstance(r[5], dict) else json.loads(r[5]),
                }
                for r in rows
            ]

        with self._sqlite_connect() as conn:
            if production_line:
                rows = conn.execute(
                    """
                    SELECT lot_id, product_code, production_line, sampled_at, disposition, analytes_json
                    FROM lot_history
                    WHERE product_code = ? AND production_line = ?
                    ORDER BY sampled_at ASC
                    LIMIT ?;
                    """,
                    (product_code, production_line, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT lot_id, product_code, production_line, sampled_at, disposition, analytes_json
                    FROM lot_history
                    WHERE product_code = ?
                    ORDER BY sampled_at ASC
                    LIMIT ?;
                    """,
                    (product_code, limit),
                ).fetchall()

        return [
            {
                "lot_id": r["lot_id"],
                "product_code": r["product_code"],
                "production_line": r["production_line"],
                "sampled_at": r["sampled_at"],
                "disposition": r["disposition"],
                "analytes": json.loads(r["analytes_json"]),
            }
            for r in rows
        ]

    def save_run(self, state: RunState) -> None:
        now = _now_iso()
        state_json = state.model_dump_json()
        disp = state.final_disposition.value if state.final_disposition else None
        if self.use_postgres:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO workflow_runs
                            (run_id, lot_id, product_code, status, final_disposition, state_json, created_at, updated_at)
                        VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s)
                        ON CONFLICT (run_id) DO UPDATE SET
                            status = EXCLUDED.status,
                            final_disposition = EXCLUDED.final_disposition,
                            state_json = EXCLUDED.state_json,
                            updated_at = EXCLUDED.updated_at;
                        """,
                        (state.run_id, state.lot_id, state.product_code, state.status, disp, state_json, state.started_at, now),
                    )
        else:
            with self._sqlite_connect() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO workflow_runs
                        (run_id, lot_id, product_code, status, final_disposition, state_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (state.run_id, state.lot_id, state.product_code, state.status, disp, state_json, state.started_at, now),
                )
                conn.commit()

    def get_run(self, run_id: str) -> RunState | None:
        if self.use_postgres:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT state_json FROM workflow_runs WHERE run_id = %s;", (run_id,))
                    row = cur.fetchone()
            if not row:
                return None
            data = row[0] if isinstance(row[0], dict) else json.loads(row[0])
            return RunState.model_validate(data)

        with self._sqlite_connect() as conn:
            row = conn.execute("SELECT state_json FROM workflow_runs WHERE run_id = ?;", (run_id,)).fetchone()
        if not row:
            return None
        return RunState.model_validate_json(row["state_json"])

    def list_runs(self, limit: int = 25) -> list[dict]:
        if self.use_postgres:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT run_id, lot_id, product_code, status, final_disposition, created_at, updated_at
                        FROM workflow_runs
                        ORDER BY created_at DESC
                        LIMIT %s;
                        """,
                        (limit,),
                    )
                    rows = cur.fetchall()
            return [
                {
                    "run_id": r[0],
                    "lot_id": r[1],
                    "product_code": r[2],
                    "status": r[3],
                    "final_disposition": r[4],
                    "created_at": r[5],
                    "updated_at": r[6],
                }
                for r in rows
            ]

        with self._sqlite_connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id, lot_id, product_code, status, final_disposition, created_at, updated_at
                FROM workflow_runs
                ORDER BY created_at DESC
                LIMIT ?;
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_checkpoint(self, run_id: str, node_name: str, attempt: int, state: RunState) -> None:
        now = _now_iso()
        state_json = state.model_dump_json()
        if self.use_postgres:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO run_checkpoints (run_id, node_name, attempt, state_json, created_at)
                        VALUES (%s, %s, %s, %s::jsonb, %s);
                        """,
                        (run_id, node_name, attempt, state_json, now),
                    )
        else:
            with self._sqlite_connect() as conn:
                conn.execute(
                    """
                    INSERT INTO run_checkpoints (run_id, node_name, attempt, state_json, created_at)
                    VALUES (?, ?, ?, ?, ?);
                    """,
                    (run_id, node_name, attempt, state_json, now),
                )
                conn.commit()

    def get_checkpoints(self, run_id: str) -> list[dict]:
        if self.use_postgres:
            with self._pg_connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT id, node_name, attempt, created_at
                        FROM run_checkpoints
                        WHERE run_id = %s
                        ORDER BY id ASC;
                        """,
                        (run_id,),
                    )
                    rows = cur.fetchall()
            return [{"id": r[0], "node_name": r[1], "attempt": r[2], "created_at": r[3]} for r in rows]

        with self._sqlite_connect() as conn:
            rows = conn.execute(
                """
                SELECT id, node_name, attempt, created_at
                FROM run_checkpoints
                WHERE run_id = ?
                ORDER BY id ASC;
                """,
                (run_id,),
            ).fetchall()
        return [dict(r) for r in rows]
