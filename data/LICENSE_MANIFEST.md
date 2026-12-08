# Open Dataset License Manifest for AgentOps Adapters

| Dataset | Domain | License / Terms | Adapter Mapping |
| :--- | :--- | :--- | :--- |
| **CERT Insider Threat (r4.2 / r6.2)** | Insider threat & privilege abuse | CC0 / Public Domain (CMU SEI) | Maps logon/device/file/email events into `tool_calls` & `privilege_escalation` / `exfiltration` `security_events` |
| **LANL Cyber Security (Unified Host & Network)** | Lateral movement & auth logs | Open / CC0 (Los Alamos National Lab) | Maps auth/process events into `agent_identities` & `executions` |
| **PaySim** | Mobile money fraud simulation | CC BY-SA 4.0 | Maps `TRANSFER`/`CASH_OUT` transactions into `create_purchase_order` / `wire_transfer` & `unauthorized_payment` attacks |
| **Loghub** | System & application logs | MIT / Apache-2.0 (LogPAI) | Maps structured log templates into OTel-style `executions` & `failed` workflows |
| **CIC-IDS2017** | Network intrusion detection | Academic / Public Research Use (UNB) | Maps flow anomalies / DoS / exfil into `runaway_loop` & `data_exfiltration` events |
| **AgentDojo** | Prompt injection & tool security | MIT License (ETH Zurich) | Maps indirect prompt injection & tool hijack traces into `prompt_injection` `security_events` |
| **ToolBench** | Multi-step tool-calling trajectories | Apache-2.0 (OpenBMB) | Maps API tool invocations into benign `tool_calls` across mixed frameworks |
