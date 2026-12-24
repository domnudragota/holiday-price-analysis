import pytest

from holiday_scraper.cli import main


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            ["--destination", "1367"],
            "Live pilot requires exactly one destination",
        ),
        (
            ["--max-pages", "2"],
            "Live pilot allows exactly one page",
        ),
        (
            ["--max-offers", "4"],
            "Live pilot allows at most 3 offers",
        ),
        (
            ["--max-requests", "6"],
            "Live pilot allows at most 5 requests",
        ),
        (
            ["--delay", "0"],
            "Live pilot requires a delay of at least 2 seconds",
        ),
    ],
)
def test_live_pilot_limits(arguments, message, capsys):
    argv = [
        "collect",
        "--source",
        "christian-tour",
        "--live",
        "--destination",
        "3714",
        "--max-pages",
        "1",
        "--max-offers",
        "3",
        "--max-requests",
        "5",
        "--delay",
        "2",
        "--catalog",
        "/nonexistent",
        *arguments,
    ]

    with pytest.raises(SystemExit) as exc:
        main(argv)

    assert exc.value.code == 2
    assert message in capsys.readouterr().err
