"""Orchestrate retrieval and strictly validate model-generated citations."""
from dataclasses import dataclass

from ai.prompts import SYSTEM_PROMPT, build_payload
from ai.retrieval import Evidence


@dataclass(frozen=True)
class Claim:
    text: str
    citations: tuple[str, ...]


@dataclass(frozen=True)
class ResearchAnswer:
    claims: tuple[Claim, ...]
    sources: tuple[Evidence, ...]
    insufficient_evidence: bool
    message: str = ""


class InvalidAnswer(RuntimeError):
    pass


def validate_answer(raw, evidence):
    allowed = {item.id: item for item in evidence}
    if not isinstance(raw, dict) or set(raw) != {"claims", "insufficient_evidence"}:
        raise InvalidAnswer("Unexpected model output.")
    insufficient = raw["insufficient_evidence"]
    claims = raw["claims"]
    if type(insufficient) is not bool or not isinstance(claims, list) or len(claims) > 6:
        raise InvalidAnswer("Invalid model result.")
    if insufficient:
        if claims:
            raise InvalidAnswer("Contradictory model result.")
        return ResearchAnswer((), (), True, "Insufficient supporting evidence.")
    if not claims:
        raise InvalidAnswer("No cited claims.")
    validated = []
    used = {}
    for claim in claims:
        if not isinstance(claim, dict) or set(claim) != {"text", "citations"}:
            raise InvalidAnswer("Invalid claim.")
        text, ids = claim["text"], claim["citations"]
        if not isinstance(text, str) or not text.strip() or len(text) > 1800:
            raise InvalidAnswer("Invalid claim text.")
        if not isinstance(ids, list) or not ids or len(ids) > 12:
            raise InvalidAnswer("Claim is missing valid citations.")
        if not all(isinstance(item, str) and item in allowed for item in ids):
            raise InvalidAnswer("Unrecognized citation ID.")
        unique = tuple(dict.fromkeys(ids))
        validated.append(Claim(text.strip(), unique))
        for item in unique:
            used[item] = allowed[item]
    return ResearchAnswer(tuple(validated), tuple(used.values()), False)


class ObserverAssistant:
    def __init__(self, provider, retriever, top_k=8):
        self.provider = provider
        self.retriever = retriever
        self.top_k = top_k

    def ask(self, question):
        question = question.strip()
        if not question or len(question) > 1000:
            raise ValueError("Question must be 1–1000 characters.")
        evidence = self.retriever.search(question, limit=self.top_k)
        # Keep the prompt small enough for local models; include full evidence items.
        selected = []
        budget = 11000
        for item in evidence:
            size = len(build_payload("", [item]))
            if size > budget:
                continue
            budget -= size
            selected.append(item)
        if not selected:
            return ResearchAnswer((), (), True, "No sufficiently relevant records were found.")
        raw = self.provider.generate(SYSTEM_PROMPT, build_payload(question, selected))
        return validate_answer(raw, selected)
