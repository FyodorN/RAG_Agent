from app.agent.state import AgentState
from app.rag.intent import IntentDetector

detector = IntentDetector()


def detect_intent_and_slots(state: AgentState) -> AgentState:
    result = detector.detect(
        message=state["message"],
        session=state.get("session"),
    )

    state["intent_topic"] = result.intent_topic
    state["retrieval_topic"] = result.retrieval_topic
    state["country"] = result.country
    state["requires_country"] = result.requires_country

    return state