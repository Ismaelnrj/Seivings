"""Claude engine tests. They use a fake API client, so they cost nothing and
need no key. Set SEIVINGS_LIVE=1 with ANTHROPIC_API_KEY to also run one real
call."""

import base64
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from seivings import convert, convert_image, core, ocr, transform

FIXTURES = Path(__file__).parent / "fixtures"

SETTINGS_OUTLINE = '''card "Notification settings"
  "Choose how and when we contact you."
  toggle "Email alerts" [on]: "Get an email when a build fails."
  toggle "Weekly digest" [off]: "A summary of activity every Monday at 9:00."
  toggle "Mentions" [on]: "Notify me when someone mentions @me in a comment."
  toggle "Marketing" [off]: "Product news and offers. You can unsubscribe at any time."
  button "Save changes" (dark)'''


class FakeMessages:
    def __init__(self, reply=None, stop_reason="end_turn", error=None, usage=(1300, 300)):
        self.reply, self.stop_reason, self.error, self.usage = reply, stop_reason, error, usage
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        content = [] if self.reply is None else [SimpleNamespace(type="text", text=json.dumps(self.reply))]
        return SimpleNamespace(
            content=content, stop_reason=self.stop_reason, model=kwargs["model"],
            stop_details=SimpleNamespace(category="general_harms") if self.stop_reason == "refusal" else None,
            usage=SimpleNamespace(input_tokens=self.usage[0], output_tokens=self.usage[1]),
        )


def fake_client(**kw):
    messages = FakeMessages(**kw)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def reply(content, kind="ui", lost="", language=""):
    return {"kind": kind, "language": language, "content": content, "lost": lost}


needs_local_ocr = pytest.mark.skipif(not ocr.available(), reason="no local OCR engine")


def test_request_shape():
    client, messages = fake_client(reply=reply(SETTINGS_OUTLINE))
    convert(FIXTURES / "settings.png", engine="claude", client=client)
    call = messages.calls[0]
    assert call["model"] == "claude-sonnet-5-5"
    assert call["betas"] == [transform.FALLBACK_BETA] and call["fallbacks"] == "default"
    assert call["output_config"]["effort"] == "low"
    assert call["output_config"]["format"]["type"] == "json_schema"
    assert call["system"] == transform.SYSTEM
    image = call["messages"][0]["content"][0]
    assert image["type"] == "image" and image["source"]["media_type"] == "image/png"
    decoded = Image.open(io.BytesIO(base64.b64decode(image["source"]["data"])))
    assert decoded.size == (1280, 720)  # already within the tier, sent as is


@needs_local_ocr
def test_transform_keeps_visual_state_and_verifies():
    client, _ = fake_client(reply=reply(SETTINGS_OUTLINE))
    res = convert(FIXTURES / "settings.png", engine="claude", client=client)
    assert "[on]" in res.text and "[off]" in res.text  # the toggles OCR alone cannot see
    assert res.content_kind == "ui" and res.engine == "claude-sonnet-5-5"
    assert res.verified == 1.0
    assert res.verdict == "use_text"
    assert res.transform_cost_usd == pytest.approx((1300 * 2 + 300 * 10) / 1e6)
    assert "engine claude-sonnet-5-5 $0.0056" in res.summary()


@needs_local_ocr
def test_invented_text_is_flagged():
    invented = SETTINGS_OUTLINE + '\n  button "Delete my account" (red)\n  link "Upgrade to Pro"'
    client, _ = fake_client(reply=reply(invented))
    res = convert(FIXTURES / "settings.png", engine="claude", client=client)
    assert res.verdict == "review"
    assert any("Delete my account" in note for note in res.notes)


@needs_local_ocr
def test_refusal_falls_back_to_local_ocr():
    client, _ = fake_client(reply=None, stop_reason="refusal")
    res = convert(FIXTURES / "settings.png", engine="claude", client=client)
    assert not res.engine.startswith("claude")
    assert "Notification settings" in res.text
    assert any("Claude transform failed" in note for note in res.notes)


