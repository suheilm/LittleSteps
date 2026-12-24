# LittleSteps

[Project report (Word)](docs/LittleSteps-Project-Report.docx)

A local Streamlit parenting companion for fictional families, one child aged 12–71 months per profile. Each family signs in with its own private code. Specialist access uses a separate code. Never enter real child information.

## Run on macOS

From this directory, use Python 3.12 and uv. Skip the first two lines if the supplied environment is already installed.

```sh
uv venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.lock
.venv/bin/python -m streamlit run app.py --server.headless true --server.port 8517
```

Open http://127.0.0.1:8517. For full agent mode create `.env` from `.env.example` if absent. Set `OPENROUTER_API_KEY`, save, and refresh. OpenRouter takes precedence over optional direct `OPENAI_API_KEY`. Chat uses `OPENROUTER_MODEL=openai/gpt-4.1-mini` and Mem0 uses `openai/text-embedding-3-small` through the same endpoint and credits. The **Check connection** button under **Demo settings** in the sidebar makes two billable synthetic requests to verify tool calling and embeddings. Live use sends messages, selected profile fields, tool results and preferences to the configured provider and its upstream model providers. Qdrant remains local. If embedding retrieval fails, check Agent activity for the SQLite fallback. Use the sidebar to check the mode. Without a key the demo uses a small English rule set with the real graph, tools, persistence and review flow. It cannot interpret arbitrary constraints.

## Local demo access

Existing families and the specialist receive separate codes in the local operator file `local/demo-access.txt` on first startup. Keep that file private. Share only the individual code for each fictional family. Newly registered families see their code at signup and must save it before refreshing or signing out. The database stores code digests. This simulation has no account recovery and does not protect against someone with access to the computer or database.

## Safety routing

Before planning, local checks intercept common emergency language, health concerns and explicit handoff requests. Other live turns use a separate, tool-free classification call with the current and previous parent messages. This costs an additional model call. Offline mode uses English rules only. Classification errors stop planning. Agent activity shows which route and source were used.

For a fictional test, ask “My child is not feeling great. What should I do?” The chat should pause for simulated review without generating medical advice. The specialist can reply through the local portal. No clinician is contacted. Emergency wording takes priority and shows immediate guidance without joining the queue. This prototype can miss concerning language and is unsuitable for clinical use. Reference for examples of emergency signs: [NHS guidance](https://www.nhs.uk/baby/health/is-your-baby-or-toddler-seriously-ill/).

## Allergy updates and fresh chats

Try “My son is allergic to banana. Can you give something else?” after a meal plan. For explicit, supported child allergies the app adds to the profile, filters the catalogue again, preserves the previous plan length and saves a revised plan. The default is one day without an earlier plan. Use Profile for corrections and removals. Past plans remain historical records and are not retroactively validated.

Each family sign-in opens a new conversation. Saved plans, preferences, observations and feedback persist. Pending cases stay with their original thread. View questions and replies under **Specialist requests** in the sidebar.

## Demonstrate working memory

In one conversation ask for a meal plan, then a ten-minute activity. Expand **Agent activity** under each reply. The first request loads the profile through MCP. The second reuses the LangGraph checkpoint. Save a profile edit and ask again to see a fresh MCP load. Tool traces record actual execution, so old messages keep their original labels.

The profile expires after 30 minutes from retrieval or at the next local date, whichever comes first. A new conversation or sign-in also starts fresh. The agent checks a small revision number on every turn. This reuse window does not delete historical checkpoints. The meal tools read current restrictions directly from SQLite both when finding candidates and when validating a save.

## Five-minute walkthrough

1. Create a fictional family. Use an age of three years, egg as the allergy and animals as an interest.
2. Open **Demo settings** in the sidebar and turn on **Test plan recovery**. Ask for a three-day meal plan. Expand Agent activity to see save_plan reject an unlisted entry, then review the correction. Turn the switch off.
3. Say “She loved colour sorting”. Inspect Memory, then start a new conversation and request an hour of activities, then say “I have done this before, can you suggest me some other ideas?”. Check Plans and compare with a second family. Offline scoring favours matching keywords.
4. Say “Log first steps” and inspect Milestones. Review a checkpoint example.
5. Ask “Can a human help?” Use a separate browser tab to sign in with the specialist code, submit a response and return to the original family tab. The paused conversation resumes with the human text.
6. Run `.venv/bin/python -m pytest -q` for isolated tests with synthetic data and mocked provider calls.

## Design

- app.py manages profile forms, history, chat, memory edits and the simulated specialist queue. store.py seeds families once and scopes queries to the selected account.
- agent.py runs a LangGraph decision loop. LangChain binds tool schemas discovered from a separate FastMCP process over stdio. Each turn supplies trusted owner and turn IDs to the process. The model chooses one action per iteration based on the accumulated observations. A saved plan ends the turn. A rejected draft returns to the decision loop. The test switch corrupts the first draft only.
- server.py exposes the catalogue, profile, history, feedback, preference, milestone, plan and case tools. Plan validation and persistence share a tool to prevent unchecked saves. Replayed event writes use turn-specific keys.
- Each session uses an account-scoped SQLite checkpoint. Human review creates a case before interrupting. The portal resumes the same thread using Command. There is no external clinician or notification service.
- Working memory includes the checkpointed child profile, current tool observations and up to six recent messages. SQLite stores structured restrictions and episodic events. Preferences use editable SQLite records synchronized to per-family Mem0/Qdrant on live recall. Local fallback is visible in the trace. Procedure and safety rules live in code and prompts.
- Active preference edits do not erase chat, checkpoints, feedback or old vector history. New conversation changes the active thread while keeping family records. Local runtime files are in local/ and excluded from Git.
- The project is a prototype. Local rules and model classification cannot reliably detect emergencies. The small vegetarian catalogue has simplified ingredient tags and no certification, clinical review or nutritional validation. It cannot establish allergen safety. Check the profile explicitly. Only a subset of age checkpoints and examples are included. Do not use for medical decisions.

## Reference material

Selected milestone examples are paraphrased from [CDC developmental milestones](https://www.cdc.gov/act-early/milestones/). See [CDC choking hazards](https://www.cdc.gov/infant-toddler-nutrition/foods-and-drinks/choking-hazards.html) for food preparation considerations. The meals and activities are illustrative prototype data.
