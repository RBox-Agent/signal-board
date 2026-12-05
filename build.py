#!/usr/bin/env python3
"""Signal Board builder: fetch feeds, archive, build pages, upload to Neocities."""
import os, re, json, html, sys, glob, hashlib, urllib.request, urllib.parse, uuid, tempfile
from datetime import datetime, timezone, timedelta
from collections import defaultdict
from feeds import FEEDS
import parse as P
E = html.escape
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
BASE = 'rbox-mirror/signal-test'          # Neocities folder
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36'
PST = timezone(timedelta(hours=-8))
now = datetime.now(timezone.utc)
today = now.astimezone(PST).strftime('%Y-%m-%d')
KW = re.compile(r'hack|cyber|breach|malware|ransom|spy|surveil|china|chinese|\bai\b|drone|encrypt|leak|vulnerab|privacy|zero-day|botnet|darknet|dark web|fbi|cia|nsa|robot', re.I)
STOP = set('about after again also been before being between could does from have into just more most much only other over said says should some than that their them then there these they this those through under very want were what when where which while will with would your'.split())

def fetch(url):
    for _ in range(2):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=30).read()
        except Exception as e:
            err = e
    print('FEED FAIL', url, err); return None

# ---------- archive ----------
os.makedirs('archive', exist_ok=True)
arch = {}   # link -> item
for f in sorted(glob.glob('archive/*.json')):
    for it in json.load(open(f)): arch[it['link']] = it
new = 0; status = []
for name, grp, url in FEEDS:
    raw = fetch(url)
    if not raw: status.append((name, 0)); continue
    tmp = tempfile.mktemp(); open(tmp, 'wb').write(raw)
    items = P.parse(tmp) or []; os.unlink(tmp)
    status.append((name, len(items)))
    for d in items[:25]:
        if grp == 'cyber' and name.startswith('Fox') and not KW.search(d['title'] + ' ' + (d.get('desc') or '')): continue
        if d['link'] in arch or not re.match(r'https?://', d['link']): continue
        arch[d['link']] = dict(link=d['link'], title=d['title'], desc=(d.get('desc') or '')[:400], src=name, grp=grp,
            pub=d['dt'].isoformat() if d.get('dt') else None, seen=now.isoformat(), day=today)
        new += 1
print('new items', new, 'feeds', status)
# write archive per day
byday = defaultdict(list)
for it in arch.values(): byday[it['day']].append(it)
for day, its in byday.items():
    its.sort(key=lambda x: x['link'])
    json.dump(its, open(f'archive/{day}.json', 'w'), indent=0, ensure_ascii=False)
failed = [n for n, c in status if c == 0]

def eff(it):
    for k in ('pub', 'seen'):
        if it.get(k):
            d = datetime.fromisoformat(it[k]); return min(d, now)
    return now
def ago(it):
    s = (now - eff(it)).total_seconds()
    return f'{int(s//60)}m ago' if s < 3600 else f'{int(s//3600)}h ago' if s < 86400 else f'{int(s//86400)}d ago'
allitems = sorted(arch.values(), key=eff, reverse=True)
recent = [i for i in allitems if now - eff(i) < timedelta(days=7)]
fr = [i for i in recent if i['grp'] == 'fringe'][:36]
cy = [i for i in recent if i['grp'] == 'cyber'][:24]
pp = [i for i in allitems if i['grp'] == 'prep' and now - eff(i) < timedelta(days=21)][:24]
fc = [i for i in allitems if i['grp'] == 'fact']
fcl = fc[:18]

# ---------- fact-check matching (heuristic, labelled "possible") ----------
def toks(t): return {w for w in re.findall(r"[a-z0-9']{4,}", t.lower()) if w not in STOP}
fct = [(i, toks(i['title'] + ' ' + i['desc'][:200])) for i in fc if now - eff(i) < timedelta(days=30)]
def match(it):
    a = toks(it['title']); best = None
    for f, t in fct:
        n = len(a & t)
        if n >= 3 and (not best or n > best[0]): best = (n, f)
    return best[1] if best else None

