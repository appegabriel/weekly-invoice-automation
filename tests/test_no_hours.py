"""Guardrail: an invoice must NEVER show hours (see CLAUDE.md, business rules)."""
import re
from datetime import date
from pathlib import Path

import pytest
from reportlab import rl_config

from invoicer.__main__ import build_invoice
from invoicer.config import load_config
from invoicer.pdf import render_pdf

HOURS = re.compile(r"\b(hours?|hrs?)\b", re.IGNORECASE)
PDF_STRING = re.compile(rb"\(((?:\\.|[^\\)])*)\)\s*Tj")


@pytest.fixture
def render_text(tmp_path, monkeypatch):
    """Render the example invoice and return the text drawn on its pages."""
    # Uncompressed page streams can be read without a PDF library.
    monkeypatch.setattr(rl_config, "pageCompression", 0)

    def render(**overrides):
        cfg = load_config(str(Path(__file__).parent.parent / "config.example.yml"))
        cfg.update(overrides)
        inv = build_invoice(cfg, date(2026, 11, 13))
        data = render_pdf(inv, cfg, tmp_path / "x.pdf").read_bytes()
        strings = [re.sub(rb"\\([()\\])", rb"\1", s) for s in PDF_STRING.findall(data)]
        text = b" ".join(strings).decode("latin-1")
        # Fail loudly if extraction stops working, so the check never passes on empty text.
        assert inv.number in text and "Superannuation" in text and "PAYMENT DETAILS" in text
        return text

    return render


def test_invoice_never_shows_hours(render_text):
    assert HOURS.search(render_text()) is None


@pytest.mark.parametrize("line", ["38 hours", "1 Hour", "7.6 hrs", "Rate per hr"])
def test_hours_check_catches_hours_in_the_pdf(render_text, line):
    assert HOURS.search(render_text(services_provided=[line]))
