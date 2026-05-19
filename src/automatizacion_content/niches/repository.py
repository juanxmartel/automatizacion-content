import json

from psycopg import errors as pg_errors
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from automatizacion_content.niches.schemas import (
    Niche,
    NicheCreate,
    NichePatch,
    NicheSource,
    NicheSummary,
)
from automatizacion_content.niches.security import validate_sources


class NicheConflictError(Exception):
    pass


class NicheRepository:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    @staticmethod
    def _row_to_niche(row: dict) -> Niche:
        sources_raw = row["sources"]
        if isinstance(sources_raw, str):
            sources_raw = json.loads(sources_raw)
        return Niche(
            slug=row["slug"],
            name=row["name"],
            description=row["description"],
            sources=[NicheSource(**s) for s in sources_raw],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    async def create(self, payload: NicheCreate) -> Niche:
        sources_dicts = [s.model_dump() for s in payload.sources]
        await validate_sources(sources_dicts)
        try:
            async with self._pool.connection() as conn:
                async with conn.cursor(row_factory=dict_row) as cur:
                    await cur.execute(
                        """
                        INSERT INTO niches (slug, name, description, sources)
                        VALUES (%s, %s, %s, %s::jsonb)
                        RETURNING slug, name, description, sources, created_at, updated_at
                        """,
                        (
                            payload.slug,
                            payload.name,
                            payload.description,
                            json.dumps(sources_dicts),
                        ),
                    )
                    row = await cur.fetchone()
            return self._row_to_niche(row)  # type: ignore[arg-type]
        except pg_errors.UniqueViolation as exc:
            raise NicheConflictError(f"slug '{payload.slug}' already exists") from exc

    async def get(self, slug: str) -> Niche | None:
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT slug, name, description, sources, created_at, updated_at
                    FROM niches WHERE slug = %s
                    """,
                    (slug.lower(),),
                )
                row = await cur.fetchone()
        return self._row_to_niche(row) if row else None

    async def list_all(self) -> list[NicheSummary]:
        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(
                    """
                    SELECT slug, name, description,
                           jsonb_array_length(sources) AS source_count,
                           updated_at
                    FROM niches
                    ORDER BY updated_at DESC
                    """
                )
                rows = await cur.fetchall()
        return [
            NicheSummary(
                slug=r["slug"],
                name=r["name"],
                description=r["description"],
                source_count=r["source_count"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    async def list_slugs(self) -> list[str]:
        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT slug FROM niches ORDER BY slug")
                rows = await cur.fetchall()
        return [r[0] for r in rows]

    async def update(self, slug: str, patch: NichePatch) -> Niche | None:
        fields: list[str] = []
        values: list = []
        if patch.name is not None:
            fields.append("name = %s")
            values.append(patch.name)
        if patch.description is not None:
            fields.append("description = %s")
            values.append(patch.description)
        if patch.sources is not None:
            sources_dicts = [s.model_dump() for s in patch.sources]
            await validate_sources(sources_dicts)
            fields.append("sources = %s::jsonb")
            values.append(json.dumps(sources_dicts))

        if not fields:
            return await self.get(slug)

        fields.append("updated_at = NOW()")
        sql = (
            "UPDATE niches SET "
            + ", ".join(fields)
            + " WHERE slug = %s "
            + "RETURNING slug, name, description, sources, created_at, updated_at"
        )
        values.append(slug.lower())

        async with self._pool.connection() as conn:
            async with conn.cursor(row_factory=dict_row) as cur:
                await cur.execute(sql, values)
                row = await cur.fetchone()
        return self._row_to_niche(row) if row else None

    async def delete(self, slug: str) -> bool:
        async with self._pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("DELETE FROM niches WHERE slug = %s", (slug.lower(),))
                return cur.rowcount > 0
