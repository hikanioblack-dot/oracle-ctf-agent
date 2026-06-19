from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import oracledb


@dataclass
class SqlResult:
    ok: bool
    statement: str
    rows: list[dict[str, Any]] | None = None
    rowcount: int | None = None
    error: str | None = None


class OracleTool:
    def __init__(self, user: str, password: str, dsn: str) -> None:
        self.user = user
        self.password = password
        self.dsn = dsn
        self._connection: oracledb.Connection | None = None

    @property
    def identity(self) -> str:
        return f"{self.user}@{self.dsn}"

    def connect(self) -> None:
        self.close()
        self._connection = oracledb.connect(
            user=self.user,
            password=self.password,
            dsn=self.dsn,
        )

    def reconnect(self, user: str, password: str) -> str:
        self.user = user
        self.password = password
        self.connect()
        return f"Connected as {self.identity}"

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    def run_sql(self, statement: str) -> SqlResult:
        statement = statement.strip().rstrip(";")
        if not statement:
            return SqlResult(ok=False, statement=statement, error="Empty SQL statement.")

        try:
            if self._connection is None:
                self.connect()

            assert self._connection is not None
            with self._connection.cursor() as cursor:
                cursor.execute(statement)
                if cursor.description:
                    columns = [col[0] for col in cursor.description]
                    rows = [
                        dict(zip(columns, row, strict=False))
                        for row in cursor.fetchmany(numRows=100)
                    ]
                    return SqlResult(ok=True, statement=statement, rows=rows)

                self._connection.commit()
                return SqlResult(ok=True, statement=statement, rowcount=cursor.rowcount)

        except Exception as exc:
            return SqlResult(ok=False, statement=statement, error=str(exc))

    def fetch_one_value(self, statement: str, column: str) -> str | None:
        result = self.run_sql(statement)
        if not result.ok or not result.rows:
            return None
        value = result.rows[0].get(column)
        return None if value is None else str(value)
