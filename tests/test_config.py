import pytest

from bot.config import ConfigError, load_config

TOKEN = "123456:ABCdef-ghiJKL_mnoPQR"
KEY = "sk-oh-test-key-123456"


@pytest.mark.smoke
def test_loads_required_values():
    cfg = load_config(
        {
            "TELEGRAM_BOT_TOKEN": TOKEN,
            "OPENHANDS_API_KEY": KEY,
            "ALLOWED_TELEGRAM_ID": "123",
        }
    )
    assert cfg.allowed_telegram_ids == frozenset({123})
    assert cfg.owner_id == 123
    assert cfg.is_allowed(123)
    assert not cfg.is_allowed(456)
    assert cfg.openhands_base_url == "https://app.all-hands.dev"
    assert cfg.api_base == "https://app.all-hands.dev/api/v1"


def test_config_defaults_and_remote_delivery_off():
    cfg = load_config(
        {
            "TELEGRAM_BOT_TOKEN": TOKEN,
            "OPENHANDS_API_KEY": KEY,
            "ALLOWED_TELEGRAM_ID": "123",
        }
    )
    assert cfg.log_level == "INFO"
    assert cfg.notifier_interval == 25
    assert cfg.db_path == "bot_state.sqlite3"
    assert cfg.attachment_document_intake_enabled is False
    assert cfg.attachment_remote_delivery_enabled is False


def test_invalid_telegram_token_message_does_not_leak_value():
    with pytest.raises(ConfigError) as exc:
        load_config(
            {
                "TELEGRAM_BOT_TOKEN": "not-a-token-secret",
                "OPENHANDS_API_KEY": KEY,
                "ALLOWED_TELEGRAM_ID": "123",
            }
        )
    assert str(exc.value) == (
        "TELEGRAM_BOT_TOKEN شكله غلط (المفروض زي 123456:ABC...)، راجع القيمة في BotFather"
    )
    assert "not-a-token-secret" not in str(exc.value)


def test_invalid_api_key_message_does_not_leak_value():
    with pytest.raises(ConfigError) as exc:
        load_config(
            {
                "TELEGRAM_BOT_TOKEN": TOKEN,
                "OPENHANDS_API_KEY": "sk-secret with space",
                "ALLOWED_TELEGRAM_ID": "123",
            }
        )
    assert str(exc.value) == (
        "OPENHANDS_API_KEY شكله غلط (فيه مسافات أو قصير جداً)، انسخه تاني من الموقع"
    )
    assert "sk-secret" not in str(exc.value)


def test_validation_order_is_preserved():
    with pytest.raises(ConfigError) as exc:
        load_config({})
    assert str(exc.value) == (
        "متغيرات بيئة ناقصة: TELEGRAM_BOT_TOKEN, OPENHANDS_API_KEY, ALLOWED_TELEGRAM_ID"
    )

    with pytest.raises(ConfigError) as exc:
        load_config(
            {
                "TELEGRAM_BOT_TOKEN": "bad",
                "OPENHANDS_API_KEY": "bad",
                "ALLOWED_TELEGRAM_ID": "bad",
                "OPENHANDS_BASE_URL": "ftp://bad",
            }
        )
    assert "TELEGRAM_BOT_TOKEN" in str(exc.value)
    assert "OPENHANDS_API_KEY" not in str(exc.value)

    with pytest.raises(ConfigError) as exc:
        load_config(
            {
                "TELEGRAM_BOT_TOKEN": TOKEN,
                "OPENHANDS_API_KEY": "short",
                "ALLOWED_TELEGRAM_ID": "bad",
                "OPENHANDS_BASE_URL": "ftp://bad",
            }
        )
    assert "OPENHANDS_API_KEY" in str(exc.value)
    assert "ALLOWED_TELEGRAM_ID" not in str(exc.value)

    with pytest.raises(ConfigError) as exc:
        load_config(
            {
                "TELEGRAM_BOT_TOKEN": TOKEN,
                "OPENHANDS_API_KEY": KEY,
                "ALLOWED_TELEGRAM_ID": "bad",
                "OPENHANDS_BASE_URL": "ftp://bad",
            }
        )
    assert str(exc.value) == "ALLOWED_TELEGRAM_ID فيه قيمة مش رقم صحيح"

    with pytest.raises(ConfigError) as exc:
        load_config(
            {
                "TELEGRAM_BOT_TOKEN": TOKEN,
                "OPENHANDS_API_KEY": KEY,
                "ALLOWED_TELEGRAM_ID": "123",
                "OPENHANDS_BASE_URL": "ftp://secret-host",
                "NOTIFIER_INTERVAL": "bad",
            }
        )
    assert str(exc.value) == "OPENHANDS_BASE_URL لازم يبدأ بـ http:// أو https://"
    assert "secret-host" not in str(exc.value)


def test_multiple_allowed_ids_are_rejected():
    # القرار 5: مستخدم واحد بس. أي أكتر من ID ⇒ رفض واضح (بدون طباعة القيم).
    with pytest.raises(ConfigError) as exc:
        load_config(
            {
                "TELEGRAM_BOT_TOKEN": TOKEN,
                "OPENHANDS_API_KEY": KEY,
                "ALLOWED_TELEGRAM_ID": "10, 20;30",
            }
        )
    assert "مستخدم واحد" in str(exc.value)
    assert "10" not in str(exc.value) and "20" not in str(exc.value)  # مفيش تسريب قيم


