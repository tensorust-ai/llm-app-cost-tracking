import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("chat", pathlib.Path(__file__).parent.parent / "api" / "chat.py")
chat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chat)

CFG = {"provider": "openai", "model": "gpt-4o-mini", "base_url": "http://unused", "max_output_tokens": 100,
       "daily_cap_usd": 1.0, "llm_key": "", "budget_key": ""}


def test_dry_run_prices_the_call():
    status, out = chat.handle({"prompt": "hello world"}, CFG)
    assert status == 200 and out["dry_run"] is True
    assert 0 < out["estimate_usd"] < 0.001
    assert out["price_checked"] and out["price_per_1m"]["output"] > 0


def test_unpriced_model_is_refused():
    status, out = chat.handle({"prompt": "x"}, {**CFG, "model": "no-such-model-xyz"})
    assert status == 400 and "no published price" in out["error"]


def test_local_cap_refuses_over_budget():
    chat._local.update(day="", spent=0.0)
    assert chat.local_admit(0.5, 1.0, "2026-01-01")
    chat.local_book(0.9)
    assert not chat.local_admit(0.2, 1.0, "2026-01-01")
    assert chat.local_admit(0.2, 1.0, "2026-01-02")  # resets each UTC day


def test_cap_reached_returns_402_with_upgrade():
    chat._local.update(day="", spent=0.0)
    status, out = chat.handle({"prompt": "x" * 4000}, {**CFG, "daily_cap_usd": 0.0000001})
    assert status == 402 and "shared_caps" in out


def test_empty_prompt():
    assert chat.handle({}, CFG)[0] == 400