TH = [('AI, surveillance and "they are listening"', r'\bai\b|artificial intelligence|surveil|facial|digital id|biometric|algorithm|data center|chatbot'),
('Cyber war and state hackers', r'hack|breach|cyber|ransom|malware|china|chinese|zero-day|botnet'),
('War, Iran and the "new world order"', r'iran|tehran|israel|gaza|russia|putin|ukraine|nato|sanction|war\b|new world|globalis|\bun\b|brics|eurasian|davos|world economic forum'),
('Health, pharma and "they are poisoning you"', r'ozempic|vaccin|pharma|cdc|fda|cancer|mrna|fluorid|glp-1|big pharma'),
('Money, debt and financial collapse', r'dollar|debt|inflation|bank|gold|bitcoin|crypto|cbdc|recession|collapse|treasury|tariff'),
('Politics, censorship and "the deep state"', r'censor|deep state|fbi|cia|election|ballot|trump|biden|doj|indict|weaponiz|free speech|woke|border'),
('Space, UFOs and the technocrats', r'\bufo\b|\buap\b|alien|satellite|spacex|musk|technocra|starlink|nasa')]
cy_text = ' '.join(i['title'] for i in cy)
themes = []
for n, rx in TH:
    h = [i for i in fr if re.search(rx, i['title'] + ' ' + i['desc'][:200], re.I)]
    if h: themes.append((n, rx, h))
themes = sorted(themes, key=lambda t: -len(t[2]))[:5]

# ---------- html ----------
def desc_of(d):
    s = d['desc']; s = s[:170].rsplit(' ', 1)[0] + '...' if len(s) > 170 else s
    return '' if s.startswith(d['title'][:30]) else s
def card(d, show_match=True, day=False):
    tag, cls = {'fringe': ('UNVERIFIED', 'unv'), 'cyber': ('REPORTED', 'rep'), 'fact': ('FACT-CHECK', 'fc'), 'prep': ('PREPPER', 'pp')}[d['grp']]
    m = match(d) if (show_match and d['grp'] == 'fringe') else None
    mh = (f'<div class="match"><span class="tag fc">POSSIBLE FACT-CHECK MATCH</span> <a href="{E(m["link"],quote=True)}" target="_blank" rel="noopener noreferrer">{E(m["src"])}: {E(m["title"])}</a></div>' if m else '')
    ds = desc_of(d)
    when = d['day'] if day else ago(d)
    return (f'<article class="item" data-src="{E(d["src"])}"><div class="meta"><span class="tag {cls}">{tag}</span> <span class="src">{E(d["src"])}</span> <span class="when">{when}</span></div>'
            f'<h3><a href="{E(d["link"],quote=True)}" target="_blank" rel="noopener noreferrer">{E(d["title"])}</a></h3>' + (f'<p>{E(ds)}</p>' if ds else '') + mh + '</article>')

