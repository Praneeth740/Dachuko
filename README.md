
# Dachuko

Dachuko is a collaborative project developed by two contributors.

## Tech Stack

### Backend
- Python 3.12
- FastAPI
- SQLAlchemy
- Alembic
- PostgreSQL
- pgvector

### Frontend
- React
- Vite
- TypeScript
- Tailwind CSS

## Prerequisites

Install the following:

- Git
- Python 3.12
- Node.js and npm
- Docker Engine
- Docker Compose

## Initial Setup

Clone the repository:

```bash
git clone https://github.com/Praneeth740/Dachuko.git
cd Dachuko
```

Run the setup script:

```bash
./setup.sh
```

The script automatically:

1. Creates the Python virtual environment.
2. Installs backend dependencies.
3. Creates backend/.env if missing.
4. Installs frontend dependencies.
5. Starts PostgreSQL with pgvector.
6. Applies Alembic database migrations.

## Running the Application

### Backend

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload
```

Backend API:
http://127.0.0.1:8000

API documentation:
http://127.0.0.1:8000/docs

### Frontend

Open another terminal:

```bash
cd frontend
npm run dev
```

## Running Tests

From the project root:

```bash
cd backend
source .venv/bin/activate
pytest -v
```

## Database

Start database:

```bash
docker compose up -d db
```

Stop database:

```bash
docker compose stop db
```

Database migrations:

```bash
cd backend
alembic upgrade head
```

## Git Workflow

Always create a feature branch before working:

```bash
git checkout main
git pull origin main
git checkout -b feature/task-name
```

Commit and push:

```bash
git add .
git commit -m "Describe your changes"
git push -u origin feature/task-name
```

Create a Pull Request on GitHub to merge your work into main.

## Important

- Never commit .env files.
- Never commit virtual environments or node_modules.
- Commit requirements.txt whenever Python dependencies change.
- Commit package-lock.json whenever frontend dependencies change.
- Commit Alembic migration files whenever database schema changes.
- Each developer maintains an independent local database.
