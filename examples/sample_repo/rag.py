"""Tiny sample repo bundled as demo input for relate-code-memory.

Written for the hackathon demo so a clean clone is self-contained;
it is input data for the importer, not part of the tool itself.
"""

from fake_embed import embed


def load_corpus(path):
    """Load documents from a corpus file."""
    with open(path, encoding="utf-8") as fh:
        return [line.strip() for line in fh if line.strip()]


def chunk_text(text):
    """Split a document into overlapping chunks."""
    words = text.split()
    return [" ".join(words[i:i + 40]) for i in range(0, len(words), 30)]


def retrieve_chunks(question, chunks):
    """Retrieve the chunks most relevant to a question."""
    question_vector = embed(question)
    scored = [(sum(a * b for a, b in zip(question_vector, embed(c))), c)
              for c in chunks]
    return [c for _, c in sorted(scored, reverse=True)[:3]]


def format_answer(question, chunks):
    """Format retrieved chunks as a cited answer."""
    if not chunks:
        return "I don't know."
    return f"Answer to {question!r}: " + " ".join(chunks)


def answer(question, chunks):
    """Answer a question from retrieved chunks."""
    return format_answer(question, retrieve_chunks(question, chunks))
