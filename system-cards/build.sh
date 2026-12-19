#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

for source in *-system-card.tex; do
  echo "Building ${source}..."
  latexmk -pdf -interaction=nonstopmode -halt-on-error "${source}" >/dev/null
done

# Remove LaTeX intermediates but keep the compiled PDFs.
latexmk -c >/dev/null 2>&1 || true
find . -maxdepth 1 -type f \( \
  -name '*.aux' -o -name '*.log' -o -name '*.out' -o -name '*.toc' \
  -o -name '*.fls' -o -name '*.fdb_latexmk' -o -name '*.synctex.gz' \
  -o -name '*.xdv' -o -name '*.bbl' -o -name '*.blg' \
\) -delete

echo "Built:"
ls -1 *-system-card.pdf
