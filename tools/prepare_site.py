#!/usr/bin/env python3
"""prepare_site.py: Kopiert site/ nach _site/ und trägt Daten- und App-Version in sw.js ein,
damit der Cache-Name die Datenversion enthält und alte Caches gelöscht werden.
Aufruf: python tools/prepare_site.py site _site [app_version]"""
import json, os, re, shutil, sys

src, dst = sys.argv[1], sys.argv[2]
app = (sys.argv[3] if len(sys.argv) > 3 else "dev")[:12]
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst, ignore=shutil.ignore_patterns("*.tmp", ".DS_Store"))
vfile = os.path.join(dst, "version.json")
ver = "leer"
if os.path.isfile(vfile):
    ver = json.load(open(vfile, encoding="utf-8")).get("version", "leer")
else:
    print("[prepare_site] [W50] Noch keine data.json/version.json: Die Seite zeigt 'Noch keine Liste vorhanden'.")
sw = os.path.join(dst, "sw.js")
s = open(sw, encoding="utf-8").read()
s = re.sub(r'const DATA_VERSION = "[^"]*";', f'const DATA_VERSION = "{ver}";', s)
s = re.sub(r'const APP_VERSION = "[^"]*";', f'const APP_VERSION = "{app}";', s)
open(sw, "w", encoding="utf-8").write(s)
aj = os.path.join(dst, "app.js")
a = open(aj, encoding="utf-8").read()
a = re.sub(r'const APP_VERSION = "[^"]*";', f'const APP_VERSION = "{app}";', a)
open(aj, "w", encoding="utf-8").write(a)
open(os.path.join(dst, ".nojekyll"), "w").close()
print(f"[prepare_site] [I50] Seite vorbereitet: Datenversion {ver}, App-Version {app}, Dateien: {sorted(os.listdir(dst))}")
