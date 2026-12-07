.PHONY: run restart stop db schema install-deps

run:
	.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

stop:
	-fuser -k 8000/tcp 2>/dev/null || true

restart: stop
	$(MAKE) run

db:
	./scripts/install_db.sh

schema:
	python3 scripts/build_db.py

install-deps:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt
