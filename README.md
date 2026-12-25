# Tracker Auditor

Upload clinical trial trackers in your browser and get a Word audit report and an Excel query log. The audit runs on your computer. The optional AI can run there too, or use an online service.

## Install (once)

You need Python 3.12 or later. Open a terminal in this folder and use one of these two ways.

**With [uv](https://docs.astral.sh/uv/):**

```
uv sync
```

**With pip:**

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

On Mac or Linux, the second line is `source .venv/bin/activate`. Activate the environment again each time you open a new terminal.

## Start

```
streamlit run app.py
```

If you installed with uv, run `uv run streamlit run app.py` instead.

1. Upload the trackers. Add every site of one study together.
2. Enter the planned day and window for each visit, from the protocol.
3. Review the column roles.
4. Enter the study number and select **Run audit**.
5. Download the Word report and the Excel query log.

Try it first with the dummy files in `samples`. `clean_tracker.xlsx` should give no critical or major finding. `dirty_tracker.xlsx` has errors planted on purpose.

## Turn on the AI

The audit itself does not use AI. The AI does two jobs: it suggests roles for unusual column headers, and it answers questions about the results.

The settings are in a file named `.env`. If you do not have one, copy `.env.example` to `.env`. Then choose one of the two options and restart the app.

**Option 1: Ollama, on your own computer.** Install it from https://ollama.com, run `ollama pull qwen3:8b`, and use these settings:

```
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen3:8b
LLM_API_KEY=ollama
```

**Option 2: ChatLLM from Abacus.AI, online.** Use these settings with your own key:

```
LLM_BASE_URL=https://routellm.abacus.ai/v1
LLM_MODEL=route-llm
LLM_API_KEY=your key
```

With this option, what the model receives (see below) is sent to Abacus.AI. Keep your key only in `.env`, which git ignores. Never put it in `.env.example`.

**What the model receives:** column headers, finding counts, group means and SDs, and what you type in the chat. The app does not give it subject numbers, cell values or dates. Do not type patient details in the chat.

## Rules to know

- Text dates are read day first, so `01/02/2025` is 1 Feb 2025. Every text date is listed as a finding.
- The original file is never changed.
- A check that lacks its columns is reported as "Not run", never as "Passed".
- A finding is a question for the site, not proof of misconduct.

## Add a check

Add one function with the `@check` decorator to a file in `auditor/checks`. Plant the error in `samples/make_samples.py`, add the rule to `tests/test_audit.py`, then run:

```
python samples/make_samples.py
pytest
```

If you installed with uv, put `uv run` before each command.

## Dependencies

The package versions are listed in both `pyproject.toml` (used by uv) and `requirements.txt` (used by pip). When you change a version, change it in both files.
