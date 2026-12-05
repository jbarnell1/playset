"""Write audition/index.html from audition/manifest.json."""
import html, json, re
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "audition"
m = json.loads((OUT / "manifest.json").read_text(encoding="utf-8"))
plain = lambda s: re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", "", s)).strip()
e = html.escape
THEMES = ["Spaceship", "Pirate ship", "Submarine"]

def player(src):
    return f'<audio controls preload="none" src="{e(src)}"></audio>'

def pick(group, value, label):
    return (f'<label class="pick"><input type="radio" name="{e(group)}" value="{e(value)}">'
            f'<span>{e(label)}</span></label>')

parts = []
for theme in THEMES:
    parts.append(f'<section><h2>{e(theme)}</h2>')
    for c in (c for c in m["characters"] if c["theme"] == theme):
        parts.append(f'<div class="card"><h3>{e(c["name"])}</h3>')
        for i, line in enumerate(c["lines"], 1):
            parts.append(f'<p class="line"><b>Line {i}.</b> {e(plain(line))}</p>')
        for v in c["voices"]:
            parts.append('<div class="voice">' + pick(c["name"], v["name"], v["name"]) +
                         '<div class="takes">' + "".join(player(f) for f in v["files"]) + '</div></div>')
        parts.append('<div class="voice">' + pick(c["name"], "none of these", "None of these") + '</div></div>')
    parts.append('<div class="card"><h3>Music</h3><p class="line">30-second samples. It would play quietly under the story.</p>')
    for t in (t for t in m["music"] if t["theme"] == theme):
        parts.append('<div class="voice">' + pick(theme + " music", t["label"], t["label"]) +
                     '<div class="takes">' + player(t["file"]) + '</div></div>')
    parts.append('<div class="voice">' + pick(theme + " music", "neither", "Neither") + '</div></div>')
    parts.append('<div class="card"><h3>Sound effects</h3><p class="line">Tick any you want redone.</p>')
    for s in (s for s in m["sfx"] if s["theme"] == theme):
        parts.append(f'<div class="voice"><label class="pick"><input type="checkbox" data-redo="{e(theme)}: {e(s["label"])}">'
                     f'<span>{e(s["label"])}</span></label><div class="takes">{player(s["file"])}</div></div>')
    parts.append('</div></section>')

page = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Playset auditions</title>
<style>
:root{--bg:#f6f4ef;--card:#fff;--ink:#1d2330;--mute:#5d6676;--line:#e2ded4;--acc:#d6336c;color-scheme:light dark}
@media (prefers-color-scheme:dark){:root{--bg:#14171d;--card:#1d222b;--ink:#eceef2;--mute:#9aa3b2;--line:#2c333f;--acc:#ff6b9d}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:760px;margin:0 auto;padding:20px 16px 60px}
h1{font-size:1.6rem;margin:.2em 0}
h2{font-size:1.3rem;margin:1.6em 0 .5em;padding-top:.6em;border-top:2px solid var(--line)}
h3{font-size:1.05rem;margin:0 0 .4em}
.intro,.line{color:var(--mute);margin:.3em 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin:12px 0}
.voice{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;padding:8px 0;border-top:1px solid var(--line)}
.pick{display:flex;align-items:center;gap:8px;min-width:150px;font-weight:600;cursor:pointer;min-height:36px}
.pick input{width:20px;height:20px;accent-color:var(--acc)}
.takes{display:flex;flex-wrap:wrap;gap:8px;flex:1;min-width:0}
audio{height:36px;width:100%;max-width:260px;min-width:0}
#picks{width:100%;min-height:150px;font:14px/1.4 ui-monospace,Consolas,monospace;padding:10px;border-radius:8px;
 border:1px solid var(--line);background:var(--bg);color:var(--ink)}
button{font:inherit;font-weight:600;padding:10px 16px;border-radius:8px;border:0;background:var(--acc);color:#fff;cursor:pointer;margin-top:8px}
</style></head><body><main>
<h1>Playset auditions</h1>
<p class="intro">Voices, sound effects and music for the Voyages game. Play each, choose one per group,
then copy your picks from the bottom of the page and paste them to Claude. Sound comes from this device only.</p>
__BODY__
<section><h2>Your picks</h2>
<div class="card"><textarea id="picks" readonly></textarea><br><button id="copy" type="button">Copy picks</button></div></section>
</main><script>
const KEY='playset-audition-picks', box=document.getElementById('picks');
let saved={};try{saved=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
document.querySelectorAll('input[type=radio]').forEach(r=>{if(saved[r.name]===r.value)r.checked=true});
document.querySelectorAll('input[type=checkbox]').forEach(c=>{if((saved._redo||[]).includes(c.dataset.redo))c.checked=true});
function update(){
  const s={},lines=[];
  document.querySelectorAll('input[type=radio]:checked').forEach(r=>{s[r.name]=r.value;lines.push(r.name+': '+r.value)});
  s._redo=[...document.querySelectorAll('input[type=checkbox]:checked')].map(c=>c.dataset.redo);
  if(s._redo.length)lines.push('Redo effects: '+s._redo.join('; '));
  box.value=lines.join('\n')||'Nothing chosen yet.';
  try{localStorage.setItem(KEY,JSON.stringify(s))}catch(e){}
}
document.addEventListener('change',update);update();
document.addEventListener('play',ev=>{document.querySelectorAll('audio').forEach(a=>{if(a!==ev.target)a.pause()})},true);
document.getElementById('copy').addEventListener('click',async ev=>{
  try{await navigator.clipboard.writeText(box.value);ev.target.textContent='Copied'}
  catch(e){box.select();ev.target.textContent='Select and copy the text above'}
  setTimeout(()=>ev.target.textContent='Copy picks',2000)});
</script></body></html>
"""
(OUT / "index.html").write_text(page.replace("__BODY__", "\n".join(parts)), encoding="utf-8")
files = [{"as": "index.html", "path": str(OUT / "index.html")}]
for kind in ("characters", "sfx", "music"):
    for x in m[kind]:
        for f in ([f for v in x["voices"] for f in v["files"]] if kind == "characters" else [x["file"]]):
            files.append({"as": f, "path": str(OUT / f)})
(OUT / "publish.json").write_text(json.dumps(files), encoding="utf-8")
print(len(files), "files")
