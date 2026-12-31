PYTHON ?= python3
VENV := .venv
BIN := $(VENV)/bin
NATIVE := bin/vigia-native

.PHONY: help setup native app test demo run serve doctor clean

help:
	@echo "make setup    cria o ambiente Python e compila o ajudante nativo do Mac"
	@echo "make native   compila só o ajudante nativo (Swift, sem dependências)"
	@echo "make app      compila o aplicativo de Mac com voz (app/Vigia.app)"
	@echo "make test     roda os testes automáticos"
	@echo "make demo     mostra uma demonstração offline (sem chave, sem clicar em nada)"
	@echo "make doctor   confere permissões do Mac, chave e modelo"
	@echo "make serve    abre o painel local em http://127.0.0.1:8787"
	@echo "make serve-demo  abre o painel em modo demonstração offline"
	@echo "make run TASK=\"role para baixo\"  simula uma tarefa"
	@echo "make run TASK=\"...\" LIVE=1        executa de verdade no computador"

setup: native
	@if [ ! -x "$(BIN)/python" ]; then $(PYTHON) -m venv "$(VENV)"; fi
	@"$(BIN)/python" -m pip install --quiet --disable-pip-version-check -e ".[dev]"

native: $(NATIVE)
$(NATIVE): native/VigiaNative.swift
	@mkdir -p bin
	swiftc -O native/VigiaNative.swift -o $(NATIVE)

app:
	scripts/build_app.sh

test: setup
	"$(BIN)/python" -m pytest

demo: setup
	"$(BIN)/vigia" demo

doctor: setup
	"$(BIN)/vigia" doctor

serve: setup
	"$(BIN)/vigia" serve --open

serve-demo: setup
	"$(BIN)/vigia" serve --fake --open

run: setup
	@if [ -z "$(TASK)" ]; then echo 'Use: make run TASK="role para baixo" [LIVE=1]'; exit 2; fi
	@"$(BIN)/vigia" run "$(TASK)" $(if $(LIVE),--live,)

clean:
	rm -rf .venv .pytest_cache build dist *.egg-info src/*.egg-info bin __pycache__ .venv-build
