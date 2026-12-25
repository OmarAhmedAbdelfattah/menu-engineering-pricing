# Rebuilds everything from data/raw: POS files -> marts -> tests -> executed notebooks.
.PHONY: all install marts test notebooks clean

export PYTHONPATH := $(CURDIR)/src
NOTEBOOKS := $(wildcard notebooks/*.py)

all: marts test notebooks

install:
	pip install -r requirements.txt

marts:
	python -m menu.marts

test:
	pytest -q

notebooks:
	jupytext --to ipynb $(NOTEBOOKS)
	jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb


clean:
	rm -rf data/marts/*
