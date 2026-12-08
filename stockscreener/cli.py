from __future__ import annotations

import argparse
import subprocess
import sys


def main() -> None:
    p = argparse.ArgumentParser(prog="stockscreener", description="S&P 500 opportunity screener")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="fetch data, score every S&P 500 stock, write the HTML report")
    r.add_argument("--refresh", action="store_true", help="ignore the 6h cache and re-download everything")
    r.add_argument("--open", action="store_true", help="open the site in your browser when done")
    r.add_argument("--only", default="", help="comma-separated tickers: build research pages only for these (quick local test)")

    b = sub.add_parser("backtest", help="replay the scoring model on past data and measure whether high scores moved")
    b.add_argument("--years", type=float, default=5.0)
    b.add_argument("--refresh", action="store_true")

    args = p.parse_args()

    if args.cmd == "run":
        from . import deepdive, market, pipeline, site
        from .config import MAG7, WATCHLIST
        df, ctx = pipeline.run(refresh=args.refresh)
        listed = df[df["is_mag7"] | df["in_top"] | df["ticker"].isin(WATCHLIST)]["ticker"].tolist()
        tickers = list(dict.fromkeys(MAG7 + [t for t in listed if t not in MAG7]))
        if args.only:
            tickers = [t for t in tickers if t in {x.strip().upper() for x in args.only.split(",")}]
        mk = market.build(df, tickers, ctx, refresh=args.refresh)
        docs = deepdive.build_all(df, ctx, tickers, mk, refresh=args.refresh)
        html = site.write(df, docs, mk)
        print(f"\nSite:   {html}\nPages:  {len(docs)} stocks")
        if args.open and sys.platform == "darwin":
            subprocess.run(["open", str(html)])
    elif args.cmd == "backtest":
        from . import backtest
        backtest.run(years=args.years, refresh=args.refresh)


if __name__ == "__main__":
    main()