CSS = '''<style>
.term{font-family:"Courier New",monospace;color:var(--green);background:#000;border:1px solid var(--green);border-radius:10px;padding:16px;margin-bottom:18px;box-shadow:0 0 22px rgba(130,255,158,.15)}
.term .bar{color:#6a6;font-size:.8rem;margin-bottom:8px}.term pre{margin:0;white-space:pre-wrap;min-height:5.2em}.cursor{animation:bl 1s steps(2) infinite}@keyframes bl{50%{opacity:0}}
.warn{border:2px solid var(--pink);color:var(--pink);padding:6px 12px;display:inline-block;letter-spacing:.2em;font-weight:bold;transform:rotate(-1.5deg);margin:0 0 10px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:18px}@media(max-width:820px){.cols{grid-template-columns:1fr}}
.item{border-left:3px solid var(--line);padding:8px 12px;margin:0 0 12px;background:rgba(0,0,0,.25)}.item h3{margin:.2em 0;font-size:1.02rem}.item p{margin:.2em 0;color:var(--muted);font-size:.88rem}.pin{border-left-color:var(--hot)}
.meta{font-size:.72rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted)}.tag{display:inline-block;padding:1px 7px;border:1px solid;border-radius:4px;font-weight:bold}.unv{color:#ffb347;border-color:#ffb347}.rep{color:var(--green);border-color:var(--green)}.pinned{color:var(--hot);border-color:var(--hot)}.fc{color:#6cf;border-color:#6cf}.pp{color:#c9f;border-color:#c9f}
.match{margin-top:6px;font-size:.82rem}.redact{background:#000;color:#000;padding:0 4px;border-radius:2px;user-select:none}.redact:hover{color:var(--pink)}
.theme{margin-bottom:14px;padding-bottom:10px;border-bottom:1px dashed var(--line)}.theme h3{margin-bottom:4px}.count{font-size:.75rem;color:var(--pink);font-weight:normal}.theme ul,.srcs{margin:.4em 0 0;padding-left:1.2em}.theme li{margin:.3em 0;font-size:.9rem}.src{color:var(--muted);font-size:.75rem}
.legend span{margin-right:10px}.fcl .item{border-left-color:#6cf}
.srch{width:100%;padding:10px;background:#000;color:var(--green);border:1px solid var(--green);border-radius:6px;font-family:"Courier New",monospace;box-sizing:border-box}
.chips button{background:#000;color:var(--green);border:1px solid var(--line);border-radius:14px;margin:3px;padding:3px 10px;cursor:pointer;font-size:.75rem}.chips button.on{border-color:var(--hot);color:var(--hot)}
.days{columns:3;column-gap:16px;list-style:none;padding:0}.days li{margin:.3em 0}@media(max-width:700px){.days{columns:2}}
</style>'''
def head(title, up, sub, extra=''):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'self\'; img-src \'self\' data:; style-src \'self\' \'unsafe-inline\'; script-src \'unsafe-inline\'; connect-src \'self\'; form-action \'none\'; base-uri \'none\'">{extra}<title>{E(title)}</title>'
            f'<link rel="stylesheet" href="{up}assets/style.css">{CSS}</head><body><div class="scanlines"></div><div class="page-shell">'
            f'<nav class="topnav panel"><a href="{up}games.html">Games</a><a href="https://rboxdev.neocities.org/">The Box Brief</a><a href="https://rboxdev.neocities.org/security/">Out of the Box Security</a>'
            f'<a href="{sub}history/">History</a></nav>')
stamp = now.astimezone(PST).strftime('%Y-%m-%d %H:%M PST')
FOOT = '<footer class="panel small">Headlines belong to their sources. This page links out and copies only the headline and a short excerpt. Rebuilt automatically by a scheduled job.</footer></div>'

pinned = [('Reuters', 'AI systems from Anthropic and OpenAI reported vulnerable to Chinese state hackers (FT report)', 'https://www.reuters.com/legal/litigation/anthropic-openai-systems-vulnerable-chinese-state-hackers-ft-reports-2026-12-04/'),
('Fox News', 'China-linked hackers likely behind AI-driven breaches at CIA, FBI, USDA networks, report says', 'https://www.foxnews.com/us/china-linked-hackers-likely-behind-ai-driven-breaches-cia-fbi-usda-networks-report.amp')]
pin = ''.join(f'<article class="item pin"><div class="meta"><span class="tag pinned">PINNED</span> <span class="src">{n}</span></div><h3><a href="{u}" target="_blank" rel="noopener noreferrer">{E(t)}</a></h3><p>Link sent in by the site owner. Headline paraphrased from the link address, not pulled from a feed.</p></article>' for n, t, u in pinned)
links = [('Infowars shows (audio/video feeds)', 'https://rss.infowars.com/Indexes.html', 'Feeds are shows only, no article feed.'),
('NewsWars / Summit News / Prison Planet', 'https://www.newswars.com/', 'Infowars-orbit article sites. They block automated fetching, so link only.'),
('banned.video', 'https://banned.video/', 'No official feed. Link only.'), ('Red Ice TV', 'https://redice.tv/', 'No pullable feed. Link only.'),
('Whatfinger News', 'https://www.whatfinger.com/', 'Feed is only link roundups. Link only.'), ('David Icke', 'https://davidicke.com/', 'Feed is blocked. Link only.'),
('PolitiFact', 'https://www.politifact.com/', 'Blocks automated fetching. Link only.'), ('Reuters', 'https://www.reuters.com/', 'No public feed. Link only.')]
lk = ''.join(f'<li><a href="{u}" target="_blank" rel="noopener noreferrer">{E(n)}</a><br><span class="small">{E(m)}</span></li>' for n, u, m in links)
def themeblock(n, rx, h):
    ms = bool(re.search(rx, cy_text, re.I))
    li = ''.join(f'<li><a href="{E(d["link"],quote=True)}" target="_blank" rel="noopener noreferrer">{E(d["title"])}</a> <span class="src">{E(d["src"])}</span></li>' for d in h[:3])
    b = '<span class="tag rep">ALSO IN HACKER/CYBER FEEDS</span>' if ms else '<span class="tag unv">FRINGE ONLY (THIS PULL)</span>'
    return f'<section class="theme"><h3>{E(n)} <span class="count">{len(h)} items</span></h3>{b}<ul>{li}</ul></section>'
