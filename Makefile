.PHONY: serve test cards clean

serve:
	python3 -m fraude

test:
	python3 -m unittest discover -s tests -t . -v

cards:
	./system-cards/build.sh

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	find system-cards -maxdepth 1 -type f \( \
		-name '*.aux' -o -name '*.log' -o -name '*.out' -o -name '*.toc' \
		-o -name '*.fls' -o -name '*.fdb_latexmk' -o -name '*.synctex.gz' \
		-o -name '*.xdv' -o -name '*.bbl' -o -name '*.blg' \
	\) -delete
