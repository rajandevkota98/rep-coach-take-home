"""What happens when the AI service answers with an error."""

from types import SimpleNamespace

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel

from rep_coach.agents.responses import Order, Plan
from rep_coach.helpers.errors import AiError
from rep_coach.llms import client


def test_an_error_inside_a_normal_reply_is_an_ai_error(monkeypatch):
    empty = SimpleNamespace(choices=None, usage=None)
    completions = SimpleNamespace(create=lambda **details: empty)
    fake = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    monkeypatch.setattr(client, "openai_class", lambda: lambda **details: fake)
    with pytest.raises(AiError):
        client.ask_json("system", "user", Order)


def test_an_agent_that_gets_such_a_reply_fails_as_an_ai_error():
    class ErrorReply(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, *args, **kwargs):
            raise ValueError({"code": 502, "message": "Provider returned error"})

    with pytest.raises(AiError):
        client.run_agent(ErrorReply(messages=iter([])), [], "prompt", [("user", "hi")], Plan)


def test_an_unusable_answer_is_asked_for_again(monkeypatch):
    answers = [AiError("cut short"), "good"]

    def ask_once(*args):
        answer = answers.pop(0)
        if isinstance(answer, AiError):
            raise answer
        return answer

    monkeypatch.setattr(client, "ask_once", ask_once)
    assert client.ask_json("system", "user", Order) == "good"