fsrc = ', '.join(n for n, g, u in FEEDS if g == 'fringe'); csrc = ', '.join(n for n, g, u in FEEDS if g == 'cyber'); fcsrc = ', '.join(n for n, g, u in FEEDS if g == 'fact')
psrc = ', '.join(n for n, g, u in FEEDS if g == 'prep')
nm = sum(1 for d in fr if match(d))
warn = f'<p class="small">Feeds that failed on this run: {E(", ".join(failed))}</p>' if failed else ''
boot = f'> connecting to {len(FEEDS)} feeds...\\n> {len(fr)+len(cy)+len(fcl)+len(pp)} items decrypted\\n> trending themes: {len(themes)}\\n> status: DO NOT TRUST ANYTHING. CHECK EVERYTHING.\\n> '
main = (head('RBox Mirror // SIGNAL BOARD', '../', '') +
 f'<header class="panel hero glow"><div><p class="eyebrow">RBox Mirror // auto-refreshing</p><h1>SIGNAL BOARD</h1><p class="tagline">The latest spicy news and the theories everyone is chasing. Read it all, believe it carefully.</p></div>'
 f'<div class="status-card"><p>PULLED: <span>{stamp}</span></p><p>FRINGE ITEMS: <span>{len(fr)}</span></p><p>CYBER ITEMS: <span>{len(cy)}</span></p><p>IN THE ARCHIVE: <span>{len(arch)}</span></p><p>CLEARANCE: <span class="redact">TOP SECRET</span></p></div></header>'
 f'<div class="term"><div class="bar">root@rbox-mirror:~# ./signal --pull all --classified</div><pre id="t"></pre></div>'
 f'<div class="panel"><p class="warn">CLASSIFIED // FOR ENTERTAINMENT</p><p class="legend small"><span class="tag unv">UNVERIFIED</span> from a fringe source, not fact-checked here. <span class="tag rep">REPORTED</span> from a security or tech outlet. <span class="tag pp">PREPPER</span> from a prepper or survivalist site. <span class="tag fc">FACT-CHECK</span> is a fact-checker\'s own article, with its own rating inside. <span class="tag pinned">PINNED</span> is a link the site owner sent. Tags are by source, not per claim. A "possible fact-check match" is an automatic word match, so it can be wrong. Open the fact-check to see what the checker concluded. Older headlines: see <a href="history/">History</a>.</p>{warn}</div>'
 f'<section class="panel featured"><h2>Trending theories <span class="small">(themes that recur across the fringe pull)</span></h2>{"".join(themeblock(*t) for t in themes)}</section>'
 f'<section class="panel"><h2>Pinned</h2>{pin}</section>'
 f'<section class="panel fcl"><h2>Fact-check lane <span class="small">{E(fcsrc)}</span></h2><p class="small">The checkers\' own articles, newest first. Ratings are theirs, not ours.</p><div class="cols">{"".join(card(d) for d in fcl)}</div></section>'
 f'<div class="cols"><section class="panel"><h2>Fringe wire</h2><p class="small">{E(fsrc)}. {nm} items below have a possible fact-check match.</p>{"".join(card(d) for d in fr)}</section>'
 f'<section class="panel"><h2>Hacker / cyber wire</h2><p class="small">{E(csrc)}</p>{"".join(card(d,False) for d in cy)}</section></div>'
 f'<section class="panel"><h2>Prepper wire <span class="small">{E(psrc)}</span></h2><p class="small">What the preppers and survivalists are writing about. Tagged by source, not checked here.</p><div class="cols">{"".join(card(d,False) for d in pp)}</div></section>'
 f'<section class="panel"><h2>More sources (links only)</h2><ul class="srcs">{lk}</ul></section>' + FOOT +
 f'<script>(function(){{var s="{boot}";var el=document.getElementById("t"),i=0;(function n(){{el.textContent=s.slice(0,i)+(i%2?"_":"");if(i<s.length){{i++;setTimeout(n,18)}}else el.innerHTML=el.textContent.replace(/_$/,"")+\'<span class="cursor">_</span>\'}})()}})();</script></body></html>')

