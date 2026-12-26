"""Calls the AI on OpenRouter, through the OpenAI SDK and LangChain."""

from langchain.agents import create_agent
from langchain.agents.structured_output import StructuredOutputError, ToolStrategy
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from openai import OpenAI, OpenAIError
from pydantic import ValidationError

from rep_coach.constant import (
    AGENT_MAX_STEPS,
    ANSWER_TRIES,
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_MAX_RETRIES,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_TIMEOUT_SECONDS,
)
from rep_coach.helpers.errors import AiError
from rep_coach.helpers.logs import log
from rep_coach.llms.tracing import callbacks, generation
from rep_coach.llms.usage import count_usage


def ask_json(system, user, model):
    """Like ask_once, but asks again when the answer is not usable."""
    for _ in range(ANSWER_TRIES - 1):
        try:
            return ask_once(system, user, model)
        except AiError as err:
            log.warning("asking the AI again: %s", err)
    return ask_once(system, user, model)


def ask_once(system, user, model):
    """Ask the model once and get a checked answer.

    Args:
        system: The prompt.
        user: The message with the data.
        model: The Pydantic class the answer must fit.

    Returns:
        An object of that class. Raises AiError when the call fails or the answer does not fit.
    """
    schema = {"name": model.__name__, "strict": True, "schema": model.model_json_schema()}
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    client = OpenAI(
        api_key=LLM_API_KEY,
        base_url=LLM_BASE_URL,
        timeout=LLM_TIMEOUT_SECONDS,
        max_retries=LLM_MAX_RETRIES,
    )
    try:
        with generation(model.__name__, LLM_MODEL, messages) as record:
            resp = client.chat.completions.create(
                model=LLM_MODEL,
                max_tokens=LLM_MAX_TOKENS,
                messages=messages,
                response_format={"type": "json_schema", "json_schema": schema},
            )
            if not resp.choices:  # OpenRouter reports some errors inside a normal reply
                raise AiError("the reply holds no answer")
            tokens_in, tokens_out = resp.usage.prompt_tokens, resp.usage.completion_tokens
            if record:
                record.update(
                    output=resp.choices[0].message.content,
                    usage_details={"input": tokens_in, "output": tokens_out},
                )
    except OpenAIError as err:
        raise AiError(f"API call failed: {type(err).__name__}") from err
    count_usage(tokens_in, tokens_out)
    choice = resp.choices[0]
    if choice.finish_reason == "length":
        raise AiError("answer cut short")
    try:
        return model.model_validate_json(choice.message.content)
    except ValidationError as err:
        raise AiError(f"answer did not fit {model.__name__}") from err


def chat_model(model):
    """The chat model with this name, on OpenRouter. A fake model from a test is returned as it is."""
    if not isinstance(model, str):
        return model
    from langchain_openai import ChatOpenAI

    class AutoToolChoice(ChatOpenAI):
        """This model refuses a forced tool choice, so the model always picks its own tool."""

        def bind_tools(self, tools, *, tool_choice=None, **kwargs):
            return super().bind_tools(tools, **kwargs)

    return AutoToolChoice(
        model=model,
        api_key=LLM_API_KEY,
        base_url=LLM_BASE_URL,
        timeout=LLM_TIMEOUT_SECONDS,
        max_tokens=LLM_MAX_TOKENS,
        max_retries=LLM_MAX_RETRIES,
        use_responses_api=False,
    )


def step_trace(step, messages, start=0):
    """One agent step, for the saved trace.

    Args:
        step: Its name, such as "planner: plan".
        messages: The agent's whole conversation.
        start: Where this step began: the position of the message that asked for it.

    Returns:
        {"step", "input", "tools", "output"}. Each tool call has its own input and output. The last call
        is the agent's answer.
    """
    results = {
        message.tool_call_id: message.content for message in messages if isinstance(message, ToolMessage)
    }
    calls = [
        call for message in messages[start:] if isinstance(message, AIMessage) for call in message.tool_calls
    ]
    tools = [
        {"tool": call["name"], "input": call["args"], "output": results.get(call["id"])} for call in calls
    ]
    asked = messages[start]
    question = asked[1] if isinstance(asked, tuple) else asked.content
    return {"step": step, "input": question, "tools": tools[:-1], "output": calls[-1]["args"]}


def run_agent(model, tools, prompt, messages, answer_model):
    """Run one agent until it answers. LangChain runs the tool loop and retries badly shaped answers.

    Args:
        model: The chat model.
        tools: The tools the agent may call.
        prompt: The system prompt.
        messages: The conversation so far. The last one is what the agent must answer.
        answer_model: The Pydantic class the answer must fit.

    Returns:
        (answer, messages): the answer as a dict, not checked yet, and the longer conversation.
        Raises AiError when the agent fails.
    """
    agent = create_agent(
        model, tools, system_prompt=prompt, response_format=ToolStrategy(answer_model, handle_errors=True)
    )
    config = {
        "run_name": answer_model.__name__,  # the step's name in Langfuse
        "recursion_limit": 2 * AGENT_MAX_STEPS + 1,
        "callbacks": callbacks(),
    }
    try:
        result = agent.invoke({"messages": messages}, config)
    except (OpenAIError, GraphRecursionError, StructuredOutputError, ValueError) as err:
        # LangChain raises ValueError when OpenRouter reports an error inside a normal reply.
        raise AiError(f"agent failed: {type(err).__name__}") from err
    for reply in result["messages"][len(messages) :]:
        if isinstance(reply, AIMessage) and reply.usage_metadata:
            count_usage(reply.usage_metadata["input_tokens"], reply.usage_metadata["output_tokens"])
    answer = result.get("structured_response")
    if answer is None:
        raise AiError("agent ended without an answer")
    return answer.model_dump(), result["messages"]
