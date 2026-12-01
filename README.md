# LGYIOT/finance

This repository currently contains an Android Gradle/Kotlin application. The WeChat Stock Market Skill implementation is being added additively on branch `feat/v0.2-market-data`; the existing Android app is not being migrated or overwritten.

## WeChat stock-market backend (v0.2)
See [backend/README.md](backend/README.md), [provider licensing gate](docs/MARKET_DATA_LICENSING.md), and [v0.2 status](docs/V0.2_STATUS.md).

The backend uses FastAPI, Redis shared quote snapshots, a provider adapter boundary, a batch collection service and cache-only public quote reads. Real provider and mock provider modes are disabled by default. Twelve Data is a technical candidate only; public display/redistribution rights and exchange entitlements must be confirmed before production.

No trading, bookkeeping, portfolio accounting, or user funds functionality is in scope.
