import pytest

from app.config import Settings, load_settings


def test_defaults() -> None:
    assert load_settings({}) == Settings(port=8080, region="local", deployment_id=None)


def test_reads_unkey_variables() -> None:
    settings = load_settings(
        {"PORT": "3000", "UNKEY_REGION": "us-east-1", "UNKEY_DEPLOYMENT_ID": "d_1"}
    )
    assert settings == Settings(port=3000, region="us-east-1", deployment_id="d_1")


@pytest.mark.parametrize("port", ["abc", "0", "70000"])
def test_rejects_invalid_port(port: str) -> None:
    with pytest.raises(ValueError, match="PORT"):
        load_settings({"PORT": port})
