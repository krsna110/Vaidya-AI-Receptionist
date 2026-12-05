"""Optional live, synthetic-only provider benchmark. Explicit execution incurs provider usage."""

import argparse
import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from agent import Agent
from assistant_tools import plan_with_provider


async def run(provider, limit):
    agent = Agent()
    if provider == "gemini":
        agent.groq_client = None
    if provider == "groq":
        agent.gemini_client = None
    if (
        provider == "gemini"
        and not agent.gemini_client
        or provider != "gemini"
        and not agent.groq_client
    ):
        raise SystemExit(
            f"Configure credentials for {provider} before running its live benchmark."
        )
    cases = json.loads((HERE / "routing_cases.json").read_text(encoding="utf8"))[:limit]
    correct = errors = 0
    start = perf_counter()
    for row in cases:
        if provider == "tools":
            action = await plan_with_provider(row["message"])
            if not action:
                errors += 1
            prediction = action.intent if action else None
        else:
            # Call only the selected provider, so failures cannot score local fallback.
            prompt = (
                agent.system_prompt
                + "\nClassify the intent. Return a JSON object.\n"
                + row["message"]
            )
            try:
                if provider == "gemini":
                    import os

                    raw = agent.gemini_client.models.generate_content(
                        model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
                        contents=prompt,
                    ).text
                else:
                    import os

                    raw = (
                        agent.groq_client.chat.completions.create(
                            model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                            messages=[{"role": "user", "content": prompt}],
                            response_format={"type": "json_object"},
                        )
                        .choices[0]
                        .message.content
                    )
                prediction = agent._extract_json(raw)["intent"]
            except Exception:
                errors += 1
                prediction = None
        correct += int(prediction == row["intent"])
    print(
        json.dumps(
            {
                "provider": provider,
                "cases": len(cases),
                "correct": correct,
                "errors": errors,
                "seconds": round(perf_counter() - start, 1),
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("provider", choices=["gemini", "groq", "tools"])
    parser.add_argument("--limit", type=int, default=102)
    args = parser.parse_args()
    asyncio.run(run(args.provider, args.limit))
