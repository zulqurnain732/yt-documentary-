import os, re, csv, glob, json, shutil, zipfile, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path.cwd()
WORK = ROOT / "work"
PR   = WORK / "proj"
OUT  = ROOT / "output"
(PR / "assets").mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

def sh(cmd, check=True):
    print("\n>>>", " ".join(map(str, cmd)), flush=True)
    r = subprocess.run(list(map(str, cmd)), text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"Exit {r.returncode}: {cmd}")
    return r

def get_input(patterns, env_key, dst):
    for pat in patterns:
        hits = [p for p in glob.glob(str(ROOT / pat)) if Path(p).is_file()]
        if hits:
            shutil.copy(hits[0], dst)
            print(f"Using repo file: {hits[0]}", flush=True)
            return
    url = os.environ.get(env_key, "").strip()
    if not url:
        raise FileNotFoundError(f"Repo mein {patterns} upload karein ya {env_key} paste karein.")
    import gdown
    gdown.download(url=url, output=str(dst), quiet=False, fuzzy=True)
    if not dst.exists() or dst.stat().st_size < 1000:
        raise RuntimeError(f"{env_key} download fail hua. Drive link ko 'Anyone with the link' par set karein.")

plugin_zip = WORK / "plugin.zip"
get_input(["*.plugin", "*.zip"], "PLUGIN_URL", plugin_zip)
get_input(["*.mp3", "*.wav"], "AUDIO_URL", PR / "voice.mp3")

with zipfile.ZipFile(plugin_zip) as z:
    z.extractall(WORK / "plugin")

SC = WORK / "plugin/skills/7x-documentary/scripts"
os.chdir(PR)

dur = float(subprocess.check_output([
    "ffprobe", "-v", "error", "-show_entries", "format=duration",
    "-of", "default=noprint_wrappers=1:nokey=1", "voice.mp3"
], text=True).strip())
print(f"Audio duration: {dur:.2f}s", flush=True)

# 1. Word timestamps
r = sh(["python3", SC / "timing.py", "transcribe", "voice.mp3", "--out", "words.json"], False)
if r.returncode != 0 or not (PR / "words.json").exists():
    from faster_whisper import WhisperModel
    segs, _ = WhisperModel("base", device="cpu", compute_type="int8").transcribe("voice.mp3", word_timestamps=True)
    (PR / "words.json").write_text(json.dumps(
        [{"word": w.word.strip(), "start": round(w.start, 3)} for s in segs for w in (s.words or [])]
    ))

W = []
def fl(x):
    if isinstance(x, list):
        for i in x: fl(i)
    elif isinstance(x, dict):
        if ("word" in x or "text" in x) and "start" in x:
            t = re.sub(r"[^a-z0-9]", "", str(x.get("word") or x.get("text")).lower())
            if t: W.append((t, float(x["start"])))
        for k in ("words", "segments", "items"):
            if k in x: fl(x[k])
fl(json.loads((PR / "words.json").read_text()))
print(f"Words aligned: {len(W)}", flush=True)

# 2. Editorial 1080p cards + Wikimedia/Openverse archival photos
def fnt(p, s):
    try: return ImageFont.truetype(p, s)
    except Exception: return ImageFont.load_default()

