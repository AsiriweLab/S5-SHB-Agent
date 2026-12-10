# S5-SHB Agent

**Society 5.0 enabled Multi-model Agentic Blockchain Framework for Smart Home**

S5-SHB Agent is a research framework for smart home governance. It combines an adaptive proof-of-work ledger with multi-agent LLM orchestration. It has ten specialized agents, a multi-model LLM router, a four-stage conflict resolution cascade, a four-tier governance model based on Society 5.0 principles, and a firmware-level emergency scanner.

This README describes release **v0.1.1**. The files under `engine/`, `web/` and `frontend/` are the same as in v0.1.0. Release v0.1.1 adds the evaluation package (`evaluation/`) and corrects this README. Some features are in the code but are not active in the running system. Please read [Known limitations](#known-limitations) before you rely on a feature.

## Key Features

- **Adaptive PoW ledger.** Mining difficulty follows the recent transaction volume over a sliding window of blocks. Agent transactions are signed with Ed25519, and blocks are hash-linked. Telemetry records are anchored on the ledger through Merkle roots.
- **Ten agents, several models.** Seven LLM domain agents cover safety, health, security, privacy, energy, climate and maintenance. Three more agents handle natural-language understanding, anomaly detection and arbitration. A router assigns models from four providers (Gemini, OpenAI, Anthropic, Ollama). It applies a capability-tier floor to the safety and health agents. The anomaly agent uses machine-learning models, not an LLM.
- **Four-stage conflict resolution.** The stages are safety override, LLM arbitration, ML-based outcome scoring and priority fallback. The scoring stage works once its scorer has been trained. The cascade runs in the simulation orchestrator's cycle, in the default arbitration mode.
- **Four-tier governance model.** Resident preferences sit in three adjustable tiers and one locked tier. The governance interface checks typed values and refuses changes to the locked keys. In this release, five of the 18 adjustable keys affect system behavior.
- **Firmware-level emergency scanner.** It checks smoke and gas readings against fixed thresholds and applies safety actions directly to devices. In this release it runs only when it is called through the device API or a scenario script.
- **Deployment modes.** The modes are simulation (with S5-HES-Agent), real devices (MQTT and HTTP adapters) and hybrid. The full orchestration cycle needs a running S5-HES-Agent simulation. The MQTT path was verified with a live broker, not with physical devices.
- **Evaluation package.** The `evaluation/` folder holds the scripts, stored results and recorded sessions behind the tables and figures of the accompanying article.

## Known limitations

These points describe v0.1.1 as released. We list them so that users do not assume more than the code does.

**Safety and governance**

- The orchestration loops do not call the emergency scanner. It is inactive in normal operation. When it is called through `GET /api/devices/emergencies`, it acts on the devices directly. It then records each emergency as an unsigned transaction.
- Five adjustable governance keys affect system behavior. They are the comfort-energy slider, the security-privacy slider, anomaly sensitivity, arbitration mode and the anomaly training window. The other 13 keys are stored and logged only.
- The two sliders change the agent priority table at once. Arbitration and the ledger's conflict check use the new priorities only after the session is saved and resumed. Anomaly sensitivity is not applied again when a session is resumed.
- Governance changes made through the interface are logged off-chain. They are not written to the ledger. The call that should record them fails, and only a warning is logged.
- The nine locked (tier 4) entries are declared values. The governance interface refuses to change them. The behavior they describe is fixed elsewhere in the code, with two exceptions. First, the router reads its safety-model tier floor from `engine/models.json`, which can be edited. It does not apply the floor to model assignments loaded from a saved session. Second, the minimum number of active detectors is not checked.
- The declared gas threshold of 50 ppm applies to carbon monoxide. Other gases have their own constants.
- Typed range and choice checks apply only to values entered through the governance interface. Values read from a saved preferences file are not checked again. A not-a-number value passes the range check. A boolean passes an integer rule. Rejected attempts are not logged.
- The arbitration modes `priority` and `ask_me` skip the arbitration cascade, including its safety override. In `ask_me` mode the user is not asked. All competing commands are submitted, and the ledger's priority check decides.
- The interactive NLU endpoint only reports recognized preferences. A scenario script applies them.

**Agents and models**

- The model calls of the seven domain agents run one after another. This is also true when the "Parallel" control is used.
- The Agent Monitor controls (Cycle, Parallel, Auto-run) run agent cycles without anomaly detection, arbitration and telemetry anchoring. The Parallel control repeats for the set duration, which is five minutes by default.
- A command that passes the ledger checks is executed on the device only if its confidence is at least the configured threshold (0.6 by default). Accepted commands below the threshold are recorded but not executed. Confidence values are not range-checked.
- Execution does not wait for the block. Where arbitration is skipped, an executed command is removed from the pending block if a higher-priority command for the same device arrives before the block is sealed. Such a command leaves no ledger transaction.
- A failed model call of a domain agent or of the arbitration agent produces no decision and no visible error. A model call can also block for a long time. One recorded call took about five hours before it failed.
- The model names in the release are out of date. See [Models](#models) below.
- The anomaly agent keeps a process-wide training counter. It is not reset between sessions.
- Arbitration removes competing proposals before the ledger's conflict check. The orchestrator does not log the removed proposals or the arbitration outcomes.
- The model router keeps its usage records in memory. These are the latency of each call and word-count estimates of its tokens and cost. The application does not write them to the off-chain store. The evaluation scripts do.

**Ledger and storage**

- The built-in chain validation recomputes each block's hash and checks the links between blocks. It does not check proof-of-work or re-verify signatures. Signatures are not part of the block hash. Agent keys are stored unencrypted (demo keys). The ledger does not protect against someone with access to the host.
- The telemetry loop and the agent loop are not synchronized. In an interactive session both can seal a block at the same time. This leaves two blocks with the same index, which can hold the same transactions. The chain is then reported as invalid.
- Only telemetry records are batched and anchored through Merkle roots. Agent reasoning is linked to its transaction by a hash. The other off-chain tables are not anchored.
- The off-chain records of a session are kept in one SQLite file on one node. There is no replication.

**Software engineering**

- The release has no automated tests and no continuous integration. The 39 scenarios are demonstrations.
- Python dependencies are declared with minimum versions and are not pinned. The package `requests` is imported but not declared. It is installed as a dependency of another package. The frontend is pinned by `package-lock.json`.
- The version strings inside the code (`engine/__init__.py`, `web/main.py`) still read 0.1.0, because those files are unchanged. The API title in `web/main.py` uses the project's earlier name, S5-ABC-HS Agent.
- The line `S5_HES_URL` in `engine/.env.example` is not read. Use the environment variable `S5_HES_AGENT_URL` (see below).

## Architecture

S5-SHB Agent has three layers:

1. **Control Plane.** FastAPI backend with REST and WebSocket APIs, Vue 3 dashboard, session management and the governance engine.
2. **Agent Intelligence.** Ten specialized agents, a multi-model LLM router with tier-constrained assignment, the four-stage conflict resolution cascade and the anomaly detection ensemble.
3. **Device & Data.** Device access through Model Context Protocol (MCP) tools, the adaptive PoW ledger with Ed25519 signatures and Merkle anchoring of telemetry, and SQLite off-chain storage.

## Quick Start

### Prerequisites

- Python 3.11+
- Node.js 20.19+ (or 22.12+). The frontend build tool needs this version.
- A Google Gemini API key. It is required, because the safety and health agents use Gemini models under every preset.
- Optional: OpenAI and Anthropic keys and a local Ollama server. The `anthropic`, `openai` and `paho-mqtt` Python packages are installed separately when needed.
- [S5-HES-Agent](https://github.com/AsiriweLab/S5-HES-Agent), the companion simulation engine, running at `http://localhost:8000`. It is required for simulated telemetry and for the full orchestration cycle.
- An MQTT broker such as Mosquitto, only for real-device mode with MQTT devices.

### Models

The presets in `engine/models.json` name the models that were current when the software was written:

- `gemini-2.0-flash` is the default for most agents. The provider has retired it. Its deprecation page lists 1 June 2026 as the shutdown date.
- According to the same page, requests to `gemini-2.5-pro` and `gemini-2.5-flash` are routed to newer models from 1 December 2026.

Before the first run, add the models you want to use to the `registry` section of `engine/models.json`, with their tier and provider. Then name them in the preset you use. The preset is `balanced` unless `GOVERNANCE_PRESET` is set in `engine/.env`. The `DEFAULT_MODEL` line in `engine/.env` does not change the models of the agents when the router is used. You can also give an agent a model at run time in the Governance view.

Two things cannot be changed through configuration. An agent without an assignment falls back to `gemini-2.0-flash`. The `max_privacy` preset leaves the safety and health agents without an assignment, because local models are below their tier floor.

We have not re-run the software with the provider's current models. Failed model calls are not shown in the interface. An agent whose calls fail produces no decisions.

### Start S5-HES-Agent first

S5-SHB-Agent takes its simulated device telemetry from S5-HES-Agent. Install and start S5-HES-Agent first by following [its README](https://github.com/AsiriweLab/S5-HES-Agent). By default S5-SHB-Agent expects it at `http://localhost:8000`. If it runs elsewhere, set the environment variable `S5_HES_AGENT_URL` before you start the backend. Without S5-HES-Agent, the orchestration cycle does not start. The simulated devices then keep their configured values and report that they are waiting for data.

### Backend Setup

```bash
# Install dependencies
pip install -e .

# Configure environment
cp engine/.env.example engine/.env
# Edit engine/.env to set your API keys

# Start the backend server
python -m web.main
```

### Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start development server
npm run dev
```

The application will be available at `http://localhost:5174` (frontend) and `http://localhost:8001` (API).

## API reference

While the backend is running, it serves an interactive reference of all REST routes. The reference is generated from the code.

- `http://localhost:8001/api/docs` (Swagger UI)
- `http://localhost:8001/api/redoc` (ReDoc)

The REST routes are grouped under `/api` in 16 routers: health, home, threats, chat, simulation, sessions, devices, blockchain, agents, nlu, anomaly, governance, offchain, audit, report and scenarios.

Five WebSocket channels push live updates: `/ws/telemetry`, `/ws/blockchain`, `/ws/agents`, `/ws/governance` and `/ws/scenarios`.

The 39 scenarios are listed by `GET /api/scenarios/` and run by `POST /api/scenarios/{scenario_id}/run`.

## Evaluation package

`evaluation/` contains the scripts, notebooks, stored results and the 18 recorded sessions used for the evaluation in the accompanying article. It also contains a script that recomputes the reported results. With these files you can regenerate the article's result table and data figures without any model call. See [evaluation/README.md](evaluation/README.md) for the environment, the steps, the map from each table and figure to its files, and a description of what the recorded sessions contain.

## Project Structure

```
S5-SHB-Agent/
  engine/                      Core Python engine
    adapters/                  Device adapters (HTTP, MQTT, Mock)
    agent.py                   SmartHomeAgent, the 7-role LLM agent
    anomaly_agent.py           Anomaly detection (4-model ensemble)
    arbitration_agent.py       Four-stage conflict resolution
    blockchain.py              Adaptive PoW blockchain
    config.py                  Central configuration
    devices.py                 HESDevice abstraction layer
    governance_contract.py     Four-tier preference validation
    mcp_server.py              FastMCP server (9 tools)
    model_router.py            Multi-provider LLM routing
    models.json                Model registry, tier constraints and presets
    offchain.py                SQLite off-chain persistence
    resident_preferences.py    Tier 1 to 4 governance
    scenarios.py               39 demonstration scenarios
    session_manager.py         File-based session CRUD
  web/                         FastAPI and WebSocket layer
    api/                       REST sub-routers
    core/                      Session lifecycle, orchestrator, state
    ws/                        5 WebSocket channels
  frontend/                    Vue 3 and TypeScript SPA
    src/
      views/                   11 dashboard views
      components/              Reusable UI components
      stores/                  Pinia state management
      services/                API client services
  evaluation/                  Evaluation scripts, results and recorded sessions
  publish_test.py              MQTT test utility
```

## Citation

If you use S5-SHB Agent in your research, please cite:

```bibtex
@misc{rangila2026s5shbagentsociety50,
      title={S5-SHB Agent: Society 5.0 enabled Multi-model Agentic Blockchain Framework for Smart Home}, 
      author={Janani Rangila and Akila Siriweera and Incheon Paik and Keitaro Naruse and Isuru Jayanada and Vishmika Devindi},
      year={2026},
      eprint={2603.05027},
      archivePrefix={arXiv},
      primaryClass={cs.AI},
      url={https://arxiv.org/abs/2603.05027}, 
}
```

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
