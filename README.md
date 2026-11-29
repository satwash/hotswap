# HotSwap: Flagsmith as the control plane for LLM model choice

> **Don't redeploy to change a model. Flip a flag, and let real measurements pick the flag.**

A multi-agent LLM app in which **Flagsmith decides which agent and which model serves every request**, and a **Flagsmith experiment chooses the better model** from real per-user measurements: **answer quality, latency, token use and error rate**.

## The problem

Modern AI products don't answer everything with one model. An **orchestrator** routes each question to a **specialised agent**, and each agent runs on an **underlying model**. That bottom layer is fragile and mostly chosen by guesswork:

- **One model per agent is a single point of failure.** Every provider has outages. When the model is down, the agent is down.
- **Nobody knows which model is actually best.** Quality, latency and cost differ per model, and new models keep arriving.
- **Changing a model means a code change and a redeploy.**

## The solution

HotSwap moves model choice out of code and into Flagsmith.