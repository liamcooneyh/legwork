<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/banner-dark.png">
  <img alt="Legwork finds the jobs worth your time. It reads every new posting, picks out the few that fit you, and gets the application ready. You send it." src="docs/banner-light.png">
</picture>

# Legwork

Finding a handful of jobs worth applying to can take hours of scrolling, so Legwork does the
scrolling. It checks company job boards and LinkedIn alert emails, scores every posting against
your background, and gets an application ready for the ones that fit. You read it over and send it
yourself.

It's a Python app on a small Fly.io machine, with a dashboard that works on a phone and a Chrome
extension that fills in the forms.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dots-dark.png">
  <img alt="Of 83,243 postings, 74,757 were ruled out by filters, 2,734 were ruled out by title, 3,588 were read in full and weren't a fit, 1,825 were waiting or set aside, and 339 were worth a look." src="docs/dots-light.png">
</picture>

## Try it with made-up jobs

You don't need an API key or any accounts for this, only Python 3.12.

```bash
git clone https://github.com/liamcooneyh/legwork && cd legwork
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python docs/demo.py        # then open http://localhost:8821
```

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dashboard-dark.png">
  <img alt="The Legwork dashboard with sample data: hours saved, the last run, drafts ready to fill, drafts that need an answer, and how many jobs are at each stage." src="docs/dashboard-light.png">
</picture>

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pipeline-dark.png">
  <img alt="Seven steps: find jobs on company boards and LinkedIn alerts (free), filter by location, age, and title (free), screen the titles that are left (Haiku), score the full posting out of 100 (Haiku), draft the resume, letter, and answers (Sonnet), check every claim against your profile (Sonnet), and then you submit." src="docs/pipeline-light.png">
</picture>

Most postings get ruled out before Claude ever sees them, which keeps a run cheap. A small model
does the high-volume reading, and a stronger one gives a second opinion when a score is close.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/score-dark.png">
  <img alt="How the 100 points are split: 30 for the kind of role you want, 30 for the skills it requires, and 10 each for nice-to-have skills, years of experience, and location, then 5 each for pay and company stage." src="docs/score-light.png">
</picture>

Every score shows its work: what matched, what didn't, and where in your profile it looked. If it
missed something you've done, **I've done this** adds it to your profile and scores the job again.

## What it won't do

| It won't | How that's enforced |
|---|---|
| **Submit anything** | The extension fills in the form and stops. You read it and press Submit. |
| **Make things up** | Your profile is the only source. Every resume bullet has to point to the one it came from, a second pass checks the claims, and code rejects any number that isn't yours. |
| **Put words in your mouth** | Resume bullets stay the way you wrote them. Letters and answers get compared with lines you've said do and don't sound like you, and that step can only cut or simplify. |
| **Guess on the big questions** | Work authorization, sponsorship, salary, and demographic answers are checked in code. If something doesn't line up, the draft waits for you. |
| **Get around a CAPTCHA** | Bot checks and emailed codes are yours to do. |
| **Scrape LinkedIn** | It reads the alert emails LinkedIn already sends you, then finds the same job on the company's own site. |
| **Apply to ten jobs at one company** | The best fit gets prepared. The rest are held next to it so you can swap. |

## What's on the dashboard

| Page | What it's for |
|---|---|
| **Overview** | What needs you now, and how the current run is going |
| **Ready** | Applications to look over and send, with a filter for startups or remote jobs |
| **Applications** | Everything you've sent, updated from your email as companies reply |
| **Impact** | Hours saved, minutes per application, and what it cost |
| **Jobs**, **LinkedIn** | Everything it's found, including jobs you'd apply to on the company's own site |
| **Companies**, **Filters** | Which job boards it watches and what it skips |
| **Profile** | What it knows about you, with every past version |

A job's page also has **Reach a person**, which looks for a founder or hiring manager on public
pages and drafts a short note to them.

## Set it up for yourself

After the steps above, you'll need an Anthropic API key and Chromium:

```bash
.venv/bin/playwright install chromium
cp .env.example .env                                 # add ANTHROPIC_API_KEY and a DASHBOARD_PASSWORD
cp config.example.yaml config.yaml                   # the jobs you want: titles, locations, preferences
cp profile/profile.example.yaml profile/profile.yaml # or: .venv/bin/autoapply import-resume your_resume.pdf
.venv/bin/autoapply serve                            # http://localhost:8080
```

