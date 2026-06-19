# CTF Oracle Agent

Локальный каркас ИИ-агента для Oracle Database CTF-задач: SQL, пользователи, роли,
привилегии, профили, tablespace и получение флага из `CTF.CTF_FLAG`.

## Что внутри

- `OllamaClient` - отправляет запросы в локальную модель `llama3`.
- `OracleTool` - выполняет SQL через `python-oracledb`.
- `OracleCtfAgent` - guided-режим для надежного решения учебных вариантов и LLM-режим для экспериментов.
- `RunManager` - сохраняет прогоны, русские логи и траектории в JSON.
- `FastAPI` web UI - панель запуска, журнал, системная информация и вкладка траекторий.
- Промпт с правилами Oracle CTF и примерами из ваших PDF.

## Установка

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Отредактируйте `.env`: укажите `ORACLE_DSN`, `ORACLE_USER`, `ORACLE_PASSWORD`.
Для Oracle AI Database Free официальный quick start использует PDB-подключение
`localhost:1521/FREEPDB1`, оно уже стоит в `.env.example`.

Проверьте Ollama:

```bash
ollama serve
ollama list
```

## Запуск

```bash
PYTHONPATH=src python -m ctf_oracle_agent.cli --mode guided --task-file examples/task_variant_1.txt
```

Или передайте задачу напрямую:

```bash
PYTHONPATH=src python -m ctf_oracle_agent.cli --mode guided "Разблокируйте пользователя compromised_user..."
```

LLM-only режим тоже доступен, но он менее стабилен:

```bash
PYTHONPATH=src python -m ctf_oracle_agent.cli --mode llm --task-file examples/task_variant_1.txt
```

Можно выбрать один из встроенных вариантов:

```bash
PYTHONPATH=src python -m ctf_oracle_agent.cli --mode guided --preset variant_1
PYTHONPATH=src python -m ctf_oracle_agent.cli --mode guided --preset variant_2
PYTHONPATH=src python -m ctf_oracle_agent.cli --mode guided --preset variant_3
```

## Веб-интерфейс

Запуск локального интерфейса:

```bash
PYTHONPATH=src python -c "from ctf_oracle_agent.webapp import main; main()"
```

После запуска откройте:

```text
http://127.0.0.1:8000
```

В интерфейсе есть:

- выбор одного из трех вариантов;
- вставка собственного текста задания;
- выбор режима, модели и лимита шагов;
- сохраненные прогоны;
- журнал выполнения на русском языке;
- описание локальной среды запуска;
- вкладка с траекториями выполнения.

## Важная идея

Модель не обучается с нуля. В проекте есть два режима:

- `guided`: агент сам разбирает учебное задание, извлекает параметры и выполняет
  правильные Oracle-шаги в фиксированном порядке.
- `llm`: модель получает промпт, историю наблюдений и инструмент `run_sql`, а
  затем сама предлагает следующий шаг.

Для учебной практики по Oracle надежнее использовать `guided`, а `llm` держать
как экспериментальный режим.

## Локальная CTF-песочница

Если база свежая и в ней нет `COMPROMISED_USER`, `CTF.CREDENTIALS` и
`CTF.CTF_FLAG`, сначала создайте учебную среду:

```bash
docker cp sql/bootstrap_ctf_lab.sql oracle-free:/tmp/bootstrap_ctf_lab.sql
docker exec oracle-free bash -lc "sqlplus -s sys/oracle123@FREEPDB1 as sysdba @/tmp/bootstrap_ctf_lab.sql"
```

Это создаст:

- схему `CTF` c таблицами `CREDENTIALS` и `CTF_FLAG`
- заблокированного пользователя `COMPROMISED_USER`
- пользователя `CTF_HELPER`, чьи данные лежат в `CTF.CREDENTIALS`

## Типовой ход решения

1. Разблокировать `compromised_user`.
2. Найти логин и пароль в таблице `credentials`.
3. Переподключиться под найденной учетной записью, если задание этого требует.
4. Создать `CTF_TABLESPACE`.
5. Создать `CTF_PROFILE`.
6. Создать `CTF_ROLE IDENTIFIED BY ctf_role`.
7. Создать `CTF_STUDENT`.
8. Выдать `CREATE SESSION`.
9. Назначить роль без default.
10. Выдать через роль `SELECT ON CTF.CTF_FLAG`.
11. Под `CTF_STUDENT` активировать роль и получить флаг.

## Траектории

Каждый прогон сохраняет:

- файл запуска в `data/runs/`
- файл траектории в `data/trajectories/`

Структура траектории приближена к OpenInference и включает:

- `trace_id`
- `span_id`
- `parent_span_id`
- `openinference.span.kind`
- `input.value`
- `output.value`
- `exception.message`

Для накопления большого набора траекторий:

```bash
PYTHONPATH=src .venv/bin/python scripts/generate_trajectory_dataset.py --count 1000 --mode guided
```

Для сборки всех траекторий в общий JSON с разбиением на части по 50 МБ:

```bash
PYTHONPATH=src .venv/bin/python scripts/bundle_trajectories.py --max-mb 50
```

Результат будет в:

```text
output/trajectory_bundles/
```

## Листинг кода

Сформировать отдельный файл с листингом кода для приложения к отчету:

```bash
PYTHONPATH=src .venv/bin/python scripts/export_code_listing.py
```

По умолчанию будет создан файл:

```text
output/code_listing.md
```

## Материалы для отчета

Подготовленные заметки лежат в файлах:

- [docs/report_materials.md](/Users/kekalka/Documents/агент/docs/report_materials.md)
- [docs/report_story.md](/Users/kekalka/Documents/агент/docs/report_story.md)

## Безопасность

Этот проект рассчитан на учебную Oracle CTF-среду. Не направляйте агента на
чужие базы данных или внешние цели без разрешения.
