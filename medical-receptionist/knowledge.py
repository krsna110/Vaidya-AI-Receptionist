"""Clinic guide retrieval and staff-managed public reference material."""

import io
import math
import re
from collections import Counter
from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pypdf import PdfReader
from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.orm import Session
import semantic_search
import auth
from database import Base, get_db

router = APIRouter()


class Guide(Base):
    __tablename__ = "clinic_guides"
    id = Column(Integer, primary_key=True)
    title = Column(String, unique=True, nullable=False)
    content = Column(Text, nullable=False)


TOPICS = {
    "hours": [
        "hours",
        "timings",
        "timing",
        "open",
        "closed",
        "खुल",
        "समय",
        "खुलता",
        "khulta",
        "khule",
        "band",
    ],
    "fees": [
        "fees",
        "fee",
        "price",
        "cost",
        "services",
        "charge",
        "paisa",
        "kitna",
        "कीमत",
        "फीस",
        "शुल्क",
    ],
    "doctor": ["doctors", "doctor", "डॉक्टर", "चिकित्सक", "specialist"],
    "address": ["address", "location", "where", "pata", "kahan", "पता", "कहाँ", "स्थान"],
    "parking": ["parking", "पार्किंग", "gaadi"],
    "insurance": ["insurance", "bima", "बीमा"],
}
STOP = set(
    "the is are what your our me tell do you for at of and a can i clinic my about ki hai ka kya ke kaise mujhe please".split()
)


def terms(value):
    result = re.findall(r"[^\W_]+|[\u0900-\u097f]+", value.lower(), re.UNICODE)
    result += [
        topic
        for topic, words in TOPICS.items()
        if any(w in value.lower() for w in words)
    ]
    return {item for item in result if item not in STOP and len(item) > 1}


def answer_question(db, query, info):
    docs = [
        (info["faqs"][0]["answer"], "Clinic hours", "hours clinic timings opening"),
        (info["address"], "Clinic directory", "address location"),
        (
            " · ".join(
                d["name"] + " — " + d["specialty"] + " (" + d["clinic"] + ")"
                for d in info["doctors"]
            ),
            "Care team",
            "doctor specialist",
        ),
        (
            " · ".join(d["name"] + " " + d["price_range"] for d in info["services"]),
            "Service tariff",
            "fees services price cost",
        ),
    ]
    for guide in db.query(Guide).all():
        for chunk in chunks(guide.content):
            docs.append((chunk, guide.title, guide.title))
    query_terms = terms(query)
    indexed = [terms(chunk + " " + title + " " + tags) for chunk, title, tags in docs]
    counts = Counter(term for vocab in indexed for term in vocab)
    scores = [
        sum(
            math.log(1 + (len(docs) + 1) / (counts[t] + 1)) for t in query_terms & vocab
        )
        / (1 + 0.025 * math.sqrt(len(vocab)))
        for vocab in indexed
    ]
    if semantic_search.runtime():
        similarities = semantic_search.similarity_scores(
            db, query, [title + " " + chunk for chunk, title, _ in docs]
        )
        if max(scores) == 0 and max(similarities) < 0.52:
            return None
        scores = [
            score + 1.4 * max(0, similarity)
            for score, similarity in zip(scores, similarities)
        ]
    best = max(range(len(docs)), key=scores.__getitem__)
    if scores[best] <= 0 or not query_terms:
        return None
    answer, source, _ = docs[best]
    return {"intent": "FAQ", "response": answer, "source": source, "confidence": 1.0}


def chunks(text):
    for para in re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z])", text):
        for start in range(0, len(para), 700):
            part = para[start : start + 700].strip()
            if part:
                yield part


@router.get("/knowledge")
def guides(db: Session = Depends(get_db), user=Depends(auth.get_current_user)):
    return [
        {"id": g.id, "title": g.title} for g in db.query(Guide).order_by(Guide.title)
    ]


@router.post("/knowledge", status_code=201)
async def add_guide(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user=Depends(auth.admin),
):
    name = Path(file.filename or "guide").name[:120]
    raw = await file.read(2_000_001)
    if len(raw) > 2_000_000:
        raise HTTPException(413, "Use a file under 2 MB")
    try:
        if name.lower().endswith(".pdf"):
            reader = PdfReader(io.BytesIO(raw))
            if len(reader.pages) > 60:
                raise HTTPException(422, "Use a document with at most 60 pages")
            content = "\n\n".join(page.extract_text() or "" for page in reader.pages)
        elif name.lower().endswith((".txt", ".md")):
            content = raw.decode("utf-8-sig")
        else:
            raise HTTPException(415, "Upload a text PDF, TXT or Markdown file")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "The document could not be read")
    if not content.strip() or len(content) > 200000:
        raise HTTPException(422, "Use a text document with 1–200,000 characters")
    item = db.query(Guide).filter_by(title=name).first() or Guide(title=name)
    item.content = content
    db.add(item)
    db.commit()
    return {"id": item.id, "title": item.title}


@router.delete("/knowledge/{guide_id}")
def delete_guide(
    guide_id: int, db: Session = Depends(get_db), user=Depends(auth.admin)
):
    item = db.get(Guide, guide_id)
    if item is None:
        raise HTTPException(404, "Guide not found")
    db.delete(item)
    db.commit()
    return {"deleted": guide_id}
