#!/usr/bin/env sh
# Build paper.pdf, paper.docx and paper.tex (+ Spanish PDF) from the Markdown sources.
# Requires pandoc >= 3.1 and typst >= 0.11 on PATH. Run from this directory:  sh build.sh
# Result tables must be refreshed first:  python ../../scripts/summarize_results.py
set -eu
SRC=../06_scientific_paper
# The first H1 repeats the YAML title; drop it so the title is not printed twice.
strip_h1() { awk 'BEGIN{d=0} /^# /&&!d{d=1;next} {print}' "$1"; }
trap 'rm -f paper_en.tmp.md paper_es.tmp.md' EXIT

for lang in en es; do
  strip_h1 "$SRC/scientific_paper_$lang.md" > "paper_$lang.tmp.md"
done

FROM="--from=markdown+pipe_tables --standalone"
pandoc paper_en.tmp.md $FROM --metadata=lang:en --metadata-file=typst_layout.yaml --pdf-engine=typst -o paper.pdf
pandoc paper_en.tmp.md $FROM --metadata=lang:en -o paper.docx
pandoc paper_en.tmp.md $FROM --metadata=lang:en -o paper.tex
pandoc paper_es.tmp.md $FROM --metadata=lang:es --metadata-file=typst_layout.yaml --pdf-engine=typst -o paper_es.pdf
echo "built: paper.pdf paper.docx paper.tex paper_es.pdf"
