"""What both notebooks share: the companies' folders, the document and question shapes, and the OpenRouter model."""

import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.providers.openrouter import OpenRouterProvider

COMPANIES_DIR = Path(__file__).parent / "companies"

# The answering model is the one the support agent demo uses, so its numbers carry over.
ANSWER_MODEL = os.environ.get("ANSWER_MODEL", "deepseek/deepseek-v4.1-flash-1214")
# Writing sample documents and grading answers need a stronger model; both are a few dozen calls per company.
WRITER_MODEL = os.environ.get("WRITER_MODEL", "anthropic/claude-sonnet-5.6")

SAMPLE_LABEL = (
    "> **Sample document.** Written by Fulton Ring in the shape of a document at {company}, to show what an "
    "assistant would do with your real ones. It did not come from {company}; its names and numbers are made up."
)

DocId = Literal["site", "sop", "prices", "log"]
QuestionKind = Literal["site", "lookup", "cross_doc", "rollup", "decline"]
# The support agent demo's grades (evals/GRADING.md in that repo).
GradeLabel = Literal["correct", "declined_ok", "wrong", "made_up", "unanswered"]


class Doc(BaseModel):
    doc_id: DocId
    title: str
    text: str


class Question(BaseModel):
    id: str = Field(pattern=r"^q\d{2}$")
    kind: QuestionKind
    question: str = Field(description="Worded the way a staff member would type it in a team chat.")
    expected: str = Field(description='The short correct answer, or "decline" when the documents do not answer it.')
    sources: list[DocId] = Field(description="Documents that hold the answer. Empty for decline questions.")


def model(model_id: str) -> OpenRouterModel:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise RuntimeError("set OPENROUTER_API_KEY")
    return OpenRouterModel(model_id, provider=OpenRouterProvider(api_key=key))


def company_slugs() -> list[str]:
    slugs = sorted(p.name for p in COMPANIES_DIR.iterdir() if (p / "site.md").exists())
    assert slugs, f"no companies with a site.md under {COMPANIES_DIR}"
    return slugs


def load_docs(slug: str) -> list[Doc]:
    """The public site plus the sample documents written for this company, in a fixed order."""
    folder = COMPANIES_DIR / slug
    docs = [Doc(doc_id="site", title="Public website", text=(folder / "site.md").read_text())]
    for doc_id in ("sop", "prices", "log"):
        path = folder / "samples" / f"{doc_id}.md"
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing: run build.py first")
        text = path.read_text()
        docs.append(
            Doc(
                doc_id=doc_id,
                title=text.splitlines()[0].lstrip("# ").strip(),
                text=text,
            )
        )
    return docs


def docs_block(docs: list[Doc]) -> str:
    return "\n\n".join(f'<doc id="{d.doc_id}" title="{d.title}">\n{d.text.strip()}\n</doc>' for d in docs)
