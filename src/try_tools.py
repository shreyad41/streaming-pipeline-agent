"""Ask the model one question and show which tool it wants to use."""
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

from src import config
from src.agent_tools import ALL_TOOLS


def main() -> None:
    load_dotenv(config.PROJECT_ROOT / ".env")
    model = ChatOpenAI(model=config.MODEL_NAME, use_responses_api=True)
    model_with_tools = model.bind_tools(ALL_TOOLS)

    question = "Did the data for 2026-12-12 stop partway through the day?"
    response = model_with_tools.invoke(question)

    print("Text answer:", response.text or "(none)")
    for call in response.tool_calls:
        print("Wants to call:", call["name"], call["args"])


if __name__ == "__main__":
    main()
