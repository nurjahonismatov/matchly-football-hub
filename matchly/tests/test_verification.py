from config import Settings
from verify import configured, verify


def test_diagnostics_reject_example_credentials():
    settings = Settings(_env_file=None, bot_token="1234567890:replace_with_your_bot_token",
                        api_football_key="replace_with_your_api_football_key")
    assert not configured(settings)


async def test_missing_credentials_fail_without_disclosing_values(monkeypatch, capsys):
    monkeypatch.setattr("verify.Settings", lambda: Settings(
        _env_file=None, bot_token="1234567890:replace_with_your_bot_token",
        api_football_key="private_example_secret"))
    assert await verify(offline=True) == 1
    output = capsys.readouterr().out
    assert "private_example_secret" not in output
    assert "1234567890" not in output