[agent-chemistry_experiment_500users_20261129-174436.xlsx](https://github.com/user-attachments/files/35572892/agent-chemistry_experiment_500users_20261129-174436.xlsx)# HotSwap: Flagsmith as the control plane for LLM model choice

> **Don't redeploy to change a model. Flip a flag, and let real measurements pick the flag.**

A multi-agent LLM app in which **Flagsmith decides which agent and which model serves every request**, and a **Flagsmith experiment chooses the better model** from real per-user measurements: **answer quality, latency, token use and error rate**.

## The problem

Modern AI products don't answer everything with one model. An **orchestrator** routes each question to a **specialised agent**, and each agent runs on an **underlying model**. That bottom layer is fragile and mostly chosen by guesswork:
<img width="1244" height="727" alt="image" src="https://github.com/user-attachments/assets/6a9fc875-b09f-4323-9279-b6671e425451" />

- **One model per agent is a single point of failure.** Every provider has outages. When the model is down, the agent is down.
- **Nobody knows which model is actually best.** Quality, latency and cost differ per model, and new models keep arriving.
- **Changing a model means a code change and a redeploy.**

## The solution
<img width="1470" height="956" alt="image" src="https://github.com/user-attachments/assets/9746d9b3-a945-416f-b49a-722fcd903b23" />

HotSwap moves model choice out of code and into Flagsmith.

The Real User dataset used for experiment:
[agent-chemistry_experiment_500users_20261129-174436.xlsx](https://github.com/user-attachments/files/35572902/agent-chemistry_experiment_500users_20261129-174436.xlsx)
