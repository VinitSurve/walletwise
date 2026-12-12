from app.config import PROJECT_ROOT, _parse_positive_int, load_env_file


def test_load_env_file_reads_key_values_without_overwriting_existing(
    tmp_path,
    monkeypatch,
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# Comment line\n"
        "WALLETWISE_DB_PATH=custom/test.db\n"
        "FRANKFURTER_TIMEOUT_SECONDS=\"25\"\n"
        "EXISTING_VAR='from_file'\n",
        encoding="utf-8",
    )

    monkeypatch.delenv("WALLETWISE_DB_PATH", raising=False)
    monkeypatch.delenv("FRANKFURTER_TIMEOUT_SECONDS", raising=False)
    monkeypatch.setenv("EXISTING_VAR", "already_set")

    load_env_file(env_file)

    import os

    assert os.environ["WALLETWISE_DB_PATH"] == "custom/test.db"
    assert os.environ["FRANKFURTER_TIMEOUT_SECONDS"] == "25"
    assert os.environ["EXISTING_VAR"] == "already_set"


def test_load_env_file_ignores_missing_file(tmp_path):
    load_env_file(tmp_path / "nonexistent.env")


def test_parse_positive_int_rejects_non_positive(monkeypatch):
    monkeypatch.setenv("FRANKFURTER_TIMEOUT_SECONDS", "0")

    try:
        _parse_positive_int("FRANKFURTER_TIMEOUT_SECONDS", 15)
        assert False, "Expected ValueError"
    except ValueError as error:
        assert "positive integer" in str(error)


def test_project_root_points_to_repository():
    assert (PROJECT_ROOT / "app" / "config.py").exists()
