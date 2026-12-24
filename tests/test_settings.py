import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agent.settings import load_settings

_POSTGRES = {
    "POSTGRES_USER": "jarvis",
    "POSTGRES_PASSWORD": "jarvis",
    "POSTGRES_DB": "jarvis",
}
_LANGFUSE = {
    "LANGFUSE_PUBLIC_KEY": "pk-lf-test",
    "LANGFUSE_SECRET_KEY": "sk-lf-test",
    "LANGFUSE_BASE_URL": "http://127.0.0.1:3000",
    "LANGFUSE_INIT_PROJECT_PUBLIC_KEY": "pk-lf-test",
    "LANGFUSE_INIT_PROJECT_SECRET_KEY": "sk-lf-test",
    "ENCRYPTION_KEY": "0123456789abcdef" * 4,
}
_REQUIRED = {**_POSTGRES, **_LANGFUSE}


class SettingsTests(unittest.TestCase):
    def test_missing_langfuse_values_raise_with_variable_name(self) -> None:
        for name in _LANGFUSE:
            with self.subTest(name=name):
                env = {
                    **_REQUIRED,
                    "GROQ_API_KEY": "gsk_test",
                    "GROQ_MODEL": "openai/gpt-oss-20b",
                }
                env.pop(name)
                with patch("agent.settings.load_dotenv"), patch.dict(
                    os.environ, env, clear=True
                ):
                    with self.assertRaises(RuntimeError) as ctx:
                        load_settings()
                self.assertIn(name, str(ctx.exception))

    def test_encryption_key_requires_64_hex_characters(self) -> None:
        for value in ("a" * 63, "g" * 64):
            with self.subTest(value=value):
                env = {
                    **_REQUIRED,
                    "GROQ_API_KEY": "gsk_test",
                    "GROQ_MODEL": "openai/gpt-oss-20b",
                    "ENCRYPTION_KEY": value,
                }
                with patch("agent.settings.load_dotenv"), patch.dict(
                    os.environ, env, clear=True
                ):
                    with self.assertRaises(RuntimeError) as ctx:
                        load_settings()
                self.assertIn("ENCRYPTION_KEY", str(ctx.exception))
                self.assertIn(value, str(ctx.exception))

    def test_sdk_keys_must_match_headless_init_keys(self) -> None:
        for sdk_name, init_name in (
            ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_INIT_PROJECT_PUBLIC_KEY"),
            ("LANGFUSE_SECRET_KEY", "LANGFUSE_INIT_PROJECT_SECRET_KEY"),
        ):
            with self.subTest(sdk_name=sdk_name):
                env = {
                    **_REQUIRED,
                    "GROQ_API_KEY": "gsk_test",
                    "GROQ_MODEL": "openai/gpt-oss-20b",
                    sdk_name: "different-key",
                }
                with patch("agent.settings.load_dotenv"), patch.dict(
                    os.environ, env, clear=True
                ):
                    with self.assertRaises(RuntimeError) as ctx:
                        load_settings()
                self.assertIn(sdk_name, str(ctx.exception))
                self.assertIn(init_name, str(ctx.exception))

    def test_missing_token_raises(self) -> None:
        env = {**_REQUIRED, "GROQ_API_KEY": "", "GROQ_MODEL": "openai/gpt-oss-20b"}
        with patch("agent.settings.load_dotenv"), patch.dict(os.environ, env, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                load_settings()
        self.assertIn("GROQ_API_KEY", str(ctx.exception))

    def test_missing_model_raises(self) -> None:
        env = {**_REQUIRED, "GROQ_API_KEY": "gsk_test", "GROQ_MODEL": ""}
        with patch("agent.settings.load_dotenv"), patch.dict(os.environ, env, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                load_settings()
        self.assertIn("GROQ_MODEL", str(ctx.exception))

    def test_loads_token_and_model(self) -> None:
        env = {**_REQUIRED, "GROQ_API_KEY": "gsk_test", "GROQ_MODEL": "openai/gpt-oss-20b"}
        with patch("agent.settings.load_dotenv"), patch.dict(os.environ, env, clear=True):
            settings = load_settings()
        self.assertEqual(settings.token, "gsk_test")
        self.assertEqual(settings.model, "openai/gpt-oss-20b")
        self.assertEqual(settings.postgres_user, "jarvis")
        self.assertEqual(settings.postgres_password, "jarvis")
        self.assertEqual(settings.postgres_db, "jarvis")
        self.assertEqual(settings.postgres_host, "127.0.0.1")
        self.assertEqual(settings.postgres_port, 5432)
        self.assertEqual(settings.session_idle_minutes, 10)
        self.assertEqual(settings.api_port, 8080)
        self.assertEqual(settings.conversation_window_seconds, 15)
        self.assertIsNone(settings.database_url)

    def test_missing_postgres_credentials_raise(self) -> None:
        for name in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
            with self.subTest(name=name):
                env = {
                    **_REQUIRED,
                    "GROQ_API_KEY": "gsk_test",
                    "GROQ_MODEL": "openai/gpt-oss-20b",
                    name: "",
                }
                with patch("agent.settings.load_dotenv"), patch.dict(
                    os.environ, env, clear=True
                ):
                    with self.assertRaises(RuntimeError) as ctx:
                        load_settings()
                self.assertIn(name, str(ctx.exception))

    def test_invalid_postgres_port_and_idle_minutes_raise(self) -> None:
        cases = (
            ("POSTGRES_PORT", "abc"),
            ("POSTGRES_PORT", "0"),
            ("POSTGRES_PORT", "-1"),
            ("SESSION_IDLE_MINUTES", "abc"),
            ("SESSION_IDLE_MINUTES", "0"),
            ("SESSION_IDLE_MINUTES", "-1"),
            ("CONVERSATION_WINDOW_SECONDS", "abc"),
            ("CONVERSATION_WINDOW_SECONDS", "0"),
            ("CONVERSATION_WINDOW_SECONDS", "-1"),
        )
        for name, value in cases:
            with self.subTest(name=name, value=value):
                env = {
                    **_REQUIRED,
                    "GROQ_API_KEY": "gsk_test",
                    "GROQ_MODEL": "openai/gpt-oss-20b",
                    name: value,
                }
                with patch("agent.settings.load_dotenv"), patch.dict(
                    os.environ, env, clear=True
                ):
                    with self.assertRaises(RuntimeError) as ctx:
                        load_settings()
                message = str(ctx.exception)
                self.assertIn(name, message)
                self.assertIn(value, message)

    def test_conversation_window_seconds_defaults_to_15_when_absent(self) -> None:
        env = {
            **_REQUIRED,
            "GROQ_API_KEY": "gsk_test",
            "GROQ_MODEL": "openai/gpt-oss-20b",
        }
        with patch("agent.settings.load_dotenv"), patch.dict(
            os.environ, env, clear=True
        ):
            settings = load_settings()
        self.assertEqual(settings.conversation_window_seconds, 15)

    def test_conversation_window_seconds_custom_positive(self) -> None:
        env = {
            **_REQUIRED,
            "GROQ_API_KEY": "gsk_test",
            "GROQ_MODEL": "openai/gpt-oss-20b",
            "CONVERSATION_WINDOW_SECONDS": "20",
        }
        with patch("agent.settings.load_dotenv"), patch.dict(
            os.environ, env, clear=True
        ):
            settings = load_settings()
        self.assertEqual(settings.conversation_window_seconds, 20)

    def test_api_port_defaults_to_8080_when_absent(self) -> None:
        env = {
            **_REQUIRED,
            "GROQ_API_KEY": "gsk_test",
            "GROQ_MODEL": "openai/gpt-oss-20b",
        }
        with patch("agent.settings.load_dotenv"), patch.dict(
            os.environ, env, clear=True
        ):
            settings = load_settings()
        self.assertEqual(settings.api_port, 8080)

    def test_invalid_api_port_raises_with_name_and_value(self) -> None:
        for value in ("abc", "0"):
            with self.subTest(value=value):
                env = {
                    **_REQUIRED,
                    "GROQ_API_KEY": "gsk_test",
                    "GROQ_MODEL": "openai/gpt-oss-20b",
                    "API_PORT": value,
                }
                with patch("agent.settings.load_dotenv"), patch.dict(
                    os.environ, env, clear=True
                ):
                    with self.assertRaises(RuntimeError) as ctx:
                        load_settings()
                message = str(ctx.exception)
                self.assertIn("API_PORT", message)
                self.assertIn(value, message)

    def test_database_url_does_not_waive_postgres_credentials(self) -> None:
        env = {
            "GROQ_API_KEY": "gsk_test",
            "GROQ_MODEL": "openai/gpt-oss-20b",
            "POSTGRES_USER": "jarvis",
            "POSTGRES_PASSWORD": "",
            "POSTGRES_DB": "jarvis",
            "DATABASE_URL": "postgresql+psycopg://other:secret@external:5433/otherdb",
        }
        with patch("agent.settings.load_dotenv"), patch.dict(os.environ, env, clear=True):
            with self.assertRaises(RuntimeError) as ctx:
                load_settings()
        self.assertIn("POSTGRES_PASSWORD", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
