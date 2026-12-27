"""What both report notebooks share: the metric table, the model-drafted summary, the number check and the HTML page.

The numbers in a report are computed in each notebook. The model only writes sentences about numbers it is given,
and `unsupported_numbers` checks that every number it wrote is one of them.
"""

import base64
import html
import io
import json
import os
import re
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402
from pydantic_ai import Agent  # noqa: E402
from pydantic_ai.messages import ModelResponse  # noqa: E402
from pydantic_ai.models.openrouter import OpenRouterModelSettings  # noqa: E402

MODEL = os.environ.get("REPORT_MODEL", "openrouter:anthropic/claude-sonnet-5.6")
NUMBER = re.compile(r"(?<![\w.])[-+]?\$?\d[\d,]*(?:\.\d+)?%?")


class Metric(BaseModel):
    """One row of the report: a figure for this month and last month, and how it is defined."""

    id: str
    label: str
    definition: str
    this_month: float
    last_month: float | None = None
    unit: str = ""  # "%", "$" or "" for a count
    benchmark: float | None = None  # e.g. the national rate for the same month
    benchmark_label: str = ""

    def change(self) -> float | None:
        """Difference this month minus last month, in the metric's own unit (points for a rate)."""
        if self.last_month is None:
            return None
        return round(self.this_month - self.last_month, 2)

    def pct_change(self) -> float | None:
        if self.last_month in (None, 0) or self.unit == "%":
            return None
        assert self.last_month is not None
        return round(100 * (self.this_month - self.last_month) / self.last_month, 1)


class Point(BaseModel):
    metric_ids: list[str] = Field(description="ids of the metrics this sentence is about")
    text: str = Field(description="one sentence for the owner, using only numbers from the input")


class Summary(BaseModel):
    headline: str = Field(description="one sentence: the most important thing that changed this month")
    points: list[Point] = Field(description="three to five sentences on what changed, most important first")
    flag_notes: list[str] = Field(description="one sentence per data flag, saying what to check before relying on it")


INSTRUCTIONS = """You draft the 'what changed this month' section of a monthly report for a business owner.
Use only the numbers in the input. Never calculate a new number: every change and percent change you need is given.
Round nothing differently from the input. Say 'points' for the change in a rate. Plain words, no hype, no advice
the data can't support. If a flag says a figure may be incomplete or two sources disagree, say so; don't explain
the cause beyond what the flag says."""


def model_input(period: str, metrics: list[Metric], flags: list[str]) -> str:
    rows = [
        {
            "id": m.id,
            "label": m.label,
            "definition": m.definition,
            "unit": m.unit,
            "this_month": m.this_month,
            "last_month": m.last_month,
            "change": m.change(),
            "pct_change": m.pct_change(),
            "benchmark": m.benchmark,
            "benchmark_label": m.benchmark_label,
        }
        for m in metrics
    ]
    return json.dumps({"report_month": period, "metrics": rows, "data_flags": flags}, indent=1)


def draft_summaries(period: str, metrics: list[Metric], flags: list[str], saved: Path, runs: int = 3) -> list[dict]:
    """Ask the model `runs` times for the summary. Without OPENROUTER_API_KEY, reuse the last run's saved drafts."""
    prompt = model_input(period, metrics, flags)
    if not os.environ.get("OPENROUTER_API_KEY"):
        assert saved.exists(), f"No OPENROUTER_API_KEY and no saved drafts at {saved}"
        drafts = json.loads(saved.read_text())
        for d in drafts:
            d["reused"] = True
        return drafts
    agent = Agent(MODEL, output_type=Summary, instructions=INSTRUCTIONS, retries=2)
    settings = OpenRouterModelSettings(temperature=0.3, max_tokens=4000, openrouter_usage={"include": True})
    drafts = []
    for _ in range(runs):
        t0 = time.time()
        result = agent.run_sync(prompt, model_settings=settings)
        usd = sum(
            float((m.provider_details or {}).get("cost") or 0)
            for m in result.new_messages()
            if isinstance(m, ModelResponse)
        )
        drafts.append(
            {"summary": result.output.model_dump(), "usd": usd, "seconds": round(time.time() - t0, 1), "input": prompt}
        )
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(drafts, indent=1))
    return drafts


