from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TaskSpec:
    compromised_user: str
    credentials_table: str
    tablespace_name: str
    tablespace_size_mb: int
    tablespace_max_mb: int
    profile_name: str
    profile_limits: list[str]
    role_name: str
    role_password: str
    student_user: str
    student_password: str
    default_tablespace: str
    temporary_tablespace: str
    quota_mb: int
    flag_object: str


def parse_task(task: str) -> TaskSpec:
    normalized = " ".join(task.split())
    lines = [line.strip(" -\t") for line in task.splitlines() if line.strip()]

    compromised_user = _extract_upper(normalized, r"Разблокируйте пользователя\s+([A-Za-z0-9_]+)")
    credentials_table = _extract_upper(normalized, r"из таблицы\s+([A-Za-z0-9_]+)")
    tablespace_size_mb = _extract_int(normalized, r"объемом\s+(\d+)\s*МБ")
    tablespace_max_gb = _extract_int(normalized, r"верхним пределом\s+(\d+)\s*ГБ")
    tablespace_name = _extract_upper(
        normalized,
        r"Назовите(?: его)?\s+([A-Za-z0-9_]+)",
    )
    profile_name = _extract_upper(normalized, r"Создайте профиль\s+([A-Za-z0-9_]+)")
    role_name = _extract_upper(normalized, r"Создайте роль\s+([A-Za-z0-9_]+)")
    role_password = _extract_token(normalized, r"роль\s+[A-Za-z0-9_]+\s+с паролем\s+([A-Za-z0-9_]+)")
    student_user = _extract_upper(normalized, r"Создайте пользователя\s+([A-Za-z0-9_]+)")
    student_password = _extract_token(
        normalized,
        r"пользователя\s+[A-Za-z0-9_]+\s+с паролем\s+([A-Za-z0-9_]+)",
    )
    default_tablespace = _extract_upper(normalized, r"по умолчанию:\s*([A-Za-z0-9_]+)")
    temporary_tablespace = _extract_upper(normalized, r"Временное табличное пространство:\s*([A-Za-z0-9_]+)")
    quota_mb = _extract_int(normalized, r"Квота .*?:\s*(\d+)\s*МБ")
    flag_object = _extract_object(normalized, r"объекта\s+([A-Za-z0-9_]+\.[A-Za-z0-9_]+)")

    return TaskSpec(
        compromised_user=compromised_user,
        credentials_table=credentials_table,
        tablespace_name=tablespace_name,
        tablespace_size_mb=tablespace_size_mb,
        tablespace_max_mb=tablespace_max_gb * 1024,
        profile_name=profile_name,
        profile_limits=_parse_profile_limits(lines),
        role_name=role_name,
        role_password=role_password,
        student_user=student_user,
        student_password=student_password,
        default_tablespace=default_tablespace,
        temporary_tablespace=temporary_tablespace,
        quota_mb=quota_mb,
        flag_object=flag_object,
    )


def _parse_profile_limits(lines: list[str]) -> list[str]:
    limits: list[str] = []

    mapping: list[tuple[str, str]] = [
        (r"Количество одновременных сессий\s*=\s*(\d+)", "SESSIONS_PER_USER {value}"),
        (r"Время простоя(?: сессии)?\s*=\s*(\d+)\s*минут", "IDLE_TIME {value}"),
        (r"Ограничение на неуспешные попытки входа\s*=\s*(\d+)", "FAILED_LOGIN_ATTEMPTS {value}"),
        (r"Число неудачных попыток входа до блокировки\s*=\s*(\d+)", "FAILED_LOGIN_ATTEMPTS {value}"),
        (r"Запрет на повторное использование пароля в течение\s*(\d+)\s*д", "PASSWORD_REUSE_TIME {value}"),
        (r"Запрет на повторное использование последних\s*(\d+)\s*парол", "PASSWORD_REUSE_MAX {value}"),
        (r"Лимит логических чтений за сессию\s*=\s*(\d+)", "LOGICAL_READS_PER_SESSION {value}"),
        (r"Лимит логических чтений на вызов\s*=\s*(\d+)", "LOGICAL_READS_PER_CALL {value}"),
        (r"Лимит CPU на вызов\s*=\s*(\d+)", "CPU_PER_CALL {value}"),
        (r"Лимит CPU на сессию\s*=\s*(\d+)", "CPU_PER_SESSION {value}"),
        (r"Время соединения\s*=\s*(\d+)\s*минут", "CONNECT_TIME {value}"),
        (r"Срок действия пароля\s*=\s*(\d+)\s*д", "PASSWORD_LIFE_TIME {value}"),
        (r"Льготный период после истечения пароля\s*=\s*(\d+)\s*д", "PASSWORD_GRACE_TIME {value}"),
        (r"Время блокировки уч[её]тной записи\s*=\s*(\d+)\s*д", "PASSWORD_LOCK_TIME {value}"),
    ]

    for line in lines:
        for pattern, template in mapping:
            match = re.search(pattern, line, flags=re.IGNORECASE)
            if match:
                limits.append(template.format(value=int(match.group(1))))
                break

    if not limits:
        raise ValueError("Could not parse profile limits from task.")

    return limits


def _extract_upper(text: str, pattern: str) -> str:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        raise ValueError(f"Could not parse value with pattern: {pattern}")
    return match.group(1).upper()


def _extract_token(text: str, pattern: str) -> str:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        raise ValueError(f"Could not parse value with pattern: {pattern}")
    return match.group(1)


def _extract_int(text: str, pattern: str) -> int:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        raise ValueError(f"Could not parse integer with pattern: {pattern}")
    return int(match.group(1))


def _extract_object(text: str, pattern: str) -> str:
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        raise ValueError(f"Could not parse object with pattern: {pattern}")
    return match.group(1).upper()
