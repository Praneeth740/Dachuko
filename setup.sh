#!/usr/bin/env bash

set -e

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Load NVM if Node.js was installed through NVM
export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"

if [ ! -s "$NVM_DIR/nvm.sh" ] && [ -s "/mnt/vm-storage/.nvm/nvm.sh" ]; then
    export NVM_DIR="/mnt/vm-storage/.nvm"
fi

if [ -s "$NVM_DIR/nvm.sh" ]; then
    source "$NVM_DIR/nvm.sh"
fi

echo "=================================="
echo "       DACHUKO SETUP"
echo "=================================="

cd "$ROOT_DIR"

# 1. Check prerequisites
for cmd in python3.12 node npm docker; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
        echo "ERROR: $cmd is not installed."
        exit 1
    fi
done

if ! docker compose version >/dev/null 2>&1; then
    echo "ERROR: Docker Compose is unavailable."
    exit 1
fi

echo "Prerequisites found."

# 2. Backend environment
echo "Setting up Python environment..."

if [ ! -d backend/.venv ]; then
    python3.12 -m venv backend/.venv
fi

source backend/.venv/bin/activate

python -m pip install --upgrade pip
pip install -r backend/requirements.txt

# 3. Environment configuration
if [ ! -f backend/.env ]; then
    cp backend/.env.example backend/.env
    echo "Created backend/.env from template."
else
    echo "Existing backend/.env preserved."
fi

# Generate a signing key only if one has not been set.
if ! grep -q '^JWT_SECRET_KEY=..*' backend/.env; then
    SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
    sed -i.bak '/^JWT_SECRET_KEY=/d' backend/.env && rm backend/.env.bak
    printf '\nJWT_SECRET_KEY=%s\n' "$SECRET" >> backend/.env
    echo "Generated JWT_SECRET_KEY in backend/.env."
fi

# 4. Frontend dependencies
echo "Installing frontend dependencies..."

if [ ! -f frontend/package-lock.json ]; then
    echo "ERROR: frontend/package-lock.json is missing."
    exit 1
fi

cd frontend
npm ci
cd "$ROOT_DIR"

# 5. Start PostgreSQL
echo "Starting PostgreSQL + pgvector..."

docker compose up -d db

# 6. Wait for PostgreSQL
echo "Waiting for PostgreSQL..."

READY=0

for i in $(seq 1 30); do
    if docker compose exec -T db \
        pg_isready -U clipvault -d clipvault >/dev/null 2>&1; then
        READY=1
        break
    fi

    sleep 2
done

if [ "$READY" -ne 1 ]; then
    echo "ERROR: PostgreSQL did not become ready."
    docker compose logs db
    exit 1
fi

echo "PostgreSQL is ready."

# 7. Apply database migrations
echo "Applying database migrations..."

cd backend
alembic upgrade head
cd "$ROOT_DIR"

echo "=================================="
echo "       SETUP COMPLETED!"
echo "=================================="
echo "Backend environment: backend/.venv"
echo "Database: PostgreSQL + pgvector"
echo "Frontend dependencies: installed"
echo "Database migrations: applied"
echo ""
echo "To start the backend:"
echo "  cd backend"
echo "  source .venv/bin/activate"
echo "  uvicorn app.main:app --reload"
echo ""
echo "To start the frontend (another terminal):"
echo "  cd frontend"
echo "  npm run dev"
