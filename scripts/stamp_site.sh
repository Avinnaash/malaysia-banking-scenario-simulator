#!/bin/sh
# Mark the site's files with the version being published, as in app.js?v=1a2b3c4,
# so a browser fetches the new ones instead of showing copies it saved earlier.
# Run on the copy about to be published, not on the repository's own files.
#     sh scripts/stamp_site.sh <site folder> <version>
set -eu
sed -i -e "s/\"style\.css\"/\"style.css?v=$2\"/" -e "s/\"app\.js\"/\"app.js?v=$2\"/" -e "s/\"glossary\.pdf\"/\"glossary.pdf?v=$2\"/" "$1/index.html"
sed -i -e "s/\"\.\/engine\.js\"/\".\/engine.js?v=$2\"/" -e "s/\"glossary\.pdf\"/\"glossary.pdf?v=$2\"/" "$1/app.js"
for file in style.css app.js glossary.pdf; do grep -qF "\"$file?v=$2\"" "$1/index.html"; done
grep -qF "\"./engine.js?v=$2\"" "$1/app.js"
