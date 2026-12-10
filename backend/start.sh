
#!/bin/sh

set -eu

echo "=================================="
echo " VaaniMarg Backend Starting"
echo "=================================="

echo "Checking India Places database..."

python /code/download_database.py

echo "Database preparation completed."

echo "Starting FastAPI..."

exec uvicorn app.main:app \
    --host 0.0.0.0 \
    --port "${PORT:-8000}"
