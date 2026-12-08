# Cageside Ledger

UFC forecasts, historical backtests, frozen prediction journals, and settled results. See `PROJECT_CONTEXT.md` for the model and `research/REFRESH.md` for the refresh procedure. The dashboard is served from `dist/`. The private provider service requires its own authenticated hosting environment.

The public dashboard is https://cageside-ledger.vercel.app/. The Refresh Cageside Ledger workflow checks the official UFC card, reconciles ESPN fighter IDs, reads paired DraftKings moneylines and rebuilds the existing frozen models. Final results require agreement between UFC and ESPN. On a source failure each failed projection retains its last successful version. The workflow verifies the public responses after publishing. The GitHub Actions tab also supports a manual refresh.
