.PHONY: install download pipeline outputs all clean

install:
	python -m pip install -r requirements.txt

download:
	python scripts/download_data.py

pipeline:
	python scripts/run_pipeline.py

outputs:
	python scripts/build_outputs.py

all: download pipeline outputs

clean:
	rm -f data/processed/retail_membership.duckdb
