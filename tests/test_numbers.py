"""Number reading: European formats, scale words in several languages, and a scale the quote states but the value lost."""

import pytest

from linkup_agent.ledger import numbers_in, parse_number
from linkup_agent.loop import with_quote_scale


@pytest.mark.parametrize("text,expected", [
    ("€3 billion", 3e9), ("€3bn", 3e9), ("$478,834 million", 4.78834e11), ("12k", 12000),
    ("132 117", 132117), ("132\u202f117", 132117), ("132\u00a0117 habitants", 132117), ("1 234 567", 1234567),
    ("2,5 millions", 2.5e6), ("47,50", 47.5), ("1,234", 1234), ("1,234,567", 1234567), ("3 milliards d'euros", 3e9),
    ("3 Md€", 3e9), ("1,7 Mrd. Euro", 1.7e9), ("250 Mio. Euro", 2.5e8), ("8,893", 8893), ("-1.5 million", -1.5e6),
    ("2026", 2026), ("15 rue des Halles", 15),
])
def test_parse_number_formats(text, expected):
    assert parse_number(text) == pytest.approx(expected)


def test_numbers_in_reads_spaced_thousands_and_decimal_commas():
    found = numbers_in("Annecy (74010): 132 117 habitants, soit 2,5 % de plus")
    assert 132117 in found and 2.5 in found


def test_a_scale_stated_in_the_quote_is_restored():
    assert with_quote_scale("3", "a €3 billion Series D announced on September 8, 2026") == pytest.approx(3e9)
    assert with_quote_scale("3", "closed a €3bn ($3.21bn) Series D in September") == pytest.approx(3e9)
    assert with_quote_scale("8,893", "Total revenues were $8,893 million for the quarter") == pytest.approx(8.893e9)
    assert with_quote_scale("3", "Mistral has 3 offices and raised a lot") == 3            # no scale beside the number
    assert with_quote_scale("3000000000", "a €3 billion Series D") == pytest.approx(3e9)   # already scaled: left alone
    assert with_quote_scale("47.5", "$47.50 per share in cash") == 47.5
