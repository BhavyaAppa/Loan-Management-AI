# 🧠 This project's own AI

**No external LLM required.** `loan_management.ai.own_ai.LoanManagementAI` is a
self-contained AI engine for this project, stdlib-only, offline, transparent.
`LLM_PROVIDER=local`. 

## One command
```bash
python run_own_ai.py            # status
python run_own_ai.py own-ai     # status
python run_own_ai.py agent      # autonomous
python run_own_ai.py mcp        # MCP
python run_own_ai.py demo
python run_loan_ai.py own-ai
python -m loan_management.ai.own_ai
```
Windows `.\run_own_ai.bat`? use `python run_own_ai.py`. Credentials `credentials.env`.

## Own AI = `LoanManagementAI`
- Implements full `AIEngine`: explanations, document AI, fraud narrative,
  compliance, chat, agentic planning (from `LocalAIEngine`); **no network**.
- Numeric scoring uses the **transparent additive scorer** `scoring.score_application`
  (300–850, PD, per-factor). **Never invented; never LLM-overridden.**
- **Optional self-trained `OwnCreditModel`:** pure-Python logistic regression
  (`OwnCreditModel.fit`), saved `data/own_ai_model.json`. `python run_own_ai.py train`
  / `python run_loan_ai.py own-ai-train`. If untrained, falls back to transparent
  scorer. When trained, only **conservatively blends PD** (0.5/0.5); `score`
  stays transparent.
- `get_engine` returns `LoanManagementAI`. 

## Honest
Transparent heuristic + lightly-trainable model, **not** production bureau-grade
ML. A generative `LLM_PROVIDER` can layer prose on top; **numbers + policy +
fraud + hard decline + audit unaffected.** Fully-automated + always-allow;
**hard integrity + audit; not legal/financial/compliance advice.** No model/
maker identity claimed. `scaffold` recreates. 