def _as_float(token: str) -> float:
    return float(token.replace("$", "").replace(",", "").replace("%", "").replace("+", ""))


def _allowed(metrics: list[Metric], texts: list[str]) -> set[float]:
    allowed: set[float] = set()
    for m in metrics:
        for v in (m.this_month, m.last_month, m.change(), m.pct_change(), m.benchmark):
            if v is not None:
                allowed |= {round(v, 2), round(abs(v), 2), round(v, 1), round(abs(v), 1), round(v), round(abs(v))}
    for text in [*texts, *[m.label + " " + m.definition for m in metrics]]:
        allowed |= {_as_float(t) for t in NUMBER.findall(text)}
    return allowed


def unsupported_numbers(summary: dict, metrics: list[Metric], flags: list[str], period: str) -> list[str]:
    """Numbers in the drafted text that the input doesn't support.

    A point's numbers must belong to the metrics it cites (its `metric_ids`), so a right number attached to the
    wrong metric fails. The headline and flag notes may use any metric or flag number.
    """
    anywhere = _allowed(metrics, [*flags, period])
    bad = [t for text in [summary["headline"], *summary["flag_notes"]] for t in NUMBER.findall(text)
           if round(_as_float(t), 2) not in anywhere]  # fmt: skip
    for p in summary["points"]:
        cited = _allowed([m for m in metrics if m.id in p["metric_ids"]], [*flags, period])
        bad += [t for t in NUMBER.findall(p["text"]) if round(_as_float(t), 2) not in cited]
    return bad


def unknown_metric_ids(summary: dict, metrics: list[Metric]) -> list[str]:
    ids = {m.id for m in metrics}
    return [i for p in summary["points"] for i in p["metric_ids"] if i not in ids]


def chart_img(fig: plt.Figure) -> str:
    """A chart as an inline image, so the report page is one file."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return f'<img alt="chart" src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'


def _fmt(v: float | None, unit: str) -> str:
    if v is None:
        return ""
    if unit == "%":
        return f"{v:.1f}%"
    if unit == "$":
        return f"${v:,.2f}"
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"


def render_page(
    title: str, subtitle: str, summary: dict, metrics: list[Metric], flags: list[str], charts: list[str], footer: str
) -> str:
    e = html.escape
    rows = "".join(
        f"<tr><td>{e(m.label)}</td><td class=n>{_fmt(m.this_month, m.unit)}</td>"
        f"<td class=n>{_fmt(m.last_month, m.unit)}</td>"
        f"<td class=n>{_fmt(m.benchmark, m.unit)}</td><td class=d>{e(m.definition)}</td></tr>"
        for m in metrics
    )
    points = "".join(f"<li>{e(p['text'])}</li>" for p in summary["points"])
    notes = "".join(f"<li>{e(n)}</li>" for n in summary["flag_notes"])
    raw_flags = "".join(f"<li>{e(f)}</li>" for f in flags)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{e(title)}</title><style>
body{{font:15px/1.5 system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1a1a1a}}
h1{{font-size:1.6rem;margin-bottom:.2rem}} .sub{{color:#555;margin-top:0}} .head{{font-size:1.15rem;font-weight:600}}
.flags{{background:#fff6e0;border-left:4px solid #e0a400;padding:.5rem 1rem;margin:1rem 0}}
table{{border-collapse:collapse;width:100%;font-size:14px}} td,th{{border-bottom:1px solid #ddd;padding:6px;
vertical-align:top;text-align:left}} .n{{text-align:right;white-space:nowrap}} .d{{color:#555;font-size:13px}}
img{{max-width:100%;margin:1rem 0}} footer{{color:#666;font-size:13px;margin-top:2rem}}</style></head><body>
<h1>{e(title)}</h1><p class=sub>{e(subtitle)}</p>
<h2>What changed</h2><p class=head>{e(summary["headline"])}</p><ul>{points}</ul>
<div class=flags><b>Check before relying on these figures</b><ul>{notes}</ul>
<details><summary>Flags as computed</summary><ul>{raw_flags}</ul></details></div>
<h2>Figures and how they are defined</h2><table><tr><th>Metric</th><th class=n>This month</th>
<th class=n>Last month</th><th class=n>Benchmark</th><th>Definition</th></tr>{rows}</table>
{"".join(charts)}<footer>{footer}</footer></body></html>"""
