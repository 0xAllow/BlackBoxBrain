#!/bin/sh
set -eu
project_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$project_dir"
for python in ./.venv/bin/python python3 python3.13 python3.12 python3.11; do
    if "$python" -I -B -c 'import sys,importlib.util; sys.exit(not (importlib.util.find_spec("venv") and (importlib.util.find_spec("ensurepip") or sys.prefix!=sys.base_prefix) and sys.implementation.name == "cpython" and (3, 11) <= sys.version_info[:2] <= (3, 13) and sys.maxsize > 2**32))' >/dev/null 2>&1; then
        exec "$python" -I -B "$project_dir/startup.py" "$@"
    fi
done
printf '%s\n' 'Install 64-bit CPython 3.11–3.13 and its venv package, then rerun this script.' >&2
exit 2
