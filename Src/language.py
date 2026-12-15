"""Optional language support using a trainer-approved LangChain chat model factory."""
import importlib
import json
import os


FIELDS = ("region", "product", "month", "comparison", "channel", "discount")


def approved_model():
    setting = os.environ.get("SALES_APPROVED_CHAT_FACTORY", "")
    if not setting:
        return None
    module, separator, factory = setting.partition(":")
    if not separator:
        raise ValueError("Use module:factory for SALES_APPROVED_CHAT_FACTORY.")
    return getattr(importlib.import_module(module), factory)()


def interpret(model, text):
    """Accept only literal values present in the user's message. Python validates them again."""
    answer = model.invoke([
        ("system", "Extract only region, product, month, comparison, channel and discount as JSON string values. "
         "Keep literal wording, omit unknown fields and never guess. Use only explicit YYYY-MM dates."),
        ("human", text),
    ])
    extracted = json.loads(answer.content)
    if not isinstance(extracted, dict):
        raise ValueError("Expected a JSON object.")
    return {key: value for key, value in extracted.items()
            if key in FIELDS and isinstance(value, str) and value and value.casefold() in text.casefold()}


def explain(model, result):
    """Let the model select a lead sentence from verified output without generating new claims."""
    approved = [result["message"]]
    approved.extend(result["missing_information"] if result["status"] == "needs_input"
                    else [action["action"] for action in result["advice"]])
    answer = model.invoke([
        ("system", "Choose the clearest supplied sentence to lead a sales review or clarification. "
         "Return only its zero-based index. Never write any new claim."),
        ("human", json.dumps(approved)),
    ])
    index = int(answer.content)
    if not 0 <= index < len(approved):
        raise ValueError("Invalid explanation index.")
    return approved[index]
