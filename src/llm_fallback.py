"""Optional: ask Claude about messages flagged "review". Used only by: python run.py --llm-fallback

Needs `pip install anthropic` and a sign-in (`ant auth login`, or ANTHROPIC_API_KEY in .env).
The prompt is prompts/classify_prompt.md. Any problem keeps the program's own best guess.
"""
from dotenv import load_dotenv

from normalize import ROOT
from rules import ALLOWED_INTENTS

MODEL = "claude-haiku-5-5"
PROMPT = ROOT / "prompts" / "classify_prompt.md"


def make_client():
    import anthropic  # imported here so the normal run never needs it

    return anthropic.Anthropic()


def ask(client, system: str, message: str) -> str:
    response = client.messages.create(
        model=MODEL, max_tokens=256, thinking={"type": "disabled"},
        system=system, messages=[{"role": "user", "content": message}],
    )
    if response.stop_reason == "refusal":
        return ""
    return "".join(block.text for block in response.content if block.type == "text").strip()


def relabel(messages: dict[str, str]) -> dict[str, str]:
    """{message_id: message} -> {message_id: intent}, only where Claude gave one of the 8."""
    if not messages:
        print("LLM fallback: no new message needed it")
        return {}
    answers = {}
    try:
        load_dotenv(ROOT / ".env")
        client = make_client()
        system = PROMPT.read_text(encoding="utf-8")
        for message_id, message in messages.items():
            intent = ask(client, system, message)
            if intent in ALLOWED_INTENTS:
                answers[message_id] = intent
    except ImportError:
        print("LLM fallback: skipped, run `pip install anthropic` first. Keeping the best guess.")
    except Exception as error:  # no key, no internet, no credit: the run must still finish
        print(f"LLM fallback: stopped ({type(error).__name__}); check your sign-in and internet. "
              "Keeping the best guess for the rest.")
    print(f"LLM fallback: {len(answers)} of {len(messages)} review messages labelled by Claude")
    return answers
