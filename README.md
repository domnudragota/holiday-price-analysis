# Holiday Package Price Analysis

An academic project focused on collecting and analysing
holiday package data for price estimation and statistical
inference.

## Project status

The scraper supports:

- Offline processing of saved responses.
- Destination discovery.
- Cached package collection.
- Bounded live pilot collection.
- Hotel enrichment.
- CSV export.
- Persistent HTTP response caching.

Christian Tour is the first implemented source adapter.

The collection and enrichment workflow has been technically
validated using small live samples and reproduced offline
using cached responses.

## Requirements

- Python 3.13
- uv

## Setup

```bash
uv sync
```

## Usage

View available commands:

```bash
uv run holiday-scraper --help
```

View collection options:

```bash
uv run holiday-scraper collect --help
```

### Discover destinations

Extract destinations from a locally saved HTML page:

```bash
uv run holiday-scraper discover \
    --source christian-tour \
    --html path/to/page.html
```

### Process saved responses

Parse previously saved offer and hotel responses:

```bash
uv run holiday-scraper offline \
    --source christian-tour \
    --offers path/to/offers.json \
    --hotels path/to/hotel-1.json path/to/hotel-2.json
```

### Collect packages from cache

Process a selected destination using cached responses:

```bash
uv run holiday-scraper collect \
    --source christian-tour \
    --destination 3714 \
    --max-pages 1 \
    --max-offers 50 \
    --enrich \
    --cache-dir data/raw/cache \
    --output-dir data/processed/antalya
```

This command requires a destination catalog and the corresponding
cached responses.

Offline mode is enabled by default and does not perform
network requests.

### Bounded live pilot collection

Live collection must be explicitly enabled using the `--live`
flag and must only be used where access is permitted.

The following example demonstrates a small, targeted pilot
for a single destination:

```bash
uv run holiday-scraper collect \
    --source christian-tour \
    --live \
    --destination 203988 \
    --max-pages 1 \
    --max-offers 3 \
    --max-requests 5 \
    --delay 2 \
    --enrich \
    --cache-dir data/raw/live-pilot-sunny-beach \
    --output-dir data/processed/pilot-sunny-beach
```

Live pilot collection enforces the following limits:

| Parameter | Limit |
|-----------|-------|
| Destinations | Exactly one explicitly selected destination |
| Offer pages | Maximum one page |
| Retained offers | Maximum three |
| Network requests | Maximum five per execution |
| Request delay | Minimum two seconds |
| Request execution | Sequential |
| Automatic retries | Disabled |

The source may return more offers in a single response than
the configured number of retained offers. Only the selected
offers are kept for subsequent processing and hotel enrichment.

Hotel details are requested only once per distinct hotel
within a collection run.

These limits are intended for small technical pilots, not
continuous monitoring or exhaustive catalog collection.

They do not constitute permission from the data source.

### Reproduce a live pilot offline

Previously collected responses can be reused by running
the same command without the `--live` flag:

```bash
uv run holiday-scraper collect \
    --source christian-tour \
    --destination 203988 \
    --max-pages 1 \
    --max-offers 3 \
    --max-requests 5 \
    --enrich \
    --cache-dir data/raw/live-pilot-sunny-beach \
    --output-dir data/processed/pilot-sunny-beach
```

This reproduces the dataset from cached responses without
generating additional network traffic.

### Collection statistics

At the end of each collection run, the scraper reports:

- Number of collected offers.
- Number of collected hotels.
- Number of enriched offers.
- Number of network requests.
- Number of cache hits.
- Configured request budget.

Cache hits do not consume the network request budget.

Failed network requests consume the request budget and
are not automatically retried.

## Project structure

```text
src/holiday_scraper/
├── __main__.py       # Python module entry point
├── cli.py            # Command-line interface
├── models.py         # Normalized data models
├── http.py           # HTTP client and response cache
├── pipeline.py       # Collection and processing workflows
├── storage.py        # CSV export and dataset joining
└── sources/
    └── christian_tour/
        ├── constants.py
        ├── destinations.py
        ├── offers.py
        ├── hotels.py
        └── collection.py
tests/                # Automated tests
data/
├── raw/              # Local snapshots and cache
└── processed/        # Generated CSV files
```

## Output files

| File | Content |
|------|---------|
| destinations.csv | Discovered destinations |
| offers.csv | Advertised holiday offers |
| hotels.csv | Hotel details and facilities |
| dataset.csv | Combined offer and hotel records |
| collection_manifest.json | Collection parameters and response provenance |

The collection manifest records the configuration used during
a collection run, including destination IDs, request budgets,
cache hits, and response provenance.

Newly fetched responses include a UTC snapshot timestamp.
Previously cached responses without timestamp metadata are
represented with an unknown collection timestamp.

Dataset generation timestamps are recorded separately from
the original response collection timestamps.

Offers and hotels are associated using the agency identifier
and source hotel ID.

Missing hotel details do not cause offers to be discarded.
Lists and dictionaries are preserved as JSON strings inside
CSV fields.

## Data processing

The scraper focuses on data collection and extraction.

Data cleaning, missing-value handling, feature engineering,
exploratory analysis, and statistical modelling are performed
separately.

## Development

Run the test suite:

```bash
uv run pytest -v
```

Check code quality:

```bash
uv run ruff check src tests
uv run ruff format --check src tests
```

Apply formatting:

```bash
uv run ruff format src tests
```

Automated tests use synthetic responses and mocks and do not
require live network access.

## Extending the scraper

Each agency has a dedicated source adapter responsible for
destination discovery, offer parsing, hotel parsing, and
source-specific collection logic.

Shared data models, storage, and pipeline components are
independent of the agency.

Additional source adapters can be registered in `cli.py`.

## Purpose and responsible data collection

This project was developed for academic purposes as part of
the Exploratory Data Analysis course.

The project is non-commercial and does not aim to reproduce,
redistribute, or compete with the original travel platforms.

The collection strategy focuses on small, targeted samples
of holiday offers rather than exhaustive extraction of an
agency's catalog.

To minimize the impact on external services, the scraper:

- Uses offline processing by default.
- Requires explicit opt-in for live pilot collection.
- Enforces strict limits on live pilot size.
- Performs network requests sequentially.
- Enforces a delay between network requests.
- Uses persistent caching to avoid redundant requests.
- Deduplicates hotel enrichment requests.
- Enforces a maximum network request budget.
- Does not automatically retry failed requests.
- Does not automatically follow HTTP redirects.
- Stops on HTTP errors and access restrictions.
- Identifies itself through a dedicated User-Agent.

The scraper must not be used for abusive traffic, exhaustive
catalog extraction, repeated execution to circumvent collection
limits, or bypassing authentication, rate limiting, CAPTCHA,
or other access controls.

Automated collection is subject to the access permissions,
robots directives, and usage restrictions of each data source.
Academic intent and technical accessibility do not establish
authorization.

Raw responses and generated datasets are excluded from Git.
Personal information from individual reviews is not included
in the normalized dataset.

## Future improvements

- Evaluate dataset diversity and sampling strategies.
- Add support for additional travel agencies.
- Investigate multilingual agency websites.
- Preserve source language and market metadata.
- Avoid duplicate observations across localized website versions.