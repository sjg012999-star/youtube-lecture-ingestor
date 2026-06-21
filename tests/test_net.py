import os

from slide_capture.net import ensure_ca_bundle


def test_respects_existing_ssl_cert_file(monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", "/custom/ca.pem")
    assert ensure_ca_bundle() is False
    assert os.environ["SSL_CERT_FILE"] == "/custom/ca.pem"


def test_sets_certifi_bundle_when_unset(monkeypatch):
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    applied = ensure_ca_bundle()
    # certifi is a declared dependency, so the fallback should apply and point
    # SSL_CERT_FILE at an existing cacert.pem.
    assert applied is True
    path = os.environ["SSL_CERT_FILE"]
    assert path.endswith("cacert.pem")
    assert os.path.exists(path)
