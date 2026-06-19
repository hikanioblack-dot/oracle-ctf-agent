#!/usr/bin/env bash
set -euo pipefail

docker exec oracle-free bash -lc "sqlplus -s sys/oracle123@FREEPDB1 as sysdba @/tmp/bootstrap_ctf_lab.sql" >/tmp/bootstrap_ctf_lab.out 2>/tmp/bootstrap_ctf_lab.err
