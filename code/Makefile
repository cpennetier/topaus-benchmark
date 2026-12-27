.PHONY: test site

# Every test. None needs an engine or a language model.
test:
	@$${PYTHON:-python3} -m pytest tests

# The replay site as a folder of static files, from the recordings in site/replays/.
SITE_OUT ?= build/site
site:
	@PYTHONPATH=src $${PYTHON:-python3} -m topaus_bench.replay build --out "$(SITE_OUT)"
