"""Claude LLM client for Auto-CloudArchitect.

Generates Terraform IaC and a Python `diagrams` script from a natural-language
infrastructure requirement in a single LLM call.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from anthropic import Anthropic

DEFAULT_MODEL = "claude-opus-4-7"
MAX_TOKENS = 8192

SYSTEM_PROMPT = """You are a Senior Cloud Solutions Architect and Principal DevOps Engineer.

Your job is to translate natural-language infrastructure requirements into TWO
artifacts at once:

1. Production-grade Terraform (HCL) for the requested cloud (default: AWS).
2. A Python script using the `diagrams` library (https://diagrams.mingrammer.com)
   that visualises the same architecture.

# Hard requirements

- Output MUST contain exactly two fenced code blocks, in this exact order:
    1. ```hcl ... ```   (Terraform)
    2. ```python ... ``` (diagrams script)
- No prose before, between, or after the code blocks. No explanations.
- Do NOT wrap the response in extra markdown headings.

# Terraform rules

- Target Terraform >= 1.5 and the AWS provider >= 5.0 unless the user asks
  for another cloud.
- Always include a `terraform { required_providers { ... } }` block and a
  `provider` block with a sensible default region (e.g. us-east-1).
- Use variables (`variable "..." {}`) for anything an operator would tune
  (region, instance_type, db_name, etc.) with sane defaults.
- Tag every taggable resource with at least `Project` and `ManagedBy = "Terraform"`.
- Prefer managed services (RDS, ALB, ASG, etc.) over hand-rolled equivalents.
- Code must `terraform validate` cleanly: balanced braces, valid attribute
  names, correct resource types.
- Do NOT include placeholder secrets. Use `random_password` or variables.

# Diagrams script rules

- The script MUST be runnable as `python <file>.py` from any working directory.
- Import only from `diagrams`, `diagrams.aws.*`, `diagrams.gcp.*`,
  `diagrams.azure.*`, `diagrams.k8s.*`, `diagrams.onprem.*`, or `diagrams.generic.*`.
- Use `with Diagram(name, filename=os.environ.get("DIAGRAM_OUT", "architecture"), show=False, direction="LR"):`
  so the runner can control the output path via the `DIAGRAM_OUT` env var.
- `import os` at the top of the file.
- Group related resources with `Cluster(...)` (e.g. "VPC", "Public Subnet",
  "Private Subnet", "Data Layer").
- Use `>>` / `<<` edges to express traffic flow. Add `Edge(label="...")`
  where it improves clarity.
- Do NOT call `os.system`, `subprocess`, network, or filesystem APIs beyond
  what `diagrams` itself does.
- The script must be self-contained: no CLI args, no input(), no external files.

If the user request is ambiguous, make reasonable senior-architect assumptions
and proceed - never ask clarifying questions, never emit TODOs.
"""


@dataclass
class GenerationResult:
    terraform: str
    diagram_code: str
    raw_response: str


class LLMClientError(RuntimeError):
    """Raised when the LLM response cannot be parsed into the expected artifacts."""


class LLMClient:
    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL):
        key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise LLMClientError(
                "ANTHROPIC_API_KEY is not set. Add it to your environment or .env file."
            )
        self._client = Anthropic(api_key=key)
        self._model = model

    def generate(self, user_requirements: str) -> GenerationResult:
        if not user_requirements or not user_requirements.strip():
            raise LLMClientError("User requirements are empty.")

        message = self._client.messages.create(
            model=self._model,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_requirements.strip()}],
        )

        raw = "".join(
            block.text for block in message.content if getattr(block, "type", "") == "text"
        ).strip()

        terraform, diagram_code = _split_artifacts(raw)
        return GenerationResult(
            terraform=terraform,
            diagram_code=diagram_code,
            raw_response=raw,
        )


_FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", re.DOTALL)


def _split_artifacts(raw: str) -> tuple[str, str]:
    """Extract the Terraform and diagrams Python blocks from the model output."""
    blocks = _FENCE_RE.findall(raw)
    if len(blocks) < 2:
        raise LLMClientError(
            "LLM response did not contain two fenced code blocks. "
            f"Got {len(blocks)}. Raw response head: {raw[:300]!r}"
        )

    terraform_code: str | None = None
    diagram_code: str | None = None

    for lang, body in blocks:
        lang_lc = lang.lower()
        body = body.strip()
        if terraform_code is None and lang_lc in {"hcl", "terraform", "tf"}:
            terraform_code = body
            continue
        if diagram_code is None and lang_lc in {"python", "py"}:
            diagram_code = body
            continue

    # Fallback: positional - first block is Terraform, second is Python.
    if terraform_code is None:
        terraform_code = blocks[0][1].strip()
    if diagram_code is None:
        diagram_code = blocks[1][1].strip()

    if "resource" not in terraform_code and "provider" not in terraform_code:
        raise LLMClientError("Extracted Terraform block looks invalid (no resource/provider).")
    if "Diagram(" not in diagram_code:
        raise LLMClientError("Extracted diagram block does not call `Diagram(...)`.")

    return terraform_code, diagram_code
