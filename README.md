# Market Session Audit

A small, dependency-free Python CLI for validating daily OHLCV files before analysis. It checks explicit trading calendars, volume-unit contracts, and when data becomes usable. It does not retrieve data, place orders, or promise that validated data is accurate.

## Quickstart

Python 3.10+; from the extracted project directory:

    python -m market_session_audit examples/bars.csv --calendar examples/calendar.csv
    python -m market_session_audit examples/bars.csv --calendar examples/calendar.csv --decisions examples/decisions.csv --format json --output audit.json

The first command reports zero errors. The second intentionally detects a lookahead violation and exits 1. Optional installation: `python -m pip install .` (requires setuptools at build time); then use `market-session-audit` instead of `python -m market_session_audit`.

    python -m market_session_audit examples/bars.csv --calendar examples/calendar.csv --unit XSHG=shares --symbol XSHG:DEMO1 --symbol XHKG:DEMO2

## Input contract

All files are UTF-8 CSV with headers. Required columns:

- Bars: market, symbol, date, open, high, low, close, volume, volume_unit, available_at.
- Calendar: market, date, session, close_at. Session must be open, half, or closed; closed rows have blank close_at.
- Optional decisions: market, symbol, date (source bar date), decision_at.

Date uses YYYY-MM-DD. Timestamps are ISO 8601 with offsets; close_at uses exchange-local date and offset. For full daily bars, available_at is the actual latest time required fields were available, not the timestamp of an early partial snapshot. A decision predating availability is lookahead; equal timestamps pass, assuming data was observable then. For randomly timed closing auctions use the observed close timestamp or a conservative latest closing bound.

Volumes declare shares, lots, or contracts. Optional --unit MARKET=UNIT asserts expected units; mixed units per symbol are flagged. No automatic conversion is attempted because lot sizes depend on instrument and date. Missing rows are never assumed zero. Numeric checks use decimal arithmetic.

A declared open or half session with no bar is flagged for each expected symbol. Supply repeated --symbol MARKET:SYMBOL to define coverage; otherwise only observed symbols are checked. Include all relevant calendar dates, including explicitly closed dates, in your desired audit interval, and use only instruments expected to trade during it (suspensions and listings require appropriate scoping). Outside-calendar data generates warnings, not authoritative closure assertions. Partial/intraday and adjusted datasets require separate contracts.

The example prices, instrument identifiers and availability timestamps are **synthetic**. Calendar dates are a limited documented illustration, not a calendar service: 2026-12-24 and 25 cross-market sessions based on HKEX 2026 Stock Connect calendar and cash-market trading hours. Hong Kong's half-day closing auction randomly closes at 12:08–12:10, so the example uses the conservative latest timestamp. Sources:
- [HKEX 2026 calendar](https://www.hkex.com.hk/-/media/HKEX-Market/Mutual-Market/Stock-Connect/Reference-Materials/Trading-Hour%2C-Trading-and-Settlement-Calendar/2026-Calendar_pdf_e.pdf)
- [HKEX cash market hours](https://www.hkex.com.hk/en/Services/Trading-hours-and-Severe-Weather-Arrangements/Trading-Hours/Securities-Market?sc_lang=en)

## Outputs

Text or JSON; zero exit code when there are no detected errors (warnings may remain), 1 for errors, 2 for invalid inputs or execution arguments. JSON issues identify code, severity, market, symbol, date, row and detail. The library function `market_session_audit.cli.audit(bars, calendar, decisions=None, expected_units=None, universe=None)` returns a Python dictionary.

## Tests

    python -m unittest discover -s tests -v

## Limits and roadmap

No automatic calendar completeness guarantee, corporate action adjustment, suspended-security detection, feed authentication, tick-level checks, statistical outlier detection, exchange timezone validation, or trading advice. The example calendar is deliberately tiny. Potential future work: licensed calendar adapters, date-varying symbol eligibility, XLSX import, unit conversion metadata, and richer anomaly rules. Reproduce problems with synthetic or redistributable fixtures, never proprietary market data, private strategy code, or credentials.

## Contributing

Open an issue for reproducible bugs or proposed checks, describe the schema and expected behavior, and provide a minimal non-sensitive fixture. Add a unit test for each fix. No existing adoption or funding is claimed.

MIT license. This is a standalone starter project; review code, test, adapt and maintain it before describing your role or application eligibility.

## 中文快速开始

解压后在文件夹打开终端，先运行 `python -m unittest discover -s tests -v`，然后执行上面的 Quickstart 命令。第二个示例故意产生未来数据错误；不是程序故障。行情样本均是虚构数据。替换自己的 CSV 时，请遵守交易日、单位、数据可用时间字段约定。当前不直接接入 iFinD，不包含任何真实行情或交易策略。
上传 GitHub：创建空仓库，进入仓库，使用 Add file > Upload files 上传解压后的文件（含隐藏的 .github 和 .gitignore；或用 Git 命令提交），不要上传 ZIP 本身。请自行确认名称及许可、核对所有文件无敏感信息，再公开并持续维护。
