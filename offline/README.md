# Offline version

`simulator-with-bank-rakyat.html` is the full simulator with an extra Bank Rakyat page. It is one file that works without the internet: download it and open it in a browser. It is not published on the website.

`scripts/build_offline.py` makes it from the site's own code plus `bank-rakyat.html`, `bank-rakyat.js` and `bank_rakyat.json`. The weekly job rebuilds it when the national figures change. Bank Rakyat's own figures are entered by hand in `data/manual/bank_rakyat.csv`, and the note there lists what still needs confirming.