def card(path, badge, title, sub, mode="card"):
    im = Image.new("RGB", (1920, 1080), (14, 18, 24))
    d = ImageDraw.Draw(im)
    for x in range(0, 1920, 64): d.line([(x, 0), (x, 1080)], fill=(22, 30, 40))
    for y in range(0, 1080, 64): d.line([(0, y), (1920, y)], fill=(22, 30, 40))
    d.rectangle([48, 48, 1872, 1032], outline=(60, 82, 105), width=2)
    fb = fnt("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 28)
    ft = fnt("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 72)
    fs = fnt("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 40)
    d.rectangle([80, 80, 120 + int(d.textlength(badge, font=fb)), 132], fill=(255, 176, 32))
    d.text((98, 90), badge, fill=(14, 18, 24), font=fb)
    d.text((88, 180), title, fill=(242, 245, 248), font=ft)
    d.text((90, 285), sub, fill=(127, 211, 255), font=fs)
    if mode == "chart":
        pts = [(180, 780), (460, 650), (760, 440), (1050, 520), (1360, 720), (1740, 920)]
        d.line(pts[:3], fill=(127, 211, 255), width=9)
        d.line(pts[2:], fill=(255, 86, 70), width=10)
        d.text((660, 385), "PEAK ~$90 (2000)", fill=(255, 176, 32), font=fb)
        d.text((1340, 850), "NOV 28, 2001: < $1", fill=(255, 95, 85), font=fb)
    elif mode == "net":
        d.rectangle([700, 430, 1220, 560], fill=(30, 42, 58), outline=(127, 211, 255), width=4)
        d.text((790, 468), "ENRON CORP.", fill=(255, 255, 255), font=fnt("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 46))
        for nx, lb in [(360, "CHEWCO"), (960, "LJM 1 & 2"), (1560, "RAPTORS")]:
            d.line([(960, 560), (nx, 760)], fill=(255, 176, 32), width=6)
            d.rectangle([nx - 200, 760, nx + 200, 890], fill=(24, 30, 42), outline=(255, 176, 32), width=3)
            d.text((nx - 110, 806), lb, fill=(255, 176, 32), font=fb)
    im.save(path, quality=94)

CR = []
def get_a(fn, q, b, t, s, m="card"):
    rel = f"assets/{fn}"
    p = PR / rel
    if q:
        sh(["python3", SC / "fetch_assets.py", "auto", q, "--out", rel, "--landscape"], False)
        if p.exists() and p.stat().st_size > 15000:
            try:
                with Image.open(p) as im:
                    if im.width >= 500 and im.height >= 300: return rel
            except Exception: pass
    card(p, b, t, s, m)
    CR.append((rel, "Original case-file graphic", "Generated locally"))
    return rel

A = {
  "p122": get_a("01_p122.png", None, "FORTUNE // PAGE 122", "ONE SENTENCE. $60B ERASED.", "How does Enron actually make its money?"),
  "flr":  get_a("02_flr.png", None, "HOUSTON // JAN 1998", "THE FAKE TRADING FLOOR", "48 hours earlier: an empty concrete shell"),
  "lay":  get_a("03_lay.jpg", "Kenneth Lay Enron", "EXECUTIVES", "LAY & SKILLING", "Built a fake room to sell a fake future"),
  "pipe": get_a("04_pipe.jpg", "natural gas pipeline Texas", "1985 - 1989", "PIPES TO STOCKS", "Trading natural gas like Wall Street stocks"),
  "fst":  get_a("05_fst.jpg", "New York Stock Exchange 1990s", "1990 HIRES", "SKILLING & FASTOW", "Pure money moving at lightning speed"),
  "sec":  get_a("06_sec.jpg", "Securities and Exchange Commission Washington", "JAN 30, 1992", "MARK-TO-MARKET", "20 years of guessed profits booked on Day 1"),
  "twr":  get_a("07_twr.jpg", "Enron Center Houston", "PEAK 2000", "ENRON CENTER HOUSTON", "$100B revenue · $90 shares · 20,000 workers"),
  "net":  get_a("08_net.png", None, "SHADOW ENTITIES", "CHEWCO · LJM · RAPTORS", "Billions in debt hidden off the balance sheet", "net"),
  "and":  get_a("09_and.jpg", "Chicago financial district buildings", "WATCHDOGS", "ARTHUR ANDERSEN LLP", "The referee stood on the team's payroll"),
  "box":  get_a("10_box.png", None, "FEB - APR 2001", "ENRON IS A BLACK BOX", "No balance sheet on live earnings call"),
  "wat":  get_a("11_wat.jpg", "Sherron Watkins Congress", "AUG 2001", "VP SHERRON WATKINS", "Warned Lay: an elaborate accounting hoax"),
  "shr":  get_a("12_shr.png", None, "OCT - NOV 2001", "1 TON SHREDDED", "5 years of books restated (-$600M profit)"),
  "crs":  get_a("13_crs.png", None, "NOV 28, 2001", "FROM $90 TO UNDER $1", "Dynegy rescue deal collapsed", "chart"),
  "crt":  get_a("14_crt.jpg", "Supreme Court of the United States Washington", "2002 - 2005", "ANDERSEN COLLAPSES", "28,000 jobs lost before 2005 reversal"),
  "sox":  get_a("15_sox.jpg", "George W Bush signing Sarbanes-Oxley Act", "JULY 2002", "SARBANES-OXLEY ACT", "CEOs sign their numbers or risk prison"),
  "vrd":  get_a("16_vrd.png", None, "FINAL VERDICTS", "LAY · FASTOW · SKILLING", "Convictions and federal prison sentences"),
}

# 3. Sync beats to narration
SP = [
  (["one","sentence"], "REVEAL_PHOTO", {"asset":A["p122"],"caption":"Page 122 · $60B Empire","tag":"Unanswered Question"}),
  (["how","does","enron"], "QUOTE", {"quote":"How does Enron actually make its money?","by":"Wall Street's Question"}),
  (["houston","texas"], "YEAR_CARD", {"year":"1998","sub":"Houston, Texas"}),
  (["sixth","floor"], "PLATE", {"asset":A["flr"],"caption":"RECONSTRUCTION — 6th Floor"}),
  (["kenneth","lay"], "REVEAL_PHOTO", {"asset":A["lay"],"caption":"Kenneth Lay & Jeffrey Skilling","tag":"Kings of the Future"}),
  (["movie","set"], "CONNECT", {"asset":A["flr"],"caption":"48 Hours Earlier: Concrete Shell","tag":"Staged Floor","stamp":"STAGED"}),
  (["mirage","began"], "YEAR_CARD", {"year":"1985","sub":"The Mirage Begins"}),
  (["trading","gas"], "REVEAL_PHOTO", {"asset":A["pipe"],"caption":"1989 · Gas Traded Like Stocks","tag":"Pipeline Merger"}),
  (["andrew","fastow"], "CONNECT", {"asset":A["fst"],"caption":"Skilling & Andrew Fastow","tag":"Pure Money Fast"}),
  (["mark","to","market"], "REVEAL_PHOTO", {"asset":A["sec"],"caption":"Jan 30, 1992 · Mark-to-Market","tag":"20 Years Booked Day 1"}),
  (["november","1999"], "YEAR_CARD", {"year":"1999","sub":"EnronOnline Launches"}),
  (["100","billion"], "COUNTER", {"count":[0,100],"prefix":"$","suffix":"B","label":"Reported Revenue · Fortune #7"}),
  (["20000","workers"], "REVEAL_PHOTO", {"asset":A["twr"],"caption":"Enron Center · Peak $60B","tag":"Countdown Started"}),
  (["dark","basement"], "PLATE", {"asset":A["net"],"caption":"ILLUSTRATION — Shadow Debt Boxes"}),
  (["arthur","andersen"], "CONNECT", {"asset":A["and"],"caption":"Arthur Andersen LLP","tag":"Referee on Payroll"}),
  (["bethany","mclean"], "YEAR_CARD", {"year":"2001","sub":"March 5 · Fortune Magazine"}),
  (["is","enron","overpriced"], "QUOTE", {"quote":"Is Enron Overpriced?","by":"Bethany McLean · Fortune"}),
  (["black","box"], "REVEAL_PHOTO", {"asset":A["box"],"caption":"Black Box & Live Call","tag":"No Balance Sheet"}),
  (["abruptly","quit"], "YEAR_CARD", {"year":"AUG 2001","sub":"Skilling Abruptly Quits"}),
  (["watkins"], "REVEAL_PHOTO", {"asset":A["wat"],"caption":"VP Sherron Watkins","tag":"Elaborate Hoax"}),
  (["70","million"], "COUNTER", {"count":[0,70],"prefix":"$","suffix":"M","label":"Stock Sold by Skilling"}),
  (["incredible","bargain"], "QUOTE", {"quote":"Your stock is an incredible bargain.","by":"Kenneth Lay · Sept 26, 2001"}),
  (["618","million"], "COUNTER", {"count":[0,618],"prefix":"-$","suffix":"M","label":"Q3 Loss · $1.2B Equity Wiped"}),
  (["shredders","roared"], "PLATE", {"asset":A["shr"],"film":"bw","caption":"1 Ton Shredded · 5 Years Restated"}),
  (["below","one","dollar"], "PLATE", {"asset":A["crs"],"caption":"Stock Crash: $90 -> Under $1"}),
  (["chapter","11"], "YEAR_CARD", {"year":"DEC 2, 2001","sub":"Chapter 11 Bankruptcy · $63B"}),
  (["jobs","vanished"], "COUNTER", {"count":[0,20000],"label":"Enron Jobs Vanished"}),
  (["supreme","court"], "REVEAL_PHOTO", {"asset":A["crt"],"caption":"28,000 Andersen Jobs Lost","tag":"2005 Reversal Too Late"}),
  (["sarbanes","oxley"], "CONNECT", {"asset":A["sox"],"caption":"July 2002 · Sarbanes-Oxley","tag":"Sign Numbers or Risk Prison"}),
  (["may","2006"], "REVEAL_PHOTO", {"asset":A["vrd"],"caption":"Lay · Fastow · Skilling","tag":"Final Verdicts"}),
  (["25","years","later"], "NETWORK", {}),
  (["stays","the","same"], "END_TITLE", {"title":"The $60 Billion Mirage","sub":"How do they actually make money?"}),
]

ts = [None] * len(SP); ts[0] = 0.0; cur = 0
for idx in range(1, len(SP)):
    ph = SP[idx][0]; L = len(ph)
    for i in range(cur, len(W) - L + 1):
        if all(p == W[i + k][0] or (len(p) >= 4 and p in W[i + k][0]) for k, p in enumerate(ph)):
            if W[i][1] > (ts[idx - 1] or 0.0) + 1.5:
                ts[idx] = W[i][1]; cur = i + 1
            break
for idx in range(len(ts)):
    if ts[idx] is None:
        pi = max(j for j in range(idx) if ts[j] is not None)
        nx = [j for j in range(idx + 1, len(ts)) if ts[j] is not None]
        ni = nx[0] if nx else len(ts)
        tp, tn = ts[pi], (ts[ni] if nx else max(dur - 4.0, ts[pi] + 3.0))
        ts[idx] = round(tp + (idx - pi) / (ni - pi) * (tn - tp), 2)
for i in range(1, len(ts)):
    if ts[i] < ts[i - 1] + 2.0: ts[i] = round(ts[i - 1] + 2.0, 2)
if ts[-1] > dur - 3.0:
    sc = (dur - 3.0) / ts[-1]
    ts = [round(x * sc, 2) for x in ts]

beats = []
for i, (_, rec, ex) in enumerate(SP):
    t0 = round(ts[i], 2)
    t1 = round(ts[i + 1], 2) if i + 1 < len(SP) else round(dur, 2)
    b = {"start": t0, "end": t1, "recipe": rec, **ex}
    if rec in ("REVEAL_PHOTO", "CONNECT"): b["mark_t"] = round(min(t0 + 0.9, (t0 + t1) / 2), 2)
    beats.append(b)
(PR / "beats.json").write_text(json.dumps(beats, indent=2))

cfile = PR / "credits.csv"
has_hdr = cfile.exists() and cfile.stat().st_size > 0
with open(cfile, "a", newline="") as f:
    w = csv.writer(f)
    if not has_hdr: w.writerow(["file", "source", "license"])
    w.writerows(CR)

# 4. Scaffold -> Render -> Sound -> Mix
sh(["python3", SC / "docu_engine.py", "scaffold", "beats.json", "--audio", "voice.mp3", "--out", "project.json"])
pj = json.loads((PR / "project.json").read_text())
pj["quality"] = 1.2
(PR / "project.json").write_text(json.dumps(pj, indent=2))
sh(["python3", SC / "docu_engine.py", "validate", "project.json"], False)
sh(["python3", SC / "docu_engine.py", "render", "project.json", "--out", "board.mp4"])
sh(["python3", SC / "sound_bed.py", "project.json", "--out", "bed.wav", "--mood", "dark"])
sh(["python3", SC / "mix.py", "--video", "board.mp4", "--voice", "voice.mp3", "--bed", "bed.wav", "--out", "final.mp4", "--crf", "23"])

for fn in ["final.mp4", "credits.csv", "project.json", "beats.json"]:
    if (PR / fn).exists():
        shutil.copy(PR / fn, OUT / fn)
print("\n=== RENDER COMPLETE ===", flush=True)
