"""Unit tests for the safe 1-click GitHub auto-updater (ZIP overlay, anti-zip-slip & version checks)."""
import io
import json
import zipfile

from app import updater


def _make_github_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_check_and_apply_zip_update_protects_secrets_and_blocks_zip_slip(tmp_path):
    # Simulate an extracted ZIP install with an older VERSION.json and protected local files
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "index.html").write_text("old-html", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "keep.txt").write_text("do-not-touch", encoding="utf-8")
    (tmp_path / "VERSION.json").write_text(json.dumps({"commit": "1111111aaaaaaa"}), encoding="utf-8")

    fake_remote = lambda: {
        "commit": "2222222bbbbbbb",
        "short_commit": "2222222",
        "message": "Add auto-updater",
        "date": "2026-12-05T20:50:00Z",
        "url": "https://github.com/styxone/professeur-ia-local/commit/2222222",
    }

    chk = updater.check_for_updates(tmp_path, remote_fetcher=fake_remote)
    assert chk["mode"] == "zip"
    assert chk["update_available"] is True
    assert chk["local"]["short_commit"] == "1111111"
    assert chk["remote"]["short_commit"] == "2222222"

    archive = _make_github_zip({
        "professeur-ia-local-main/app/index.html": b"new-html",
        "professeur-ia-local-main/README.md": b"# Updated README",
        # Malicious & protected entries that MUST be ignored
        "professeur-ia-local-main/.venv/keep.txt": b"hacked",
        "professeur-ia-local-main/app/secret.dpapi": b"nope",
        "professeur-ia-local-main/../../outside.txt": b"escape",
    })

    res = updater.apply_update(
        tmp_path,
        remote_fetcher=fake_remote,
        zip_downloader=lambda: archive,
        install_deps=False,
    )
    assert res["updated"] is True
    assert res["new_commit"] == "2222222"
    assert (tmp_path / "app" / "index.html").read_text(encoding="utf-8") == "new-html"
    assert (tmp_path / "README.md").read_text(encoding="utf-8") == "# Updated README"
    # Protected files untouched and malicious files skipped
    assert (tmp_path / ".venv" / "keep.txt").read_text(encoding="utf-8") == "do-not-touch"
    assert not (tmp_path / "app" / "secret.dpapi").exists()
    assert not (tmp_path.parent / "outside.txt").exists()

    # Second check now reports up to date
    chk2 = updater.check_for_updates(tmp_path, remote_fetcher=fake_remote)
    assert chk2["update_available"] is False
    res2 = updater.apply_update(tmp_path, remote_fetcher=fake_remote, install_deps=False)
    assert res2["updated"] is False
    assert res2["already_latest"] is True
