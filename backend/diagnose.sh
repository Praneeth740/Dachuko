#!/usr/bin/env bash

set +e

echo "=========================================="
echo "       DACHUKO INGESTION DIAGNOSTIC"
echo "=========================================="

echo
echo "========== 1. GIT STATE =========="
git status --short
git branch --show-current

echo
echo "========== 2. BACKGROUND WORKER =========="
grep -n -A100 -B10 \
  'async def process_document_background' \
  app/ingestion/service.py

echo
echo "========== 3. MAIN INGESTION PIPELINE =========="
grep -n -A150 -B10 \
  'async def process_document(' \
  app/ingestion/service.py

echo
echo "========== 4. REPROCESS ENDPOINT =========="
grep -n -A90 -B10 \
  'def reprocess_document' \
  app/routers/documents.py

echo
echo "========== 5. CHUNK PERSISTENCE =========="
grep -n -A100 -B10 \
  'def save_chunks' \
  app/ingestion/service.py

echo
echo "========== 6. DATABASE SESSION CONFIG =========="
grep -n -A40 -B10 \
  'SessionLocal\|sessionmaker\|create_engine' \
  app/database.py

echo
echo "========== 7. DOCUMENT MODEL =========="
grep -n -A100 -B5 \
  'class Document' \
  app/models.py

echo
echo "========== 8. SERVER PROCESS =========="
ps aux | grep -E '[u]vicorn|[g]unicorn'

echo
echo "========== 9. RECENT SERVER LOG FILES =========="
find . -maxdepth 3 -type f \
  \( -iname '*uvicorn*.log' -o -iname '*server*.log' \) \
  -print

echo
echo "========== 10. LIVE DOCUMENT STATUS =========="

read -rsp "Paste fresh JWT (input hidden): " TOKEN
echo

for id in \
  69e6e8c4-b9a7-4cfb-ace5-bc7a6c807616 \
  6be03071-b15c-40d0-9d16-4b4e7971f994
do
  echo
  echo "--- $id ---"
  curl -sS --max-time 10 \
    "http://127.0.0.1:8000/api/documents/$id" \
    -H "Authorization: Bearer $TOKEN"
  echo
done

unset TOKEN

echo
echo "========== 11. MIGRATION STATE =========="
alembic current

echo
echo "========== DIAGNOSTIC COMPLETE =========="