def test_duplicate_same_id_is_not_multiple():
    # تكرار نفس الـ ID (بفواصل/مسافات) مش "أكتر من مستخدم".
    cfg = load_config(
        {
            "TELEGRAM_BOT_TOKEN": TOKEN,
            "OPENHANDS_API_KEY": KEY,
            "ALLOWED_TELEGRAM_ID": "7, 7;7",
        }
    )
    assert cfg.allowed_telegram_ids == frozenset({7})
    assert cfg.owner_id == 7


def test_custom_interval_and_db_path():
    cfg = load_config(
        {
            "TELEGRAM_BOT_TOKEN": TOKEN,
            "OPENHANDS_API_KEY": KEY,
            "ALLOWED_TELEGRAM_ID": "1",
            "NOTIFIER_INTERVAL": "40",
            "DB_PATH": "/tmp/x.sqlite3",
        }
    )
    assert cfg.notifier_interval == 40
    assert cfg.db_path == "/tmp/x.sqlite3"


def test_missing_values_raises():
    with pytest.raises(ConfigError):
        load_config({"TELEGRAM_BOT_TOKEN": TOKEN})


def test_bad_allowed_id_raises():
    with pytest.raises(ConfigError):
        load_config(
            {
                "TELEGRAM_BOT_TOKEN": TOKEN,
                "OPENHANDS_API_KEY": KEY,
                "ALLOWED_TELEGRAM_ID": "abc",
            }
        )


def test_api_base_strips_trailing_slash():
    cfg = load_config(
        {
            "TELEGRAM_BOT_TOKEN": TOKEN,
            "OPENHANDS_API_KEY": KEY,
            "ALLOWED_TELEGRAM_ID": "1",
            "OPENHANDS_BASE_URL": "https://example.test/",
        }
    )
    assert cfg.api_base == "https://example.test/api/v1"


# =====================================================================
# OHB2-01: HTTPS enforcement — ممنوع HTTP عادي لمضيف خارجي
# =====================================================================
def _base(**over):
    env = {"TELEGRAM_BOT_TOKEN": TOKEN, "OPENHANDS_API_KEY": KEY, "ALLOWED_TELEGRAM_ID": "1"}
    env.update(over)
    return env


def test_http_external_base_url_is_rejected():
    with pytest.raises(ConfigError) as exc:
        load_config(_base(OPENHANDS_BASE_URL="http://app.all-hands.dev"))
    assert str(exc.value) == (
        "OPENHANDS_BASE_URL لازم يكون https:// لمضيف خارجي — "
        "HTTP العادي مسموح بس للتطوير المحلي (localhost/127.0.0.1)"
    )


def test_http_public_ip_is_rejected():
    with pytest.raises(ConfigError):
        load_config(_base(OPENHANDS_BASE_URL="http://8.8.8.8:8080"))


def test_https_external_base_url_is_accepted():
    cfg = load_config(_base(OPENHANDS_BASE_URL="https://app.all-hands.dev"))
    assert cfg.openhands_base_url == "https://app.all-hands.dev"


def test_http_loopback_is_allowed_for_local_dev():
    assert load_config(_base(OPENHANDS_BASE_URL="http://localhost:8000")).api_base == "http://localhost:8000/api/v1"
    assert load_config(_base(OPENHANDS_BASE_URL="http://127.0.0.1:8000")).api_base == "http://127.0.0.1:8000/api/v1"


def test_rejection_message_does_not_leak_url_credentials():
    with pytest.raises(ConfigError) as exc:
        load_config(_base(OPENHANDS_BASE_URL="http://user:secretpw@evil.test"))
    assert "secretpw" not in str(exc.value)


# =====================================================================
# (الحقل مش موجود في `Config` خلاص، فمفيش عقد يتختبر).
# =====================================================================


def test_secrets_and_repr_do_not_leak_credentials():
    cfg = load_config(
        {
            "TELEGRAM_BOT_TOKEN": TOKEN,
            "OPENHANDS_API_KEY": KEY,
            "ALLOWED_TELEGRAM_ID": "123",
        }
    )
    assert cfg.secrets == (TOKEN, KEY)
    text = repr(cfg)
    assert TOKEN not in text and KEY not in text


def test_parse_ids_skips_empty_chunks_and_rejects_empty_result():
    cfg = load_config(
        {
            "TELEGRAM_BOT_TOKEN": TOKEN,
            "OPENHANDS_API_KEY": KEY,
            "ALLOWED_TELEGRAM_ID": "123,",
        }
    )
    assert cfg.allowed_telegram_ids == frozenset({123})
    with pytest.raises(ConfigError):
        load_config(
            {
                "TELEGRAM_BOT_TOKEN": TOKEN,
                "OPENHANDS_API_KEY": KEY,
                "ALLOWED_TELEGRAM_ID": ",",
            }
        )


def test_invalid_notifier_interval_values_are_rejected():
    for value in ("abc", "4"):
        with pytest.raises(ConfigError):
            load_config(
                {
                    "TELEGRAM_BOT_TOKEN": TOKEN,
                    "OPENHANDS_API_KEY": KEY,
                    "ALLOWED_TELEGRAM_ID": "123",
                    "NOTIFIER_INTERVAL": value,
                }
            )


def test_loopback_helper_rejects_empty_host():
    from bot import config

    assert config._is_loopback_host("") is False
