"""Build a public read-only site and an optional local-only snapshot."""
import json
from pathlib import Path
from halal_quant.supervision import reference_bundle,ROOT
DASH=ROOT/"dashboard"
def render(public_only=False):
    source=(DASH/"template.html").read_text(encoding="utf-8")
    bundle=json.dumps(reference_bundle(public_only=public_only),ensure_ascii=False,separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    assert source.count("__BUNDLE__")==1
    text=source.replace("__BUNDLE__",bundle)
    if public_only:
        text=text.replace('Laboratoire · v0.7.3','Web public · v0.7.3')
        text=text.replace('Prototype local V0.7.3','Vue publique V0.7.3')
        text=text.replace('Données historiques arrêtées au 22/12/2026','Instantané du 22/12/2026, jamais en direct')
        text=text.replace('<!--PUBLIC_SCOPE-->', '<span class="notice-scope"><b>Vue publique en lecture seule.</b> Les clés, les cours privés, les collectes et les bases restent sur votre poste.</span>',1)
    return text
def build_local():
    (DASH/"supervision.html").write_text(render(),encoding="utf-8")
def build_public():
    docs=ROOT/"docs";docs.mkdir(exist_ok=True)
    (docs/"index.html").write_text(render(public_only=True),encoding="utf-8")
    (docs/".nojekyll").write_text("",encoding="utf-8")
if __name__=="__main__":
    build_local();build_public()
