#!/bin/bash

#STAGED_FILES="$(git diff --name-only --diff-filter=ACMR --cached -- "*.py")"
STAGED_FILES="$(git diff origin/develop --name-only --diff-filter=ACM | grep '\.py$')"

if [[ -n $STAGED_FILES ]]; then
    # ---------- ищем mypy в виртуальном окружении ----------
    if [[ -x ".venv/bin/ruff" ]]; then
        RUFF="./.venv/bin/ruff"
    elif [[ -x "venv/bin/ruff" ]]; then
        RUFF="./venv/bin/ruff"
    elif command -v mypy >/dev/null 2>&1; then
        RUFF="$(command -v ruff)"
    else
        echo "mypy не найден — прерываю" >&2
        exit 1
    fi
    echo "Использую ruff: $RUFF"
    $RUFF format $STAGED_FILES
    exit $?
fi
