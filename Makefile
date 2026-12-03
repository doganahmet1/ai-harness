# Komutlar kısa tutuldu: RemoteDesk üzerinden elle yazılabilsin.
PY := .venv/bin/python
PORT ?= 8790

.PHONY: help setup test check chat run start stop logs status sandbox eval evalq hard hardq tools evalfull fast bench last env up

help:
	@echo "Kurulum:   make setup | make sandbox (kod sandbox imajı, bir kez) | make up (pull+setup+test)"
	@echo "Çalıştır:  make run (ön planda) | make start / stop / logs / status (arka planda)"
	@echo "           Arayüz: http://127.0.0.1:$(PORT)  (VS Code > Ports ile kendi bilgisayarına yönlendir)"
	@echo "Terminal:  make chat | make check"
	@echo "Eval:      make eval (core+hard, 50) | make tools (tam harness, 12) | make evalfull (hepsi, 62)"
	@echo "           make evalq / hardq (internetsiz) | make last (başarısızlar) | make bench (hız)"
	@echo "Diğer:     make test | make env"

setup:
	test -d .venv || python3 -m venv .venv
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r requirements.txt
	test -f .env || cp .env.example .env
	mkdir -p data
	@echo "kurulum tamam"

test:
	$(PY) -m pytest -q

check:
	$(PY) -m app.cli --check

chat:
	$(PY) -m app.cli

run:
	@if $(PY) -c "import socket,sys; s=socket.socket(); sys.exit(0 if s.connect_ex(('127.0.0.1',$(PORT)))==0 else 1)"; then \
		echo "Port $(PORT) dolu (make status / make stop)"; exit 1; fi
	$(PY) -m uvicorn app.main:app --host $${HOST:-127.0.0.1} --port $(PORT)

start:
	@mkdir -p data; \
	if [ -f data/server.pid ] && kill -0 $$(cat data/server.pid) 2>/dev/null; then \
		echo "zaten çalışıyor (pid $$(cat data/server.pid))"; exit 0; fi; \
	if $(PY) -c "import socket,sys; s=socket.socket(); sys.exit(0 if s.connect_ex(('127.0.0.1',$(PORT)))==0 else 1)"; then \
		echo "Port $(PORT) başka bir süreçte dolu"; exit 1; fi; \
	nohup $(PY) -m uvicorn app.main:app --host $${HOST:-127.0.0.1} --port $(PORT) > data/server.log 2>&1 & echo $$! > data/server.pid; \
	sleep 3; \
	if kill -0 $$(cat data/server.pid) 2>/dev/null; then echo "başladı: http://127.0.0.1:$(PORT)  (pid $$(cat data/server.pid), log: make logs)"; \
	else echo "BAŞLAMADI, log:"; tail -n 20 data/server.log; rm -f data/server.pid; exit 1; fi

stop:
	@if [ -f data/server.pid ]; then kill $$(cat data/server.pid) 2>/dev/null && echo durduruldu || echo "süreç yoktu"; rm -f data/server.pid; else echo "pid dosyası yok"; fi

logs:
	tail -n 50 data/server.log

status:
	@if [ -f data/server.pid ] && kill -0 $$(cat data/server.pid) 2>/dev/null; then echo "çalışıyor (pid $$(cat data/server.pid))"; else echo "çalışmıyor"; fi
	@curl -s -m 5 http://127.0.0.1:$(PORT)/health | head -c 600; echo

sandbox:
	docker build -t ai-harness-sandbox:latest sandbox/

eval:
	$(PY) -m evals.run

evalq:
	$(PY) -m evals.run --no-web

hard:
	$(PY) -m evals.run --set hard

hardq:
	$(PY) -m evals.run --set hard --no-web

tools:
	$(PY) -m evals.run --set tools --full

evalfull:
	$(PY) -m evals.run --full

fast:
	LLM_THINK=off $(PY) -m evals.run --no-web

bench:
	$(PY) -m scripts.bench

last:
	$(PY) -m scripts.last

env:
	@bash scripts/env.sh

up:
	git pull --ff-only
	$(MAKE) setup
	$(MAKE) test
