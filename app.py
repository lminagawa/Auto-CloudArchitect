"""Auto-CloudArchitect - Streamlit front-end.

Translates natural-language infrastructure requirements into Terraform code
plus a rendered architecture diagram, in a single click.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from core.diagram_runner import DiagramRunnerError, render_diagram
from core.llm_client import LLMClient, LLMClientError
from core.terraform_handler import save_terraform

load_dotenv()

st.set_page_config(
    page_title="Auto-CloudArchitect",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="expanded",
)

EXAMPLES = {
    "Highly available web app (AWS)": (
        "A highly available web application on AWS with an Application Load "
        "Balancer in front of multi-AZ EC2 instances behind an Auto Scaling "
        "Group, plus a managed PostgreSQL database (RDS) in private subnets. "
        "Include a VPC with public/private subnets across two AZs, a NAT "
        "gateway, and security groups locked down to least-privilege."
    ),
    "Serverless API (AWS)": (
        "A serverless REST API on AWS using API Gateway, Lambda (Python 3.12), "
        "DynamoDB for storage, and CloudWatch for logging. Add an SQS queue "
        "for async work and an S3 bucket for static assets fronted by "
        "CloudFront."
    ),
    "Container platform (GCP)": (
        "A GKE-based container platform on GCP with a regional cluster, "
        "Cloud SQL Postgres, Cloud Load Balancing, Cloud Armor, and Cloud "
        "Storage for artifacts. Include VPC, NAT, and IAM service accounts."
    ),
}


def _sidebar() -> dict:
    st.sidebar.title("☁️ Auto-CloudArchitect")
    st.sidebar.caption("Natural language → Terraform + Architecture diagram")
    st.sidebar.divider()

    st.sidebar.subheader("Status")
    graphviz_ok = shutil.which("dot") is not None
    if graphviz_ok:
        st.sidebar.success("Graphviz `dot` detected")
    else:
        st.sidebar.error(
            "Graphviz `dot` not on PATH. Install it before generating diagrams.\n\n"
            "- macOS: `brew install graphviz`\n"
            "- Ubuntu/Debian: `sudo apt-get install graphviz`\n"
            "- Windows: https://graphviz.org/download/"
        )

    st.sidebar.subheader("How it works")
    st.sidebar.markdown(
        "1. You describe the infra in plain English.\n"
        "2. Claude generates Terraform **and** a `diagrams` script.\n"
        "3. The script runs in a sandboxed subprocess to render a PNG.\n"
        "4. You get both artifacts back, ready to download."
    )

    st.sidebar.subheader("Examples")
    example_choice = st.sidebar.selectbox(
        "Load an example", ["(none)"] + list(EXAMPLES.keys()), index=0
    )

    return {"graphviz_ok": graphviz_ok, "example": example_choice}


def _render_results(image_path: Path, terraform_path: Path, terraform_code: str) -> None:
    diagram_tab, code_tab = st.tabs(["🗺️ Architecture diagram", "📜 Terraform"])

    with diagram_tab:
        st.image(str(image_path), caption="Generated architecture", use_column_width=True)
        with image_path.open("rb") as fh:
            st.download_button(
                "⬇️ Download diagram (PNG)",
                data=fh.read(),
                file_name=image_path.name,
                mime="image/png",
                use_container_width=True,
            )

    with code_tab:
        st.code(terraform_code, language="hcl")
        st.download_button(
            "⬇️ Download main.tf",
            data=terraform_code,
            file_name="main.tf",
            mime="text/plain",
            use_container_width=True,
        )
        st.caption(f"Saved to `{terraform_path}`")


def main() -> None:
    sidebar_state = _sidebar()

    st.title("Auto-CloudArchitect")
    st.markdown(
        "Turn a paragraph of requirements into **production-ready Terraform** "
        "and a **rendered architecture diagram** - in one click."
    )

    default_text = ""
    if sidebar_state["example"] != "(none)":
        default_text = EXAMPLES[sidebar_state["example"]]

    requirements = st.text_area(
        "Describe the system you want to build",
        value=default_text,
        height=180,
        placeholder=(
            "e.g. A multi-region active/passive web app on AWS with ALB, "
            "ECS Fargate, Aurora PostgreSQL, ElastiCache Redis, and Route53 "
            "failover routing..."
        ),
    )

    generate = st.button(
        "🚀 Generate Terraform + Diagram",
        type="primary",
        use_container_width=True,
        disabled=not requirements.strip(),
    )

    if not generate:
        return

    if not sidebar_state["graphviz_ok"]:
        st.error(
            "Graphviz is required to render the diagram. "
            "Install it (see sidebar) and retry."
        )
        return

    progress = st.progress(0, text="Starting pipeline...")

    try:
        progress.progress(15, text="Calling Claude to design the architecture...")
        client = LLMClient()
        result = client.generate(requirements)

        progress.progress(55, text="Saving Terraform configuration...")
        tf_path = save_terraform(result.terraform)

        progress.progress(75, text="Rendering architecture diagram...")
        diagram = render_diagram(result.diagram_code)

        progress.progress(100, text="Done!")
        progress.empty()

        st.success("Architecture generated successfully.")
        _render_results(diagram.image_path, tf_path, result.terraform)

        with st.expander("🔍 Generated diagrams script (debug)"):
            st.code(result.diagram_code, language="python")

    except LLMClientError as exc:
        progress.empty()
        st.error(f"LLM error: {exc}")
    except DiagramRunnerError as exc:
        progress.empty()
        st.error(f"Diagram rendering error: {exc}")
    except Exception as exc:  # noqa: BLE001 - surface any unexpected error to the UI
        progress.empty()
        st.exception(exc)


if __name__ == "__main__":
    main()
