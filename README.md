
# Holiday Package Price Analysis

An academic project focused on collecting and analysing
holiday package data for price estimation and statistical
inference.

## Project status

The scraper supports offline processing, destination discovery,
cached package collection, hotel enrichment, and CSV export.

Christian Tour is the first implemented source adapter.
Live API collection is currently disabled pending access
permission and validation.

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
    --max-destinations 1 \
    --max-pages 1 \
    --max-offers 50 \
    --enrich
```

This command requires a destination catalog and the corresponding
cached responses. It does not currently perform live requests.

## Project structure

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

## Output files

| File | Content |
|------|---------|
| destinations.csv | Discovered destinations |
| offers.csv | Advertised holiday offers |
| hotels.csv | Hotel details and facilities |
| dataset.csv | Combined offer and hotel records |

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

Additional source adapters can be registered in cli.py.

## Purpose and responsible data collection

This project was developed for academic purposes as part of
the Exploratory Data Analysis course.

The project is non-commercial and does not aim to reproduce,
redistribute, or compete with the original travel platforms.

Automated collection is subject to the access permissions
and usage restrictions of each data source.

Raw responses and generated datasets are excluded from Git.
Personal information from individual reviews is not included
in the normalized dataset.

## Future improvements

- Validate authorized live collection.
- Add support for additional travel agencies.
- Record collection timestamps and snapshot provenance.
- Investigate multilingual agency websites.
- Preserve source language and market metadata.
- Avoid duplicate observations across localized website versions.