@needs_local_ocr
def test_network_error_falls_back_to_local_ocr():
    import anthropic
    import httpx2

    error = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com"))
    client, _ = fake_client(error=error)
    res = convert(FIXTURES / "chat.png", engine="claude", client=client)
    assert "My deploy fails" in res.text
    assert any("could not reach the Claude API" in note for note in res.notes)


def test_claude_engine_is_opt_in(monkeypatch):
    monkeypatch.delenv("SEIVINGS_ENGINE", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert core.resolve_engine("auto") == "local"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    # Experimental engine: a key alone never opts anyone in.
    assert core.resolve_engine("auto") == "local"
    assert core.resolve_engine("claude") == "claude"
    monkeypatch.setenv("SEIVINGS_ENGINE", "claude")
    assert core.resolve_engine() == "claude"


def test_large_images_are_shrunk_to_what_the_model_reads():
    data, media = transform.encode_image(Image.new("RGB", (3840, 2160), "white"), "claude-sonnet-5-5")
    assert Image.open(io.BytesIO(base64.b64decode(data))).size == (2576, 1449)
    data, _ = transform.encode_image(Image.new("RGB", (3840, 2160), "white"), "claude-haiku-4-5")
    assert Image.open(io.BytesIO(base64.b64decode(data))).size == (1456, 819)


def test_chart_claims_and_costs():
    chart = transform.Transform(
        kind="chart", language="python", lost="", model="claude-haiku-5-5",
        input_tokens=1000, output_tokens=200,
        content="days = list(range(1, 31))\nrevenue = [1, 2]  # estimated\nplt.title('Daily revenue')",
    )
    assert core._claims(chart) == ["Daily revenue"]
    assert chart.cost_usd == pytest.approx((1000 * 0.10 + 200 * 0.50) / 1e6)
    unknown = transform.Transform("other", "", "x", "", "some-future-model", 1, 1)
    assert unknown.cost_usd is None


@pytest.mark.skipif(not (os.environ.get("SEIVINGS_LIVE") and transform.has_credentials()),
                    reason="live API test: set SEIVINGS_LIVE=1 and ANTHROPIC_API_KEY")
def test_live_settings_transform():
    res = convert(FIXTURES / "settings.png", engine="claude")
    assert res.engine.startswith("claude")
    assert "Email alerts" in res.text
    assert res.text_tokens < res.original_tokens


def _t(content, kind="ui"):
    return transform.Transform(kind=kind, language="", content=content, lost="", model="x",
                               input_tokens=1, output_tokens=1)


@needs_local_ocr
def test_text_in_an_unreadable_script_is_never_passed_as_verified():
    # Regression: the fact check only read A to Z, so a transform in Russian
    # had nothing to check and could come out as use_text, confirmed by nothing.
    russian = 'card "Настройки уведомлений"\n  toggle "Оповещения по почте" [on]\n  button "Сохранить"'
    client, _ = fake_client(reply=reply(russian))
    res = convert(FIXTURES / "settings.png", engine="claude", client=client)
    assert res.verdict == "review"
    assert any("Cyrillic" in note and "could not be checked" in note for note in res.notes)


def test_fact_check_reads_every_alphabet():
    check = core.verify(_t('label "Configuración"\nlabel "Señor Muñoz"'), ["Configuración", "Señor", "Muñoz"])
    assert check.verified == 1.0
    assert core.verify(_t('button "設定を保存"'), ["設定を保存"], core.RAPIDOCR_SCRIPTS).verified == 1.0
    assert core.verify(_t('button "設定を保存"'), ["別の文字"], core.RAPIDOCR_SCRIPTS).missing == ["設定を保存"]
    # Invented Latin text is never excused as "unreadable".
    check = core.verify(_t('button "Delete account"'), [])
    assert check.missing == ["Delete account"] and not check.unreadable
