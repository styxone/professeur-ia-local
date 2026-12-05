import pytest


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    from app import storage

    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test.sqlite3")



@pytest.fixture(autouse=True)
def isolate_gemini_credentials(monkeypatch, tmp_path):
    from app import credentials

    key_file = credentials.key_file
    monkeypatch.setattr(credentials, 'key_file', lambda: tmp_path / 'ProfesseurIA' / 'credentials' / key_file().name)
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
