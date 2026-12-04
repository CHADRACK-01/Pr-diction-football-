param(
    [switch]$Install
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if ($Install) {
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
}

python -m compileall -q app.py config.py gunicorn_config.py src scripts test
python -m ruff check app.py config.py gunicorn_config.py src scripts test
python -m pytest test/ -q --cov=src --cov-report=term-missing
