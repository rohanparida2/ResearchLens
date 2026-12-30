import json
import logging
import re
from typing import Optional
from openai import APIConnectionError, APIStatusError, OpenAI
from app.core.config import settings

logger = logging.getLogger(__name__)

_client: Optional[OpenAI] = None
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def get_client(refresh: bool = False) -> OpenAI:
    global _client
    if refresh:
        settings.reload_ai_settings()
        _client = None

    if _client is None:
        if settings.AI_PROVIDER == "gemini":
            if not settings.GEMINI_API_KEY:
                raise RuntimeError(
                    "Set GEMINI_API_KEY in .env to enable Gemini AI analysis. "
                    "Create a key in Google AI Studio."
                )
            _client = OpenAI(
                api_key=settings.GEMINI_API_KEY,
                base_url=GEMINI_BASE_URL,
            )
        elif settings.AI_PROVIDER == "openai":
            if not settings.OPENAI_API_KEY:
                raise RuntimeError("Set OPENAI_API_KEY in .env to enable OpenAI analysis.")
            _client = OpenAI(api_key=settings.OPENAI_API_KEY)
        else:
            raise RuntimeError("AI_PROVIDER must be either 'gemini' or 'openai'.")
    return _client


def _chat(messages: list, temperature: float = 0.2, max_tokens: int = 2000) -> str:
    """Call the configured OpenAI-compatible chat completion API."""
    try:
        model = (
            settings.GEMINI_MODEL
            if settings.AI_PROVIDER == "gemini"
            else settings.OPENAI_MODEL
        )
        response = get_client().chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content.strip()
    except APIStatusError as e:
        body = e.body if isinstance(e.body, dict) else {}
        nested_error = body.get("error")
        provider_error = nested_error if isinstance(nested_error, dict) else body
        error_code = provider_error.get("code")
        error_type = provider_error.get("type")
        provider_message = provider_error.get("message")
        provider = "Gemini" if settings.AI_PROVIDER == "gemini" else "OpenAI"

        if settings.AI_PROVIDER == "gemini" and e.status_code == 429:
            message = (
                "The Gemini API quota or rate limit was reached. Check Google AI Studio "
                "for the model's free-tier limits, then retry later."
            )
        elif e.status_code == 429 and (
            error_code in {"insufficient_quota", "credit_balance_exhausted"}
            or error_type == "insufficient_quota"
        ):
            message = f"The {provider} API account has no remaining credits. Check its billing settings."
        elif e.status_code == 429:
            message = f"The {provider} API rate limit was reached. Check usage limits and retry shortly."
        elif e.status_code in {401, 403}:
            key_name = "GEMINI_API_KEY" if settings.AI_PROVIDER == "gemini" else "OPENAI_API_KEY"
            message = f"The {provider} API rejected the configured credentials. Check {key_name} and account access."
        else:
            message = f"The {provider} API request failed with HTTP {e.status_code}."

        if (
            e.status_code != 429
            and isinstance(provider_message, str)
            and provider_message.strip()
        ):
            message = f"{message} Provider message: {provider_message.strip()[:500]}"

        logger.error("LLM request failed: %s", message)
        raise RuntimeError(message) from e
    except APIConnectionError as e:
        provider = "Gemini" if settings.AI_PROVIDER == "gemini" else "OpenAI"
        logger.error("Could not connect to the %s API.", provider)
        raise RuntimeError(
            f"Could not connect to the {provider} API. Check the server's network connection and retry."
        ) from e
    except Exception as e:
        logger.error("LLM call failed (%s).", type(e).__name__)
        raise


