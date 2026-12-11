"""Redraw the README's graphics: python docs/graphics.py [--screenshots]

Each one is a small web page in the dashboard's own style, photographed in light and dark with
Google Chrome. --screenshots also retakes the dashboard pictures; start docs/demo.py first.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DOCS = Path(__file__).resolve().parent
WEB = DOCS.parent / "autoapply" / "web" / "templates"
CHROME = os.environ.get("CHROME") or shutil.which("google-chrome") or \
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
TOKENS = re.search(r":root \{(.*?)\n  \}", (WEB / "base.html").read_text(), re.S).group(1)
DARK = re.search(r"prefers-color-scheme: dark\) \{\s*:root \{(.*?)\n    \}", (WEB / "base.html").read_text(), re.S).group(1)
PIP = (WEB / "_pip.html").read_text()

CSS = """
* { box-sizing: border-box; margin: 0; }
body { width: 1160px; background: var(--bg); color: var(--text); font: 500 20px/1.45 "DM Sans", sans-serif; padding: 32px 40px 38px; }
h1, h2, b.n { font-family: "Space Grotesk", sans-serif; letter-spacing: -.02em; }
h2 { font-size: 34px; line-height: 1.15; margin-bottom: 6px; }
.sub { color: var(--muted); font-size: 19px; }
.card { background: var(--panel); border: 2px solid var(--line); border-radius: 16px; box-shadow: 5px 5px 0 var(--shadow); }
.pip { width: 160px; height: 200px; shape-rendering: crispEdges; flex: none; } .pip g { display: none; } .pip .p-cheer { display: inline; }
.dark .pip rect[fill="#2b2731"] { fill: #8b8497; }
"""

# Where the postings from one long run ended up, one dot per 100.
DOTS = [("off", 748, "Ruled out by your filters", "74,757"), ("title", 27, "Ruled out by title", "2,734"),
        ("poor", 36, "Read in full, not a fit", "3,588"), ("wait", 18, "Waiting or set aside", "1,825"),
        ("good", 3, "Worth a look", "339")]
POINTS = [("The kind of role you want", 30), ("Skills it requires", 30), ("Nice-to-have skills", 10),
          ("Years of experience", 10), ("Location", 10), ("Pay", 5), ("Company stage", 5)]
STEPS = [("Find", "company job boards and your LinkedIn alerts", "free", ""),
         ("Filter", "location, age, and titles you don't want", "free", ""),
         ("Screen", "a quick read of each title that's left", "Haiku", ""),
         ("Score", "the full posting against your profile, out of 100", "Haiku", ""),
         ("Draft", "your resume, a letter, and the form's questions", "Sonnet", ""),
         ("Check", "every claim against your profile", "Sonnet", ""),
         ("You submit", "read it over, change what you like, and send it yourself", "you", "you")]


def banner() -> tuple[str, int]:
    pip = re.sub(r"\{#.*?#\}", "", PIP, flags=re.S)
    return f"""<style>
      .top {{ display: flex; align-items: center; gap: 44px; padding: 10px 24px 0; }}
      .brand {{ display: inline-block; font: 700 25px/1 "Space Grotesk"; letter-spacing: .03em; color: #23202a; background: #d9f59a;
        padding: 11px 20px; border-radius: 99px; transform: rotate(-2deg); box-shadow: 4px 4px 0 #ff7ab6; margin-bottom: 22px; }}
      h1 {{ font-size: 60px; line-height: 1.05; }} .tag {{ font-size: 24px; color: var(--muted); margin-top: 14px; }}
    </style><div class="top">{pip}<div><span class="brand">LEGWORK</span>
      <h1>Finds the jobs<br>worth your time.</h1>
      <p class="tag">It reads every new posting, picks out the few that fit you,<br>and gets the application ready. You send it.</p></div></div>""", 366


def pipeline() -> tuple[str, int]:
    cards = "".join(f"""<div class="card step {cls}"><span class="num">{i}</span><b class="n">{name}</b>
        <p>{what}</p><span class="who {who}">{who}</span></div>""" for i, (name, what, who, cls) in enumerate(STEPS, 1))
    return f"""<style>
      .steps {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 22px; margin-top: 24px; }}
      .step {{ padding: 18px 20px 58px; position: relative; min-height: 196px; }}
      .step.you {{ grid-column: span 2; background: var(--pink-bg); }}
      .num {{ display: inline-grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; background: var(--chip);
        color: var(--muted); font: 700 16px "Space Grotesk"; margin-right: 10px; vertical-align: 4px; }}
      .you .num {{ background: var(--accent); color: var(--panel); }}
      .step b {{ font-size: 27px; }} .step p {{ color: var(--muted); font-size: 18px; line-height: 1.35; margin-top: 8px; }}
      .who {{ position: absolute; left: 20px; bottom: 18px; font-size: 15px; font-weight: 700; padding: 3px 12px; border-radius: 99px;
        background: var(--sky-bg); color: var(--sky); }}
      .who.free {{ background: var(--lime-bg); color: var(--lime); }} .who.Sonnet {{ background: var(--violet-bg); color: var(--violet); }}
      .who.you {{ background: var(--accent); color: var(--panel); }}
    </style><h2>From posting to application</h2><p class="sub">The free steps go first, so Claude only reads what's left.</p>
    <div class="steps">{cards}</div>""", 586


def dots() -> tuple[str, int]:
    marks = "".join(f'<i class="{key}"></i>' * n for key, n, _, _ in DOTS)
    legend = "".join(f'<li class="{key}"><i class="{key}"></i><b class="n">{count}</b><span>{label}</span></li>' for key, _, label, count in DOTS)
    return f"""<style>
      :root {{ --d1: #ddd2c0; --d2: #a89f98; --d3: #6d6674; --hot: var(--series-apps); }}
      .dark {{ --d1: #413b4a; --d2: #6f6879; --d3: #a59eae; }}
      .grid {{ display: grid; grid-template-columns: repeat(52, 1fr); gap: 6px; margin: 24px 0 26px; }}
      .grid i, .key i {{ aspect-ratio: 1; border-radius: 50%; background: var(--d1); display: block; }}
      i.title {{ background: var(--d2) !important; }} i.poor {{ background: var(--d3) !important; }}
      i.wait {{ background: none !important; border: 2.5px solid var(--d2); }}
      i.good {{ background: var(--hot) !important; }} .grid i.good {{ box-shadow: 0 0 0 2px var(--bg), 0 0 0 4px var(--hot); }}
      .key {{ list-style: none; padding: 0; display: grid; grid-template-columns: repeat(5, auto); justify-content: space-between; gap: 14px; }}
      .key li {{ position: relative; padding-left: 28px; }} .key i {{ position: absolute; left: 0; top: 9px; width: 17px; }}
      .key b {{ display: block; font-size: 27px; line-height: 1.25; }} .key span {{ color: var(--muted); font-size: 17px; }}
    </style><h2>83,243 postings, and 339 worth a look</h2><p class="sub">Each dot is 100 postings.</p>
    <div class="grid">{marks}</div><ul class="key">{legend}</ul>""", 594


def score() -> tuple[str, int]:
    rows = "".join(f'<span class="l">{name}</span><span class="t"><i style="width:calc({pts / 30:.4f} * (100% - 60px))"></i><b class="n">{pts}</b></span>'
                   for name, pts in POINTS)
    return f"""<style>
      .bars {{ display: grid; grid-template-columns: 290px 1fr; gap: 13px 22px; margin-top: 26px; align-items: center; }}
      .l {{ text-align: right; font-size: 20px; }} .t {{ display: flex; align-items: center; gap: 12px; }}
      .t i {{ height: 24px; background: var(--series-apps); border-radius: 0 5px 5px 0; display: block; }} .t b {{ font-size: 22px; }}
    </style><h2>What makes a good fit</h2><p class="sub">Every posting gets a score out of 100. Two things decide most of it.</p>
    <div class="bars">{rows}</div>""", 470


def shoot(url: str, out: Path, width: int, height: int, dark: bool) -> None:
    out.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        p = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}",
                              "--hide-scrollbars", "--force-device-scale-factor=2", f"--window-size={width},{height}",
                              "--virtual-time-budget=5000", f"--blink-settings=preferredColorScheme={0 if dark else 1}",
                              f"--screenshot={out}", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        size, deadline = -1, time.time() + 40
        while time.time() < deadline and p.poll() is None:   # Chrome doesn't always exit once it's done
            time.sleep(.5)
            now = out.stat().st_size if out.exists() else -1
            if now > 0 and now == size:
                break
            size = now
        p.kill()
        p.wait()
    print(out.name, "ok" if out.exists() else "FAILED")


def main() -> None:
    for draw in (banner, pipeline, dots, score):
        body, height = draw()
        for mode in ("light", "dark"):
            page = Path(tempfile.gettempdir()) / f"legwork-{draw.__name__}-{mode}.html"
            page.write_text(f"""<!doctype html><html class="{mode}"><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap" rel="stylesheet">
<style>:root {{{TOKENS}}} {':root {' + DARK + '}' if mode == 'dark' else ''}{CSS}</style><body>{body}</body></html>""")
            shoot(page.as_uri(), DOCS / f"{draw.__name__}-{mode}.png", 1160, height, mode == "dark")
    if "--screenshots" in sys.argv:
        for mode in ("light", "dark"):
            shoot("http://localhost:8821/", DOCS / f"dashboard-{mode}.png", 1160, 892, mode == "dark")


if __name__ == "__main__":
    main()
