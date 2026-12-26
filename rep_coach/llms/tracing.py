"""Langfuse tracing: records what each agent saw and answered. Does nothing without Langfuse keys."""

from contextlib import contextmanager

from rep_coach.constant import LANGFUSE_ON as ON


def callbacks():
    """Langfuse's LangChain handler logs every agent step (prompt, tool calls, tokens, time)."""
    if not ON:
        return []
    from langfuse.langchain import CallbackHandler

    return [CallbackHandler()]


@contextmanager
def generation(name, model, messages):
    """Record one API call made without LangChain. Yields the record, or None when Langfuse is off.

    Langfuse's own OpenAI client also records LangChain's calls, so those would count twice.
    """
    if not ON:
        yield None
        return
    from langfuse import get_client

    with get_client().start_as_current_observation(
        name=name, as_type="generation", model=model, input=messages
    ) as record:
        yield record


@contextmanager
def trace(name, week_data, user=None, input=None):
    """Group the API calls inside into one trace, e.g. '<seller name>, week 2'.

    Each week of each run is one session.
    """
    if not ON:
        yield None
        return
    from langfuse import get_client, propagate_attributes

    session = f"{week_data['data_folder'].parents[1].name} week-{week_data['week']}"
    with get_client().start_as_current_observation(name=name, input=input) as span:
        with propagate_attributes(trace_name=name, session_id=session, user_id=user):
            yield span


def flush():
    """Send any traces still waiting. Does nothing when Langfuse is off."""
    if ON:
        from langfuse import get_client

        get_client().flush()
