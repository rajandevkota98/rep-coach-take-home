"""Langfuse tracing: records what each agent saw and answered. Does nothing without Langfuse keys."""

from contextlib import contextmanager

from rep_coach.constant import LANGFUSE_ON as ON


def openai_class():
    """Langfuse's drop-in OpenAI client logs every API call (prompt, answer, tokens, time)."""
    if ON:
        from langfuse.openai import OpenAI
    else:
        from openai import OpenAI
    return OpenAI


def callbacks():
    """Langfuse's LangChain handler logs every agent step (prompt, tool calls, tokens, time)."""
    if not ON:
        return []
    from langfuse.langchain import CallbackHandler

    return [CallbackHandler()]


@contextmanager
def trace(name, session, user=None, input=None):
    """Group the API calls inside into one trace, e.g. '<seller name>, week 2'."""
    if not ON:
        yield None
        return
    from langfuse import get_client, propagate_attributes

    with get_client().start_as_current_observation(name=name, input=input) as span:
        with propagate_attributes(trace_name=name, session_id=session, user_id=user):
            yield span


def flush():
    """Send any traces still waiting. Does nothing when Langfuse is off."""
    if ON:
        from langfuse import get_client

        get_client().flush()
