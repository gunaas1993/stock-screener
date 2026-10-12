# S&P 500 Opportunity Screener

Ranks every S&P 500 stock, shows the **Magnificent 7 first**, then the **100 best other ideas**
ordered by analyst upside %. Each stock gets a 0-100 **Buy Score**.

```bash
source .venv/bin/activate
python -m stockscreener run --open     # ~3 min first time, seconds when cached (6h)
python -m stockscreener backtest       # replay the model on 5 years of history
```

Outputs: `output/report.html` (sortable, with a "where do I put $10-40k" splitter),
`output/ranked.csv`, `output/backtest.md`.

## What it tracks
Price, P/E, forward P/E, EPS, average analyst target (+ high/low, analyst count), upside %,
revenue/EPS growth, 12-1m / 6m / 3m momentum, analyst rating, Zacks Rank, Finviz consensus,
estimate revisions, upgrades/downgrades, earnings-surprise history, next earnings date.

## Buy Score (weights in `stockscreener/config.py`)
upside 20% · momentum 20% · value 20% · growth 15% · quality 15% · consensus 10%.
Analyst upside is shrunk when few analysts cover the stock or they disagree, and capped at +60%.
Quality = net margin, free-cash-flow margin, margin trend, size of the latest EPS beat.

## Quarterly view and the 5-point checklist
Every listed stock shows 5 quarters of revenue (sparkline), YoY growth, latest EPS beat %, net margin and FCF margin.
Click a row for the full quarter-by-quarter table. The checklist (P R E C M) = cheap vs sector, revenue +10%,
EPS beat >= 2%, positive cash flow, net margin >= 10%. Both tables load sorted by Buy Score, highest first.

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
