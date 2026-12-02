# Komutlar kısa tutuldu: RemoteDesk üzerinden elle yazılabilsin.
PY := .venv/bin/python

.PHONY: help setup test check chat eval evalq fast hard hardq bench last run env up

help:
	@echo "make setup  - .venv kur, bağımlılıkları yükle (ilk sefer)"
	@echo "make test   - unit testler (model gerekmez)"
	@echo "make check  - model sunucusu bağlantı kontrolü"
	@echo "make chat   - terminalde sohbet"
	@echo "make eval   - tüm eval (50 görev: core 13 + hard 37)"
	@echo "make hard   - sadece zor set (37 görev)"
	@echo "make hardq  - zor set, internetsiz (32 görev)"
	@echo "make evalq  - internetsiz eval"
	@echo "make fast   - internetsiz eval, düşünme kapalı (LLM_THINK=off)"
	@echo "make last   - son eval'in başarısız görevleri ve cevapları"
	@echo "make bench  - hız ölçümü (düşünme açık/kapalı, tok/s)"
	@echo "make run    - API'yi 127.0.0.1:8790'da başlat"
	@echo "make env    - ortam özeti (GPU, bellek, portlar)"
	@echo "make up     - git pull + setup + test"

setup:
	test -d .venv || python3 -m venv .venv
	$(PY) -m pip install -q --upgrade pip
	$(PY) -m pip install -q -r requirements.txt
	test -f .env || cp .env.example .env
	@echo "kurulum tamam"

test:
	$(PY) -m pytest -q

check:
	$(PY) -m app.cli --check

chat:
	$(PY) -m app.cli

eval:
	$(PY) -m evals.run

evalq:
	$(PY) -m evals.run --no-web

hard:
	$(PY) -m evals.run --set hard

hardq:
	$(PY) -m evals.run --set hard --no-web

fast:
	LLM_THINK=off $(PY) -m evals.run --no-web

last:
	$(PY) -m scripts.last

bench:
	$(PY) -m scripts.bench

run:
	@if ss -ltn | grep -q ":$${PORT:-8790} "; then echo "Port $${PORT:-8790} dolu, .env içinde PORT değiştir"; exit 1; fi
	$(PY) -m uvicorn app.main:app --host $${HOST:-127.0.0.1} --port $${PORT:-8790}

env:
	@bash scripts/env.sh

up:
	git pull --ff-only
	$(MAKE) setup
	$(MAKE) test