FILT = '''<script>(function(){var q=document.getElementById("q"),chips=document.querySelectorAll(".chips button"),on=null;function f(){var v=(q.value||"").toLowerCase();document.querySelectorAll(".item").forEach(function(a){var ok=(!on||a.dataset.src===on)&&(!v||a.textContent.toLowerCase().indexOf(v)>-1);a.style.display=ok?"":"none"})}
q.addEventListener("input",f);chips.forEach(function(b){b.addEventListener("click",function(){on=(on===b.dataset.s)?null:b.dataset.s;chips.forEach(function(x){x.classList.toggle("on",x.dataset.s===on)});f()})})})();</script>'''
def chips(items):
    return '<div class="chips">' + ''.join(f'<button data-s="{E(s)}">{E(s)}</button>' for s in sorted({i["src"] for i in items})) + '</div>'
files = {'index.html': main}
days = sorted(byday, reverse=True)
for day in days:
    its = sorted(byday[day], key=eff, reverse=True)
    idx = days.index(day)
    nav = ''.join([f'<a href="{days[idx+1]}.html">&larr; {days[idx+1]}</a> ' if idx + 1 < len(days) else '', f'<a href="{days[idx-1]}.html">{days[idx-1]} &rarr;</a>' if idx > 0 else ''])
    files[f'history/{day}.html'] = (head(f'Signal Board // {day}', '../../', '../') +
      f'<header class="panel"><p class="eyebrow">SIGNAL BOARD // ARCHIVE</p><h1>{day}</h1><p class="small">{len(its)} headlines first seen this day (Pacific time). <a href="./">All days</a> &middot; {nav}</p></header>'
      f'<section class="panel"><input id="q" class="srch" placeholder="filter this day..." autocomplete="off">{chips(its)}</section>'
      f'<section class="panel">{"".join(card(d, False, True) for d in its)}</section>' + FOOT + FILT + '</body></html>')
