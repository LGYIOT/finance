# Market-data provider and licensing gate

Review date: 2026-12-01.

## Technical candidate: Twelve Data

Official references:
- Commercial and personal usage: https://support.twelvedata.com/en/articles/5332349-commercial-and-personal-usage
- Terms: https://twelvedata.com/terms
- API docs: https://twelvedata.com/docs/advanced/batch-requests
- Batch API: https://support.twelvedata.com/en/articles/5203360-batch-api-requests
- Symbol catalog: https://support.twelvedata.com/en/articles/5620513-how-to-find-all-available-symbols-at-twelve-data

Findings from current vendor material:
- Basic/free access is for evaluation and is not licensed for commercial use.
- Individual plans are for personal/internal use and are not appropriate for public/customer-facing quote display.
- Business plan commercial display is subject to exchange licensing. Redistribution/external display requires an applicable Redistribution Rights add-on or separate written agreement.
- Non-US regional price data needs additional approval for commercial use; CN, HK and US permissions must be confirmed separately.
- Batch requests are supported; credits are consumed per requested instrument/sub-request and concurrency depends on plan.
- Catalog presence does not prove the account has price-data entitlement.

Decision:
- Twelve Data is implemented as a technical adapter only, not approved for public production display.
- `PROVIDER_ENABLED` remains false by default. Production startup also requires `PROVIDER_PUBLIC_DISPLAY_APPROVED` when the real provider is enabled. Do not set it without confirmed rights.
- The request body follows the support guide; the adapter parses both that guide’s response wrapper and the advanced API reference response wrapper. The request has not been exercised with a credentialed vendor account.
- The application reports delay as UNKNOWN unless entitlement metadata is verified. It never claims realtime based solely on a quote response.
- Do not scrape websites or use undocumented endpoints as fallback.

Before production enablement obtain written confirmation for:
1. CN (SSE/SZSE/BSE), HKEX and each intended US exchange.
2. Equities, ETFs, indices, sectors and open-end fund NAV separately.
3. Public display/redistribution rights, attribution, cache retention and derived-data restrictions.
4. Rate limits, batch limits, credits, concurrency, uptime and support.
5. Delay/realtime classification and market session metadata.

References:
- https://support.twelvedata.com/en/articles/5332349-commercial-and-personal-usage
- https://twelvedata.com/terms
