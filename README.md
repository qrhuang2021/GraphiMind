# <img src="src/frontend/public/agent-logo-1.svg" alt="GraphiMind icon" width="36" /> GraphiMind: LLM-centric Interface for Information Graphics Design

GraphiMind is an LLM-centric, tool-augmented, and canvas-grounded system for novice information-graphics authoring: users express design intent through natural-language dialogue, receive agent-generated design resources, and refine the result on an editable graphical canvas.

[Paper](https://arxiv.org/abs/2401.13245)

## ✨ What Is Here

- **Backend:** FastAPI, SQLAlchemy, SQLite, Pydantic, httpx
- **Frontend:** React, Vite, TypeScript, Tailwind CSS, Zustand, Fabric.js
- **Model gateway:** OpenAI-compatible chat completions through local `JIEKOU_*` settings
- **Canvas format:** Fabric JSON saved per workspace
- **Docs:** [technical decisions](docs/technical-decisions.md) and [UI design guide](design-system/MASTER.md)

## 🧩 TODO List

- [x] Local workspace create/select/delete
- [x] Chat panel with stored user/assistant messages
- [x] Model catalog and configurable OpenAI-compatible gateway
- [x] Agent tool loop with validated tool calls and generation traces
- [x] `collect_information` for structured information assets
- [x] `design_layout` for editable layout assets
- [x] Basic Fabric.js canvas editing, saving, layout application, and PNG export
- [ ] Expand visual asset generation for icons, theme images, and backgrounds
- [ ] Strengthen canvas authoring controls, including layers, alignment, styling, and history
- [ ] Add browser-level end-to-end tests and sanitized demo workspaces

## 🚀 Run Locally

Requirements:

- Python 3.12 or newer
- Node.js 20 or newer
- npm

Create a local environment file:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:

```env
GRAPHIMIND_DATABASE_URL=sqlite:///./data/graphimind.sqlite3
JIEKOU_API_KEY=replace-with-local-secret
JIEKOU_BASE_URL=https://api.highwayapi.ai/openai/v1
```

Run the backend:

```powershell
cd src/backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m uvicorn graphimind.main:app --reload --host 127.0.0.1 --port 8000
```

Run the frontend in another shell:

```powershell
cd src/frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal, usually `http://127.0.0.1:5173`.

## 🧪 Checks

Backend:

```powershell
cd src/backend
python -m pytest
```

Frontend:

```powershell
cd src/frontend
npm test
npm run build
```

## 📦 Repository Notes

The repository keeps the public implementation small and runnable. Local reference code, large generated assets, private `.env` files, local databases, and internal refactor notes are intentionally left out of Git.

The code is not yet a complete implementation of every tool described in the paper. See [docs/technical-decisions.md](docs/technical-decisions.md) for the current engineering choices and differences from the paper description.

## 📚 Citation

```bibtex
@article{huang2024graphimind,
  title={Graphimind: Llm-centric interface for information graphics design},
  author={Huang, Qirui and Lu, Min and Lanir, Joel and Lischinski, Dani and Cohen-Or, Daniel and Huang, Hui},
  journal={arXiv preprint arXiv:2401.13245},
  year={2024}
}
```

The BibTeX entry is also available in [CITATION.bib](CITATION.bib).

## 📄 License

Apache-2.0. See [LICENSE](LICENSE).