Your `.env`, `config.yaml`, `profile/profile.yaml`, and `data/` all stay out of git.

| Command | What it does |
|---|---|
| `autoapply discover` | Finds and filters jobs without calling Claude, so it's free |
| `autoapply run-once` | Does one full run now |
| `autoapply build-boards` | Turns `companies.txt` into the list of boards to watch |
| `autoapply check-boards` | Makes sure every board on the list still works |
| `pytest -q -m "not network"` | Runs the tests |

## The Chrome extension

The extension fills a prepared draft into the application in your own browser and records the
application when you submit.

1. Open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked**, and choose the
   `extension/` folder.
2. In the extension's settings, enter your dashboard address, username, and password, then
   **Save**. It should say **Connected ✓**.
3. On any draft, click **Fill in Chrome ↗**. The form fills in about a minute; review it, change
   anything you like, and press Submit. The job moves to Applications on its own, including when
   the thank-you page opens in a new tab or on the company's own site.

It talks to dashboards on `*.fly.dev` and localhost. If you host somewhere else, add your address
to `host_permissions` in `extension/manifest.json`.

<details>
<summary><b>Put it on Fly.io</b></summary>

1. Install flyctl and sign in: `curl -L https://fly.io/install.sh | sh`, then `fly auth login`.
2. `cp fly.example.toml fly.toml` and pick a unique `app = "..."` name. Then create the app and
   its volume:

   ```bash
   fly launch --no-deploy --copy-config
   ```

   ```bash
   fly volumes create autoapply_data --size 1 --region ewr
   ```

3. Set the secrets yourself (they never go in files):

   ```bash
   fly secrets set ANTHROPIC_API_KEY=... DASHBOARD_PASSWORD='a-long-password'
   ```

4. Deploy. This uploads your local `config.yaml` and `profile/profile.yaml` with the code:

   ```bash
   fly deploy
   ```

5. Open `https://<app-name>.fly.dev`, sign in as `admin`, and press **Run now**.

The first run reads a lot of postings, so it's the most expensive one. After that, a run every
four hours only reads what's new. Before redeploying, wait for a run to finish (the Overview shows
when one is going): a deploy restarts the machine.

</details>

<details>
<summary><b>Phone notifications, email tracking, and Google Drive copies</b></summary>

- **Phone notifications:** install the ntfy app, subscribe to a long random topic name, and set
  `NOTIFY_URL=https://ntfy.sh/<your-topic>` (Slack and Discord webhooks work too). You hear about
  runs that prepared drafts, things that need you, and replies from companies.
- **LinkedIn alerts and reply tracking:** read-only Gmail access, either an IMAP app password
  (`IMAP_USER`, `IMAP_PASSWORD`) or the Gmail API (`autoapply google-auth gmail`). The app reads
  LinkedIn alert emails and replies about your applications, and moves stages forward.
- **Copies in Google Drive:** `autoapply google-auth drive` lets the app keep a folder per
  application with the exact resume, cover letter, and answers you sent, plus nightly database
  backups. It uses Google's `drive.file` permission, so it can only see files it created.

</details>

## What it costs

| | |
|---|---|
| **Scoring a job** | well under 1¢ |
| **Preparing an application** | about 10–20¢ |
| **Fly.io** | about $10–12 a month |

There's a daily cap on new applications, and the Impact page shows what you've spent.

## Where things are

| Path | What |
|---|---|
| `autoapply/pipeline.py` | The run, from finding jobs to preparing them |
| `autoapply/llm.py` | Every Claude prompt and the checks around it |
| `autoapply/voice.py` | Keeping the writing in your own voice |
| `autoapply/people.py` | Finding someone to contact at a company |
| `autoapply/sources/` | Job boards and LinkedIn alerts |
| `autoapply/apply/` | Reading forms and checking the answers |
| `autoapply/web/` | The dashboard |
| `extension/` | The Chrome extension |
| `docs/` | The demo, and the script that draws these graphics |

## Known limits

- It can prepare applications for Greenhouse, Lever, and Ashby. Jobs on Workday, iCIMS, and other
  sites show up as ones to apply to yourself, with a resume and letter if you want them.
- If your profile can't answer a question, the application waits under **Needs you**. Tick
  **Remember** when you answer and it won't ask again.

## License

MIT. See [LICENSE](LICENSE).
