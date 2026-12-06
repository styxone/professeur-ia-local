"""Tests for token-count-preserving French technical pronunciation normalizer."""
from app import pronunciation


def test_intune_and_tech_terms_for_edge_and_kokoro():
    sample = "Microsoft Intune et Entra ID sécurisent le Cloud, les Endpoints, Autopilot, MDM et BYOD."
    edge_out = pronunciation.prepare_speech_text(sample, language="fr", engine="edge")
    kokoro_out = pronunciation.prepare_speech_text(sample, language="fr", engine="kokoro")

    assert "Inn-tioune" in edge_out
    assert "Entra Aï-Di" in edge_out
    assert "End-poyntes" in edge_out
    assert "Auto-païlote" in edge_out
    assert "M-D-M" in edge_out
    assert "B-Y-O-D" in edge_out
    # Edge Multilingual handles Cloud natively, while Kokoro FR gets phonetic Claoude
    assert "Cloud" in edge_out
    assert "Claoude" in kokoro_out
    assert "Inn-tioune" in kokoro_out

    # Exact whitespace-token preservation guarantees 1-to-1 Edge WordBoundary karaoke sync
    assert len(edge_out.split()) == len(sample.split())
    assert len(kokoro_out.split()) == len(sample.split())


def test_english_text_unchanged():
    sample = "Microsoft Intune and Entra ID manage Cloud endpoints."
    assert pronunciation.prepare_speech_text(sample, language="en", engine="edge") == sample
    assert pronunciation.prepare_speech_text(sample, language="en", engine="kokoro") == sample
