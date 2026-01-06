.PHONY: dev

dev:
	pip install -r requirements.txt && alembic upgrade head && uvicorn app.main:app --env-file .env.local --reload --reload-exclude storage --reload-exclude storage/** --host 0.0.0.0 --port 8000 --log-level info
