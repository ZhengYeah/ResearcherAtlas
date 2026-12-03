.PHONY: dev api-demo seed tiles test build up down smoke
dev:
	npm run dev
api-demo:
	PYTHONPATH=backend DATA_MODE=demo uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
seed:
	python scripts/generate_demo.py
	node scripts/prepare_land.mjs
tiles:
	python scripts/build_tiles.py
test:
	npm test
	PYTHONPATH=backend python -m pytest backend/tests
	python -m unittest discover -s pipeline/tests -v
	node --test infra/cloudflare/worker.test.mjs
build:
	npm run build
up:
	docker compose up --build -d
down:
	docker compose down
smoke:
	python scripts/smoke_stack.py --base http://localhost:8080