def analyze_document(full_text: str, title: str, abstract: str, sections_summary: str) -> dict:
    """Extract structured information from a research document."""
    truncated = full_text[:12000]

    system_prompt = """You are an expert academic research analyst. 
    Analyze the provided research paper and extract structured information accurately.
    Only extract information that is explicitly stated in the document.
    If information is not found, state 'Not mentioned in the document.'
    Return a JSON object. Do not fabricate any data."""

    user_prompt = f"""Research Paper Text (truncated):
---
Title: {title}
Abstract: {abstract}
Sections Available: {sections_summary}

Full Text Sample:
{truncated}
---

Extract and return a JSON with these exact keys:
{{
  "research_title": "Full title of the paper",
  "authors": "All authors listed",
  "abstract": "The paper abstract",
  "research_problem": "The specific problem this research addresses",
  "objectives": "Research objectives or aims",
  "research_questions": "Research questions if stated",
  "methodology": "Technical description of the methodology",
  "methodology_simple": "Simple layman explanation of the methodology",
  "dataset_info": "Dataset(s) used, size, source",
  "algorithms_models": "Algorithms, models, or architectures used",
  "technologies_tools": "Programming languages, frameworks, libraries, tools",
  "key_findings": "Major findings and results",
  "results": "Specific performance metrics, numbers, comparisons",
  "limitations": "Limitations acknowledged by the authors",
  "future_work": "Future work suggested by the authors",
  "conclusions": "Paper conclusions",
  "structured_summary": "500-word comprehensive summary",
  "simple_summary": "200-word simple English explanation suitable for non-experts",
  "technical_summary": "200-word technical summary for experts",
  "performance_metrics": {{"metric_name": "value"}},
  "research_gaps": "Potential research gaps identified from the document",
  "keywords": ["keyword1", "keyword2"]
}}"""

    result_str = _chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ], max_tokens=3000)

    # Parse JSON
    result_str = re.sub(r"^```json\s*", "", result_str)
    result_str = re.sub(r"\s*```$", "", result_str)
    try:
        return json.loads(result_str)
    except json.JSONDecodeError:
        # Try to extract JSON block
        match = re.search(r"\{.*\}", result_str, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except Exception:
                pass
        logger.error("Failed to parse LLM analysis response")
        return {"error": "Failed to parse analysis", "structured_summary": result_str}


def answer_question(question: str, context_chunks: list[dict], document_title: str) -> dict:
    """Answer a question using RAG context chunks."""
    context_parts = []
    for i, chunk in enumerate(context_chunks):
        context_parts.append(
            f"[Source {i+1} | Page {chunk.get('page_number', '?')} | "
            f"Section: {chunk.get('section_name', 'Unknown')}]\n{chunk['content']}"
        )
    context = "\n\n".join(context_parts)

    system_prompt = """You are a precise research document assistant.
    Answer questions based ONLY on the provided context from the research paper.
    Always cite the page number and section from your sources.
    If the answer is not in the context, clearly state that.
    Do NOT fabricate information."""

    user_prompt = f"""Research Paper: "{document_title}"

Context from the document:
{context}

Question: {question}

Provide a comprehensive answer with:
1. A direct answer
2. Supporting evidence from the context
3. Page and section references

Format as JSON:
{{
  "answer": "Your comprehensive answer",
  "confidence": "high/medium/low",
  "sources": [
    {{"page": 1, "section": "Section name", "snippet": "relevant text snippet"}}
  ],
  "caveat": "Any important caveats or limitations of this answer"
}}"""

    result_str = _chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ], max_tokens=1500)

    result_str = re.sub(r"^```json\s*", "", result_str)
    result_str = re.sub(r"\s*```$", "", result_str)
    try:
        return json.loads(result_str)
    except Exception:
        return {
            "answer": result_str,
            "confidence": "medium",
            "sources": [],
            "caveat": "Unable to parse structured response."
        }


def compare_documents(
    doc1_analysis: dict,
    doc2_analysis: dict,
    doc1_title: str,
    doc2_title: str
) -> dict:
    """Compare two research documents."""
    system_prompt = """You are an expert research analyst. Compare two research papers objectively.
    Identify similarities and differences clearly.
    Only state what is present in the provided data.
    Return a structured JSON comparison."""

    user_prompt = f"""Compare these two research papers:

Paper 1: {doc1_title}
{json.dumps(doc1_analysis, indent=2)[:4000]}

Paper 2: {doc2_title}
{json.dumps(doc2_analysis, indent=2)[:4000]}

Return JSON:
{{
  "overview_comparison": "Brief overview of how they relate",
  "methodology_comparison": {{"paper1": "...", "paper2": "...", "similarity": "high/medium/low", "notes": "..."}},
  "dataset_comparison": {{"paper1": "...", "paper2": "...", "notes": "..."}},
  "algorithm_comparison": {{"paper1": "...", "paper2": "...", "notes": "..."}},
  "results_comparison": {{"paper1": "...", "paper2": "...", "notes": "..."}},
  "findings_comparison": {{"paper1": "...", "paper2": "...", "notes": "..."}},
  "conclusion_comparison": {{"paper1": "...", "paper2": "...", "notes": "..."}},
  "shared_aspects": ["aspect1", "aspect2"],
  "unique_to_paper1": ["aspect1"],
  "unique_to_paper2": ["aspect1"],
  "recommendation": "Which approach is stronger and why",
  "structured_table": [
    {{"aspect": "Methodology", "paper1": "...", "paper2": "..."}},
    {{"aspect": "Dataset", "paper1": "...", "paper2": "..."}},
    {{"aspect": "Algorithm", "paper1": "...", "paper2": "..."}},
    {{"aspect": "Results", "paper1": "...", "paper2": "..."}},
    {{"aspect": "Limitations", "paper1": "...", "paper2": "..."}}
  ]
}}"""

    result_str = _chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ], max_tokens=2500)

    result_str = re.sub(r"^```json\s*", "", result_str)
    result_str = re.sub(r"\s*```$", "", result_str)
    try:
        return json.loads(result_str)
    except Exception:
        match = re.search(r"\{.*\}", result_str, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except Exception:
                pass
        return {"overview_comparison": result_str, "structured_table": []}


def explain_simple(topic: str, full_text: str, document_title: str) -> dict:
    """Generate simple and technical explanations of a research topic."""
    context = full_text[:6000]
    system_prompt = "You are a science communicator who can explain complex research simply."
    user_prompt = f"""From the research paper "{document_title}":

{context}

Explain "{topic}" in two ways:
{{
  "simple_explanation": "Explain in simple English that a high school student could understand (150 words max)",
  "technical_explanation": "Technical explanation for domain experts (200 words max)"
}}"""

    result_str = _chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ])
    result_str = re.sub(r"^```json\s*", "", result_str)
    result_str = re.sub(r"\s*```$", "", result_str)
    try:
        return json.loads(result_str)
    except Exception:
        return {"simple_explanation": result_str, "technical_explanation": result_str}
