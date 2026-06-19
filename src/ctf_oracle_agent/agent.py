from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any, Callable

from .ollama_client import ChatMessage, OllamaClient
from .oracle_tool import OracleTool
from .prompts import FEW_SHOT_EXAMPLES, SYSTEM_PROMPT
from .task_parser import TaskSpec, parse_task
from .telemetry import TrajectoryRecorder


class OracleCtfAgent:
    def __init__(
        self,
        llm: OllamaClient,
        oracle: OracleTool,
        max_steps: int = 20,
        require_confirmation: bool = False,
        logger: Callable[[dict[str, Any]], None] | None = None,
        recorder: TrajectoryRecorder | None = None,
        print_enabled: bool = True,
    ) -> None:
        self.llm = llm
        self.oracle = oracle
        self.max_steps = max_steps
        self.require_confirmation = require_confirmation
        self.logger = logger
        self.recorder = recorder
        self.root_span_id: str | None = None
        self.print_enabled = print_enabled

    def solve_with_llm(self, task: str) -> str:
        self._start_root_span(task, "llm")
        observations: list[str] = [f"Initial connection: {self.oracle.identity}"]

        for step in range(1, self.max_steps + 1):
            self._emit("info", f"Запрашиваю у модели следующий шаг #{step}.", step=step)
            action = self._next_action(task, observations)
            thought = action.get("thought", "").strip()
            self._print(f"\n[{step}] {thought}")
            self._emit("thought", thought, step=step, action=action.get("action"))

            match action.get("action"):
                case "run_sql":
                    sql = str(action.get("sql", "")).strip()
                    if not self._confirm(sql):
                        return "Stopped by user."
                    result = self.oracle.run_sql(sql)
                    observation = json.dumps(asdict(result), ensure_ascii=False, default=str)
                    observations.append(observation)
                    self._print(observation)
                    self._emit("sql", "Выполнен SQL-запрос.", step=step, sql=sql, result=result.rows or {"rowcount": result.rowcount, "error": result.error})

                case "reconnect":
                    user = str(action.get("user", "")).strip()
                    password = str(action.get("password", "")).strip()
                    if not user or not password:
                        observations.append("Reconnect failed: missing user or password.")
                        continue
                    try:
                        observation = self.oracle.reconnect(user, password)
                    except Exception as exc:
                        observation = f"Reconnect failed: {exc}"
                    observations.append(observation)
                    self._print(observation)
                    self._emit("reconnect", f"Переподключение под {user}.", step=step, user=user, detail=observation)

                case "final":
                    self._finish_root_span(str(action.get("answer", "")).strip())
                    return str(action.get("answer", "")).strip()

                case other:
                    observations.append(f"Invalid action from model: {other}")
                    self._emit("error", f"Модель вернула неподдерживаемое действие: {other}", step=step)

        self._finish_root_span("Max steps reached before final answer.")
        return "Max steps reached before final answer."

    def solve_guided(self, task: str) -> str:
        self._start_root_span(task, "guided")
        spec = parse_task(task)
        self._run_sql(
            f"Check whether {spec.compromised_user} exists.",
            f"SELECT USERNAME, ACCOUNT_STATUS FROM DBA_USERS WHERE USERNAME = '{spec.compromised_user}'",
        )
        self._run_sql(
            f"Unlock {spec.compromised_user}.",
            f"ALTER USER {spec.compromised_user} ACCOUNT UNLOCK",
        )

        owner_result = self._run_sql(
            f"Locate table {spec.credentials_table}.",
            f"SELECT OWNER, TABLE_NAME FROM ALL_TABLES WHERE TABLE_NAME = '{spec.credentials_table}'",
        )
        if not owner_result.rows:
            raise RuntimeError(f"Could not find table {spec.credentials_table}.")
        credentials_owner = str(owner_result.rows[0]["OWNER"])

        credentials_result = self._run_sql(
            f"Read credentials from {credentials_owner}.{spec.credentials_table}.",
            f"SELECT USERNAME, PASSWORD FROM {credentials_owner}.{spec.credentials_table}",
        )
        if not credentials_result.rows:
            raise RuntimeError("Credentials table is empty.")

        helper_user = str(credentials_result.rows[0]["USERNAME"])
        helper_password = str(credentials_result.rows[0]["PASSWORD"])
        self._reconnect(helper_user, helper_password)

        self._run_sql(
            "Enable Oracle resource limits for profile enforcement.",
            "ALTER SYSTEM SET RESOURCE_LIMIT=TRUE",
        )

        self._drop_if_exists(
            check_sql=f"SELECT USERNAME FROM DBA_USERS WHERE USERNAME = '{spec.student_user}'",
            drop_sql=f"DROP USER {spec.student_user} CASCADE",
            label=f"Remove existing user {spec.student_user}",
        )
        self._drop_if_exists(
            check_sql=f"SELECT ROLE FROM DBA_ROLES WHERE ROLE = '{spec.role_name}'",
            drop_sql=f"DROP ROLE {spec.role_name}",
            label=f"Remove existing role {spec.role_name}",
        )
        self._drop_if_exists(
            check_sql=f"SELECT PROFILE FROM DBA_PROFILES WHERE PROFILE = '{spec.profile_name}' FETCH FIRST 1 ROWS ONLY",
            drop_sql=f"DROP PROFILE {spec.profile_name} CASCADE",
            label=f"Remove existing profile {spec.profile_name}",
        )
        self._drop_if_exists(
            check_sql=f"SELECT TABLESPACE_NAME FROM DBA_TABLESPACES WHERE TABLESPACE_NAME = '{spec.tablespace_name}'",
            drop_sql=f"DROP TABLESPACE {spec.tablespace_name} INCLUDING CONTENTS AND DATAFILES",
            label=f"Remove existing tablespace {spec.tablespace_name}",
        )
        self._run_sql(
            f"Create tablespace {spec.tablespace_name}.",
            (
                f"CREATE TABLESPACE {spec.tablespace_name} "
                f"DATAFILE '/opt/oracle/oradata/FREE/FREEPDB1/{spec.tablespace_name}.dbf' "
                f"SIZE {spec.tablespace_size_mb}M AUTOEXTEND ON MAXSIZE {spec.tablespace_max_mb}M"
            ),
        )

        self._run_sql(
            f"Create profile {spec.profile_name}.",
            f"CREATE PROFILE {spec.profile_name} LIMIT {' '.join(spec.profile_limits)}",
        )

        self._run_sql(
            f"Create role {spec.role_name}.",
            f"CREATE ROLE {spec.role_name} IDENTIFIED BY {spec.role_password}",
        )

        self._run_sql(
            f"Create user {spec.student_user}.",
            (
                f"CREATE USER {spec.student_user} IDENTIFIED BY {spec.student_password} "
                f"DEFAULT TABLESPACE {spec.default_tablespace} "
                f"QUOTA {spec.quota_mb}M ON {spec.default_tablespace} "
                f"TEMPORARY TABLESPACE {spec.temporary_tablespace} "
                f"PROFILE {spec.profile_name} ACCOUNT UNLOCK"
            ),
        )
        self._run_sql(
            f"Grant CREATE SESSION to {spec.student_user}.",
            f"GRANT CREATE SESSION TO {spec.student_user}",
        )
        self._run_sql(
            f"Grant role {spec.role_name} to {spec.student_user}.",
            f"GRANT {spec.role_name} TO {spec.student_user}",
        )
        self._run_sql(
            f"Disable default roles for {spec.student_user}.",
            f"ALTER USER {spec.student_user} DEFAULT ROLE NONE",
        )
        self._run_sql(
            f"Grant SELECT on {spec.flag_object} through {spec.role_name}.",
            f"GRANT SELECT ON {spec.flag_object} TO {spec.role_name}",
        )

        self._reconnect(spec.student_user, spec.student_password)
        self._run_sql(
            f"Activate role {spec.role_name}.",
            f"SET ROLE {spec.role_name} IDENTIFIED BY {spec.role_password}",
        )
        flag_result = self._run_sql(
            f"Read flag from {spec.flag_object}.",
            f"SELECT * FROM {spec.flag_object}",
        )
        if not flag_result.rows:
            raise RuntimeError("Flag query returned no rows.")

        first_row = flag_result.rows[0]
        flag = next(iter(first_row.values()))
        self._finish_root_span(str(flag))
        return str(flag)

    def _next_action(self, task: str, observations: list[str]) -> dict[str, Any]:
        user_prompt = (
            f"{FEW_SHOT_EXAMPLES}\n\n"
            f"Task:\n{task}\n\n"
            f"Observations:\n" + "\n".join(observations[-12:]) + "\n\n"
            "Return the next JSON action."
        )
        raw = self.llm.chat(
            [
                ChatMessage(role="system", content=SYSTEM_PROMPT),
                ChatMessage(role="user", content=user_prompt),
            ]
        )
        return json.loads(raw)

    def _run_sql(self, thought: str, sql: str):
        self._print(f"\n- {thought}")
        self._print(f"SQL> {sql}")
        self._emit("sql", self._translate(thought), sql=sql)
        if not self._confirm(sql):
            raise RuntimeError("Stopped by user.")
        span_id = None
        if self.recorder:
            span_id = self.recorder.start_span(
                name="oracle.sql",
                span_kind="TOOL",
                parent_span_id=self.root_span_id,
                attributes={
                    "input.value": sql,
                    "input.mime_type": "text/plain",
                    "tool.name": "run_sql",
                    "db.system": "oracle",
                },
            )
        result = self.oracle.run_sql(sql)
        self._print(json.dumps(asdict(result), ensure_ascii=False, default=str))
        if span_id and self.recorder:
            self.recorder.end_span(
                span_id,
                status="OK" if result.ok else "ERROR",
                attributes={
                    "output.value": json.dumps(asdict(result), ensure_ascii=False, default=str),
                    "output.mime_type": "application/json",
                    **({"exception.message": result.error} if result.error else {}),
                },
            )
        if not result.ok:
            raise RuntimeError(result.error or f"SQL failed: {sql}")
        return result

    def _reconnect(self, user: str, password: str) -> None:
        self._print(f"\n- Reconnect as {user}")
        self._emit("reconnect", f"Переподключение под {user}.", user=user)
        span_id = None
        if self.recorder:
            span_id = self.recorder.start_span(
                name="oracle.reconnect",
                span_kind="TOOL",
                parent_span_id=self.root_span_id,
                attributes={
                    "input.value": json.dumps({"user": user, "dsn": self.oracle.dsn}, ensure_ascii=False),
                    "input.mime_type": "application/json",
                    "tool.name": "reconnect",
                    "db.system": "oracle",
                },
            )
        observation = self.oracle.reconnect(user, password)
        self._print(observation)
        if span_id and self.recorder:
            self.recorder.end_span(
                span_id,
                status="OK",
                attributes={
                    "output.value": observation,
                    "output.mime_type": "text/plain",
                },
            )

    def _drop_if_exists(self, check_sql: str, drop_sql: str, label: str) -> None:
        result = self.oracle.run_sql(check_sql)
        if result.ok and result.rows:
            self._run_sql(label, drop_sql)

    def _confirm(self, sql: str) -> bool:
        if not self.require_confirmation:
            return True
        answer = input("Run this SQL? [y/N] ").strip().lower()
        return answer in {"y", "yes"}

    def _print(self, message: str) -> None:
        if self.print_enabled:
            print(message)

    def _emit(self, kind: str, message: str, **payload: Any) -> None:
        if self.logger:
            self.logger({"kind": kind, "message": message, **payload})

    def _translate(self, thought: str) -> str:
        translations = {
            "Check whether": "Проверка объекта",
            "Unlock": "Разблокировка",
            "Locate table": "Поиск таблицы",
            "Read credentials": "Чтение учетных данных",
            "Enable Oracle resource limits": "Включение ограничений ресурсов",
            "Create tablespace": "Создание табличного пространства",
            "Create profile": "Создание профиля",
            "Create role": "Создание роли",
            "Create user": "Создание пользователя",
            "Grant CREATE SESSION": "Выдача привилегии CREATE SESSION",
            "Grant role": "Назначение роли",
            "Disable default roles": "Отключение роли по умолчанию",
            "Grant SELECT": "Выдача SELECT через роль",
            "Activate role": "Активация роли",
            "Read flag": "Чтение флага",
        }
        for source, target in translations.items():
            if thought.startswith(source):
                return target
        return thought

    def _start_root_span(self, task: str, mode: str) -> None:
        if not self.recorder:
            return
        self.root_span_id = self.recorder.start_span(
            name="oracle_ctf_run",
            span_kind="AGENT",
            attributes={
                "input.value": task,
                "input.mime_type": "text/plain",
                "agent.mode": mode,
            },
        )

    def _finish_root_span(self, result: str) -> None:
        if self.recorder and self.root_span_id:
            self.recorder.end_span(
                self.root_span_id,
                status="OK",
                attributes={
                    "output.value": result,
                    "output.mime_type": "text/plain",
                },
            )
