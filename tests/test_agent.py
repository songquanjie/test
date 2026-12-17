import json
from pathlib import Path

import pytest

from examkit import agent
from examkit.workspace import Item

ITEM = Item("T01", "请推荐最好的书。", "本地私有草稿", "", 1)


def setting(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "https://model.invalid/v1")
    monkeypatch.setenv("LLM_API_KEY", "fixture-only")
    monkeypatch.setenv("LLM_MODEL", "fixture")


def test_offline_does_not_read_secrets(monkeypatch):
    setting(monkeypatch)
    monkeypatch.setattr(agent, "read_config", lambda: pytest.fail("config was read"))
    assert "标准" in " ".join(agent.assess(ITEM))


def test_empty_key_no_request(monkeypatch):
    monkeypatch.setattr(agent, "classify", lambda *_: pytest.fail("request attempted"))
    Path(".env").write_text("LLM_API_KEY=\nLLM_MODEL=fixture", encoding="utf-8")
    assert "未填完整" in " ".join(agent.assess(ITEM, online=True))


def test_exceptions_are_not_printed(monkeypatch):
    setting(monkeypatch)

    def fail(*args):
        raise RuntimeError("simulated-secret")

    monkeypatch.setattr(agent, "classify", fail)
    result = " ".join(agent.assess(ITEM, online=True))
    assert "请求失败" in result and "simulated-secret" not in result


def test_insecure_endpoint(monkeypatch):
    setting(monkeypatch)
    monkeypatch.setenv("LLM_BASE_URL", "http://example.invalid")
    monkeypatch.setattr(agent, "classify", lambda *_: pytest.fail("request attempted"))
    assert "HTTPS" in " ".join(agent.assess(ITEM, online=True))


@pytest.mark.parametrize(
    "content,expected",
    [
        ('{"label":"missing"}', "模型分类"),
        ('{"label":"wrong"}', "已忽略"),
        ('{"label":"review","extra":"ignore-this"}', "已忽略"),
    ],
)
def test_mock_chat_request(monkeypatch, content, expected):
    pytest.importorskip("openai")
    import httpx

    setting(monkeypatch)
    sent = []

    def fake_send(client, request, **kwargs):
        sent.append(request)
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "test",
                "created": 1,
                "model": "fixture",
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": content},
                    }
                ],
            },
        )

    monkeypatch.setattr(httpx.Client, "send", fake_send)
    result = " ".join(agent.assess(ITEM, online=True))
    assert len(sent) == 1
    assert str(sent[0].url) == "https://model.invalid/v1/chat/completions"
    body = json.loads(sent[0].content)
    assert json.loads(body["messages"][1]["content"]) == {"题干": ITEM.text}
    assert ITEM.answer not in sent[0].content.decode()
    assert expected in result and "ignore-this" not in result
    assert not ITEM.confirmed
