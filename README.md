# Stock Research Desk (S&P 500)

Answers two questions for a long-term investor: **which stock to buy**, and **at what price**. Should you buy now,
or leave a limit order lower because of what happened last week and what is coming up?

Live site: https://gunaas1993.github.io/stock-screener/ (rebuilt hourly by GitHub Actions)

```bash
source .venv/bin/activate
python -m stockscreener run --open            # full build: ~10 min first time, faster when cached
python -m stockscreener run --only NVDA,GOOGL # quick local build of just these research pages
python -m stockscreener backtest              # replay the Buy Score on 5 years of history
```

Output: `output/site/` (open `index.html` directly, no server needed) and `output/ranked.csv`.

## Home page
- **Market backdrop**: S&P 500, Nasdaq, VIX, Treasury yields, dollar, oil, gold, bitcoin, plus plain-English notes
  ("VIX 22: nervous market, limit orders fill more often").
- **Today's trade plans**: which high-scoring stocks are buyable now (at support) and which deserve limit orders,
  with the limit price and the odds it fills within two weeks.
- **Coming up**: Fed decisions, CPI, jobs, PPI, PCE, options expiry and big-company earnings for the next two weeks.
- The ranked tables (Mag 7, watchlist, top 100) with a Buy Score, the 5-point checklist and each stock's plan.

## Research page (click any stock)
- **Trade plan** (top of the page): a verdict (BUY NOW, SCALE IN, LIMIT, WAIT, AVOID), the orders to place (price,
  share of the position, fill odds in 1 and 2 weeks, why that level), how long to keep them open, the price at which
  to reassess, and upside markers. The "why" ties it to the last 5 sessions and the scheduled events ahead.
- **Next session and this week**: the normal range from options-implied (or recent) volatility, the options market's
  priced move to the next expiry, and base rates such as "after 4+ down days in a row NVDA rose the next day 54% of the time".
- **Price chart**: 1D to 2Y, 50/200-day averages, plan levels, earnings and big-move markers; hover to see why it moved.
- **Highlights**: red/amber/green flags. Missed EPS estimates, estimate cuts, downtrends and earnings in the next 2
  weeks come first.
- **Why it moved**: a day-by-day timeline. Each notable day gets a reason drawn from earnings (estimate vs actual),
  analyst rating and target changes, Fed/CPI/jobs days, the market and sector moving together, and headlines. With a
  Perplexity key, the biggest moves also get a web-sourced one-line explanation.
- **Earnings**: EPS estimate vs actual for 8 quarters with beat/miss and the stock's reaction, plus the next report's
  consensus and expected move.
- **Financials**: quarterly and annual revenue, margins, EPS, free cash flow, buybacks, cash and debt, and analyst estimates and revisions.
- **Sidebar**: upcoming events (with how this stock has moved on past Fed/CPI/jobs days), support and resistance levels,
  analyst targets and recent actions, an investor scorecard, key stats and headlines.
- **Ask**: a chat panel on every page. Without a key it answers from the page's data ("Where will NVDA trade
  tomorrow?", "Should I buy now or set a limit?"). Click the gear icon to add a Perplexity or Claude API key for open-ended questions with live
  web search. The key is stored only in your browser and sent only to the provider you choose.

## How the entry levels and fill odds work (`stockscreener/levels.py`, `outlook.py`)
Support levels come from the 20/50/100/200-day averages, swing lows and highs, heavy-volume price zones, unfilled
gaps, the 52-week range and round numbers. Levels within 1.2% of each other are merged, and a level counts for more
when several of these point to the same price. Fill odds are the chance the price trades at a level within N sessions if it moves randomly at
its options-implied volatility (or recent volatility when options are unavailable). They measure how reachable a price is, not
where the stock will go. Research aid, not financial advice.

## Configuration
- `WATCHLIST` (environment variable or repo variable, e.g. `AMD,AVGO,NFLX`): extra S&P 500 stocks that always get a page.
- `PERPLEXITY_API_KEY` (repo secret, optional): AI explanations of big moves and a daily brief. Explanations of past days
  are reused from the live site, so each one is generated only once. Budget: `AI_MAX_NEW_EXPLANATIONS` (default 250 per build).
- Event calendar (`stockscreener/calendar_data.py`): Fed, CPI, jobs, PPI, PCE dates and NYSE holidays through 2027,
  from federalreserve.gov, bls.gov and bea.gov. Update it once a year.

## Buy Score (weights in `stockscreener/config.py`)
upside 20% · momentum 20% · value 20% · growth 15% · quality 15% · consensus 10%.
Analyst upside is shrunk when few analysts cover the stock or they disagree, and capped at +60%.
Checklist (P R E C M): cheap vs sector, revenue +10%, EPS beat >= 2%, positive cash flow, net margin >= 10%.

## Hourly refresh
GitHub's built-in scheduler only fires every 3-7 hours on free repos, so the reliable trigger is an external
hourly timer that calls the workflow. One-time setup (free, ~5 min):

1. GitHub -> Settings -> Developer settings -> Fine-grained tokens -> Generate new token.
   Repository access: only `stock-screener`. Permissions: **Actions: Read and write**. Expiry: 1 year.
2. Create a free account at https://cron-job.org and add a job:
   - URL: `https://api.github.com/repos/gunaas1993/stock-screener/actions/workflows/refresh.yml/dispatches`
   - Schedule: every hour (e.g. minute 5)
   - Request method: POST, expected status 204
   - Headers: `Authorization: Bearer <token>`, `Accept: application/vnd.github+json`,
     `X-GitHub-Api-Version: 2022-11-28`, `Content-Type: application/json`
   - Body: `{"ref":"main","inputs":{"source":"timer"}}`

The workflow skips the build if the live page is under 45 minutes old, so extra triggers are harmless.
Pushes and the "Run workflow" button (source = manual) always rebuild.
