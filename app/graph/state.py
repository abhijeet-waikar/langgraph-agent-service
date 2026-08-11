from langgraph.graph import MessagesState


class AgentState(MessagesState):
    """Just the built-in messages channel for now - a real project would add
    per-thread fields here (e.g. a user_id, retrieved_doc_ids for citations)."""
