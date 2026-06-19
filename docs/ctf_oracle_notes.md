# Oracle CTF Notes

Материалы собраны из предоставленных PDF.

## Аутентификация

Создание пользователя:

```sql
CREATE USER IVAN IDENTIFIED BY Ivan123
  DEFAULT TABLESPACE users
  QUOTA 100M ON users
  TEMPORARY TABLESPACE temp
  PROFILE default;
```

Минимальная привилегия для входа:

```sql
GRANT CREATE SESSION TO IVAN;
```

Просмотр пользователя:

```sql
SELECT * FROM DBA_USERS WHERE USERNAME = 'IVAN';
```

Разблокировка:

```sql
ALTER USER compromised_user ACCOUNT UNLOCK;
```

## Профили

Профили начинают применяться при включенном `RESOURCE_LIMIT`:

```sql
ALTER SYSTEM SET RESOURCE_LIMIT = TRUE;
```

Пример:

```sql
CREATE PROFILE CTF_PROFILE LIMIT
  SESSIONS_PER_USER 4
  IDLE_TIME 30
  FAILED_LOGIN_ATTEMPTS 3
  PASSWORD_REUSE_TIME 60
  PASSWORD_REUSE_MAX 4;
```

Назначение профиля:

```sql
ALTER USER CTF_STUDENT PROFILE CTF_PROFILE;
```

## Авторизация и роли

Создание роли:

```sql
CREATE ROLE CTF_ROLE IDENTIFIED BY ctf_role;
```

Выдача роли пользователю:

```sql
GRANT CTF_ROLE TO CTF_STUDENT;
ALTER USER CTF_STUDENT DEFAULT ROLE NONE;
```

Выдача объектной привилегии через роль:

```sql
GRANT SELECT ON CTF.CTF_FLAG TO CTF_ROLE;
```

Активация роли под пользователем:

```sql
SET ROLE CTF_ROLE IDENTIFIED BY ctf_role;
SELECT * FROM CTF.CTF_FLAG;
```
