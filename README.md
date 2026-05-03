# ☁️ Auto-CloudArchitect

> **Natural language → Terraform IaC + Architecture diagram, in one click.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.32%2B-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Anthropic](https://img.shields.io/badge/LLM-Claude-D4A27F)](https://www.anthropic.com/)
[![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC?logo=terraform&logoColor=white)](https://www.terraform.io/)
[![Diagrams](https://img.shields.io/badge/Diagrams-mingrammer-2E8B57)](https://diagrams.mingrammer.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](#license)

Auto-CloudArchitect is a Streamlit web application that turns a paragraph of plain-English infrastructure requirements into **two production-ready artifacts at once**:

1. A `main.tf` Terraform configuration tailored to the request.
2. A rendered **architecture diagram** (PNG) that visualises the same system.

It is a portfolio-grade demonstration of **LLM orchestration**, **dynamic code execution under a sandbox**, and **cloud architecture expertise**.

---

## ✨ Features

- 🧠 **LLM-driven design** — Claude is steered by an expert "Senior Cloud Solutions Architect" system prompt and forced to emit *exactly* two fenced code blocks: HCL and Python.
- 🛠️ **Production-grade Terraform** — variables, tagging, managed services, sane defaults.
- 🗺️ **Auto-rendered architecture** — the generated `diagrams` script is executed in an isolated subprocess and the resulting PNG is shown in the UI.
- 🔒 **Sandboxed execution** — the runner allowlists imports, blocks dangerous patterns (`subprocess`, `socket`, `eval`, …), and enforces a wall-clock timeout.
- 🎛️ **Polished UX** — example prompts, progress bar, side-by-side tabs, and one-click downloads for both `main.tf` and the PNG.

---

## 🏗️ Architecture

```
┌────────────────┐   prompt    ┌────────────────────┐   HCL + py    ┌────────────────────┐
│ Streamlit UI   │ ──────────► │  Claude (Anthropic)│ ────────────► │  Pipeline (core/)  │
│  app.py        │             │  llm_client.py     │               │                    │
└──────┬─────────┘             └────────────────────┘               │  ┌──────────────┐  │
       │                                                            │  │ terraform_   │  │
       │  PNG + main.tf                                             │  │ handler.py   │  │
       ▼                                                            │  └──────┬───────┘  │
┌────────────────┐                                                  │         │          │
│ Browser (user) │ ◄─────────── rendered PNG ◄─── subprocess ◄──────│  ┌──────▼───────┐  │
└────────────────┘                                                  │  │ diagram_     │  │
                                                                    │  │ runner.py    │  │
                                                                    │  └──────────────┘  │
                                                                    └────────────────────┘
```

**Pipeline:** `Streamlit input → Claude → Terraform file write → subprocess-rendered diagram → UI display & downloads`.

---

## 📁 Project layout

```
Auto-CloudArchitect/
├── app.py                      # Streamlit front-end
├── core/
│   ├── __init__.py
│   ├── llm_client.py           # Claude orchestration + response parsing
│   ├── terraform_handler.py    # Persists generated HCL to disk
│   └── diagram_runner.py       # Sandboxed subprocess runner for diagrams
├── output/
│   ├── terraform/              # Generated main.tf files (gitignored)
│   └── diagrams/               # Generated PNGs + scripts (gitignored)
├── requirements.txt
├── .env.example
└── README.md
```

---

## ⚙️ Prerequisites

### 1. Python 3.10+

```bash
python --version    # should be 3.10 or newer
```

### 2. Graphviz (required by the `diagrams` library)

The `diagrams` package shells out to Graphviz's `dot` binary to render PNGs. **The app will refuse to render until Graphviz is installed and on `PATH`.**

| OS | Command |
| --- | --- |
| **macOS (Homebrew)** | `brew install graphviz` |
| **Ubuntu / Debian** | `sudo apt-get update && sudo apt-get install -y graphviz` |
| **Fedora / RHEL** | `sudo dnf install graphviz` |
| **Arch Linux** | `sudo pacman -S graphviz` |
| **Windows (Chocolatey)** | `choco install graphviz` |
| **Windows (manual)** | Download from <https://graphviz.org/download/> and add `bin/` to `PATH` |

Verify:

```bash
dot -V
```

### 3. Anthropic API key

Get one at <https://console.anthropic.com/>.

---

## 🚀 Setup

```bash
# 1. Clone the repo
git clone https://github.com/<your-user>/Auto-CloudArchitect.git
cd Auto-CloudArchitect

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure your API key
cp .env.example .env
# then edit .env and set ANTHROPIC_API_KEY=...
```

---

## ▶️ Run

```bash
streamlit run app.py
```

Open the URL Streamlit prints (defaults to <http://localhost:8501>), describe the system you want, and click **Generate**.

---

## 🧪 Example prompt

> *"A highly available web application on AWS with an Application Load Balancer in front of multi-AZ EC2 instances behind an Auto Scaling Group, plus a managed PostgreSQL database (RDS) in private subnets. Include a VPC with public/private subnets across two AZs, a NAT gateway, and security groups locked down to least-privilege."*

You'll get back:

- ✅ A complete `main.tf` (VPC, subnets, ALB, ASG, RDS, security groups, variables, tags).
- ✅ A rendered PNG showing traffic flow through ALB → EC2 ASG → RDS.

---

## 🔐 Safety model for dynamic code execution

Running LLM-generated Python is risky by default. `core/diagram_runner.py` mitigates this by:

- **Static allowlist** — only imports under `diagrams.*` and the standard `os` module are accepted. Anything else aborts before the subprocess starts.
- **Pattern blocklist** — `subprocess`, `socket`, `shutil`, `__import__`, `eval`, `exec`, `ctypes`, `requests`, `urllib`, `http.client`, raw `open(` are all rejected.
- **Process isolation** — the script is written to a fresh `tempfile.TemporaryDirectory` and executed via `subprocess.run` with a wall-clock timeout (default 60 s) and `PYTHONDONTWRITEBYTECODE=1`.
- **Controlled output path** — the runner exports `DIAGRAM_OUT`, and the system prompt instructs Claude to honour it, so the runner always knows where the PNG will land.

This is a *defence-in-depth* posture suitable for a single-user local app. For a multi-tenant deployment, run the subprocess inside a container/VM/`firejail` with no network and a read-only FS.

---

## 🧱 Tech stack

| Layer | Tooling |
| --- | --- |
| UI | [Streamlit](https://streamlit.io/) |
| LLM | [Anthropic Claude](https://www.anthropic.com/) (`claude-opus-4-7`) via the official Python SDK |
| IaC | [Terraform](https://www.terraform.io/) (HCL) |
| Diagrams | [`diagrams`](https://diagrams.mingrammer.com/) + [Graphviz](https://graphviz.org/) |
| Config | [`python-dotenv`](https://github.com/theskumar/python-dotenv) |

---

## 🗺️ Roadmap

- [ ] `terraform validate` / `tflint` step on the generated HCL.
- [ ] Multi-cloud presets (Azure, GCP, hybrid).
- [ ] Cost estimation via Infracost.
- [ ] Streaming responses for snappier UX.
- [ ] Containerised sandbox (`docker run --network=none --read-only`) for the diagram runner.

---

## 📄 License

MIT — see [`LICENSE`](LICENSE) for details (add one if publishing publicly).

---

## 🙋 Author

Built as a portfolio project to showcase **LLM orchestration, dynamic code execution, and cloud architecture design**. Contributions and issues welcome.