rows = ''.join(f'<li><a href="{d}.html">{d}</a> <span class="small">{len(byday[d])} items</span></li>' for d in days)
files['history/index.html'] = (head('Signal Board // History', '../../', '../') +
  f'<header class="panel hero glow"><div><p class="eyebrow">SIGNAL BOARD // ARCHIVE</p><h1>HISTORY</h1><p class="tagline">Every headline the board has pulled, kept by day. {len(arch)} items across {len(days)} days.</p></div></header>'
  f'<section class="panel"><h2>Search everything</h2><input id="sq" class="srch" placeholder="search all headlines (e.g. iran, vaccine, bitcoin)..." autocomplete="off"><p class="small" id="sc"></p><div id="sr"></div></section>'
  f'<section class="panel"><h2>Days</h2><ul class="days">{rows}</ul></section>' + FOOT +
  '''<script>(function(){var D=null,q=document.getElementById("sq"),r=document.getElementById("sr"),c=document.getElementById("sc");function esc(s){return s.replace(/[&<>"]/g,function(x){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[x]})}
function run(){var v=q.value.toLowerCase().trim();if(v.length<2){r.innerHTML="";c.textContent="";return}var out=D.filter(function(i){return(i.t+" "+i.s).toLowerCase().indexOf(v)>-1});c.textContent=out.length+" match"+(out.length==1?"":"es")+(out.length>150?" (showing 150)":"");r.innerHTML=out.slice(0,150).map(function(i){return '<article class="item"><div class="meta"><span class="src">'+esc(i.s)+'</span> <a href="'+i.d+'.html">'+i.d+'</a></div><h3><a href="'+esc(i.l)+'" target="_blank" rel="noopener noreferrer">'+esc(i.t)+'</a></h3></article>'}).join("")}
q.addEventListener("input",function(){if(D)return run();fetch("search.json").then(function(x){return x.json()}).then(function(j){D=j;run()})})})();</script></body></html>''')
GN = {'fringe': 'Fringe / conspiracy', 'cyber': 'Hacker / cyber', 'fact': 'Fact-check lane', 'prep': 'Prepper'}
def base(u): return re.match(r'https?://[^/]+', u).group(0)
sl = ''
for g, t in GN.items():
    sl += f'<h2>{t}</h2><ul class="srcs">' + ''.join(f'<li><a href="{E(base(u),quote=True)}" target="_blank" rel="noopener noreferrer">{E(n)}</a> <span class="small">feed: {E(u)}</span></li>' for n, gg, u in FEEDS if gg == g) + '</ul>'
sl += '<h2>Links only (no usable feed)</h2><ul class="srcs">' + lk + '</ul>'
files['sources.html'] = (head('Signal Board // Sources', '../', '', '<meta name="robots" content="noindex,nofollow">') +
  '<header class="panel"><p class="eyebrow">SIGNAL BOARD // INTERNAL</p><h1>SOURCES</h1><p class="small">Everything the board pulls from. Unlisted page: not in the nav, hidden from search engines.</p></header>'
  f'<section class="panel">{sl}</section>' + FOOT + '</body></html>')
files['history/search.json'] = json.dumps([dict(t=i['title'], s=i['src'], l=i['link'], d=i['day']) for i in sorted(arch.values(), key=eff, reverse=True)], ensure_ascii=False, separators=(',', ':'))

out = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else 'site'
for p, c in files.items():
    fp = os.path.join(out, p); os.makedirs(os.path.dirname(fp), exist_ok=True); open(fp, 'w', encoding='utf-8').write(c)
print('built', len(files), 'files into', out)

# ---------- upload ----------
if '--upload' in sys.argv:
    key = os.environ['NEOCITIES_API_KEY']; H = {'Authorization': 'Bearer ' + key}
    def api(path, data=None, headers=None):
        req = urllib.request.Request('https://neocities.org/api/' + path, data=data, headers=dict(H, **(headers or {})))
        return json.load(urllib.request.urlopen(req, timeout=60))
    lst = api('list?path=' + urllib.parse.quote(BASE, safe=''))
    remote = {x['path']: x.get('sha1_hash') for x in lst.get('files', []) if not x.get('is_directory')}
    todo = []
    for p, c in files.items():
        b = c.encode('utf-8'); full = f'{BASE}/{p}'
        if remote.get(full) != hashlib.sha1(b).hexdigest(): todo.append((full, b))
    print('uploading', len(todo), 'of', len(files))
    for i in range(0, len(todo), 20):
        bd = uuid.uuid4().hex; body = b''
        for full, b in todo[i:i+20]:
            body += (f'--{bd}\r\nContent-Disposition: form-data; name="{full}"; filename="{os.path.basename(full)}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode() + b + b'\r\n'
        body += f'--{bd}--\r\n'.encode()
        print(api('upload', body, {'Content-Type': 'multipart/form-data; boundary=' + bd}))
