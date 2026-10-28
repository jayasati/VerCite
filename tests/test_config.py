from pathlib import Path

from vericite.config import load_settings, read_env_file


def test_defaults_are_relative_to_repo_root(tmp_path):
    settings = load_settings(environ={}, env_file=tmp_path / "missing.env", root=tmp_path)

    assert settings.data_dir == tmp_path / "data"
    assert settings.checkpoint_dir == tmp_path / "checkpoints"
    assert settings.reports_dir == tmp_path / "reports" / "generated"
    assert settings.seed == 42


def test_env_file_overrides_defaults(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\n\nVERICITE_DATA_DIR=my_data\nVERICITE_SEED='7'\n")

    settings = load_settings(environ={}, env_file=env_file, root=tmp_path)

    assert settings.data_dir == tmp_path / "my_data"
    assert settings.seed == 7


def test_environment_variable_beats_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("VERICITE_SEED=7\n")

    settings = load_settings(environ={"VERICITE_SEED": "99"}, env_file=env_file, root=tmp_path)

    assert settings.seed == 99


def test_absolute_path_is_kept(tmp_path):
    absolute = tmp_path / "elsewhere"

    settings = load_settings(
        environ={"VERICITE_DATA_DIR": str(absolute)}, env_file=tmp_path / "none", root=tmp_path
    )

    assert settings.data_dir == absolute


def test_example_env_file_is_valid_and_has_no_secrets():
    example = Path(__file__).resolve().parent.parent / ".env.example"
    values = read_env_file(example)

    assert set(values) == {
        "VERICITE_DATA_DIR",
        "VERICITE_CHECKPOINT_DIR",
        "VERICITE_REPORTS_DIR",
        "VERICITE_SEED",
        "SEMANTIC_SCHOLAR_API_KEY",  # Phase 10: listed so users know the name; value must stay empty
        "OPENAI_API_KEY",  # D-074: same rule
        "VERICITE_AI_CHECK",
    }
    assert values["SEMANTIC_SCHOLAR_API_KEY"] == ""
    secret_like = [k for k in values if any(word in k for word in ("KEY", "TOKEN", "SECRET", "PASSWORD"))]
    assert all(values[k] == "" for k in secret_like)
