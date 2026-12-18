#!/bin/sh
# Δημιουργεί το dist/elegxos-eggrafou.oxt από τον φάκελο extension/
set -e
cd "$(dirname "$0")"
mkdir -p dist
rm -f dist/elegxos-eggrafou.oxt
find extension -name "__pycache__" -type d -prune -exec rm -rf {} +
(cd extension && zip -r -X -q ../dist/elegxos-eggrafou.oxt . -x "*.pyc")
echo "Δημιουργήθηκε: dist/elegxos-eggrafou.oxt"
