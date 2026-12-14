# LLM app with cost tracking

A minimal LLM endpoint where every call is priced before it is sent, refused if it would break a spend cap, and booked at its real cost afterwards. Use it as the starting point for any app that calls an LLM API and must not surprise you with the invoice.

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Ftensorust-ai%2Fllm-app-cost-tracking&env=OPENAI_API_KEY&envDescription=Your%20OpenAI%20(or%20OpenAI-compatible)%20API%20key&envLink=https%3A%2F%2Fbudget.tensorust.com%2F%3Fchannel%3Dvercel-template%26utm_source%3Dtemplate-llm-app&project-name=llm-app-cost-tracking&repository-name=llm-app-cost-tracking)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/tensorust-ai/llm-app-cost-tracking)
[![gpt-4o-mini price](https://img.shields.io/endpoint?url=https%3A%2F%2Ftools.tensorust.com%2Fbadge%2Fllm%2Fgpt-4o-mini.json)](https://tools.tensorust.com/llm-cost?q=gpt-4o-mini&utm_source=template-llm-app)

Live demo (dry run, no provider key set): https://llm-app-demo.tensorust.com

## What it does

`POST /api/chat` with `{"prompt": "...", "user": "alice"}`:

1. Looks up the model's published price with [`llm-prices`](https://pypi.org/project/llm-prices/) (dated and source-linked; an unpriced model is refused, never treated as free).
2. Estimates the worst-case cost of the call (prompt tokens plus `MAX_OUTPUT_TOKENS`).
3. Refuses the call with `402` if it would break the cap.
4. Sends it, then books the real cost from the provider's `usage`.

Without `OPENAI_API_KEY` every call is a dry run that returns what it would cost, so the template works the moment it is deployed.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `OPENAI_API_KEY` | none | Provider key. Unset: dry run. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible endpoint (Groq, Together, DeepSeek, OpenRouter...). |
| `PROVIDER` / `MODEL` | `openai` / `gpt-4o-mini` | Which price row to use. |
| `MAX_OUTPUT_TOKENS` | `512` | Output limit, also the worst case the estimate assumes. |
| `DAILY_CAP_USD` | `5` | Daily cap, kept in memory by each instance. |
| `TENSORUST_BUDGET_API_KEY` | none | One cap shared by every instance, user and team. |

## One cap across every instance

`DAILY_CAP_USD` is counted per process. On Vercel, or any setup with replicas, each instance keeps its own count, so ten instances can spend ten times the cap. Set `TENSORUST_BUDGET_API_KEY` and each call instead leases its estimate from [llm-budget Pro](https://budget.tensorust.com/?channel=template-llm-app&utm_source=template-llm-app) under `users/<user>` and settles the real cost afterwards: caps by organisation, team, project and user, hourly to monthly, shared by every process. Prompts and provider keys never leave your deployment.

## Run locally

```sh
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
python dev.py   # http://localhost:8000
```

## Compare models first

[LLM API cost calculator](https://tools.tensorust.com/llm-cost?utm_source=template-llm-app): your workload costed on every chat model, cheapest first.

MIT licence.
