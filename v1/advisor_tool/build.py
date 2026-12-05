"""Inline engine.js + outputs/advisor_data.json into one self-contained index.html."""
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "outputs")
tpl = open(os.path.join(here, "template.html")).read()
eng = open(os.path.join(here, "engine.js")).read()
data = json.load(open(os.path.join(out_dir, "advisor_data.json")))
html = tpl.replace("/*__ENGINE__*/", eng).replace("/*__DATA__*/", json.dumps(data, separators=(",", ":")))
open(os.path.join(here, "index.html"), "w").write(html)
print("index.html", len(html), "bytes")
