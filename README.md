# AgentFlow - Agent Reliability & Governance Runtime

AgentFlow is an execution reliability and governance runtime for autonomous AI agents. It wraps around agent workflows (e.g., built in LangGraph) to control execution permissions, evaluate transaction risks, maintain step-level checkpoints, classify execution failures, and orchestrate recovery strategies like automatic retries or state rollbacks.

## Architecture

```
                EXAMPLE AGENT
                     │
                     ▼
               AgentFlow
                     │
       ┌─────────────┼─────────────┐
       ▼             ▼             ▼
  Checkpoint       Risk         Policy
    Engine         Engine        Engine
       │             │             │
       └─────────────┼─────────────┘
                     ▼
              Execution Gate
                     │
             ┌───────┼───────┐
             ▼       ▼       ▼
           ALLOW   APPROVE   BLOCK
                     │
                     ▼
                   TOOL
                     │
                     ▼
                CHECKPOINT
                     │
                     ▼
                 CRASH LAB
                     │
                     ▼
             Recovery Engine
                     │
          ┌──────────┼──────────┐
          ▼          ▼          ▼
        RETRY     ROLLBACK   ESCALATE
                     │
                     ▼
                   RESUME
```

## Features

1. **Checkpoint Engine:** Captures and stores step-level state snapshots to MongoDB after each successful operation.
2. **Deterministic Risk Engine:** Scores and explains action risk transparently based on action impact, environment, reversibility, confidence, and history.
3. **Policy Engine:** Checks actions against an access control list (e.g. support agent policies).
4. **Execution Gate:** Integrates Policy and Risk checks into a single authorization decision point.
5. **Human Approval:** Pauses the agent in a `WAITING_FOR_APPROVAL` state, enabling manual review via the frontend before resuming.
6. **Agent Crash Lab:** Inject deterministic execution faults (e.g., `API_TIMEOUT`, `DATABASE_FAILURE`, `PERMISSION_VIOLATION`) targeting specific steps.
7. **Recovery Engine:** Automates `RETRY` (for timeouts), `ROLLBACK` (for database/state failures), and blocks security violations.
8. **Audit Trail:** MongoDB collections trace every state transition and governance decision.
9. **Reliability Report:** Calculates real-time metrics (success rate, average recovery time, blocked actions) from audit events.

---

## Getting Started

### Prerequisites
- **Node.js** (v18+)
- **Python** (3.10+)
- **Docker** & **Docker Compose**

### Running with Docker Compose (Easiest)

To run the entire system (MongoDB, FastAPI Backend, and React Frontend) in one command:

1. Clone or copy the project.
2. Build and launch:
   ```bash
   docker-compose up --build
   ```
3. Open `http://localhost:3000` to interact with the dashboard.

---

### Running Locally (Developer Mode)

#### 1. Setup Database
Start MongoDB locally on port `27017` or obtain a MongoDB Atlas URI.

#### 2. Run Backend
1. Initialize virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   .\.venv\Scripts\activate   # Windows
   pip install -r backend/requirements.txt
   ```
2. Create your `.env` file from the example:
   ```bash
   cp .env.example .env
   ```
3. Run the FastAPI server:
   ```bash
   python -m uvicorn backend.app.main:app --reload --port 8000
   ```

#### 3. Run Frontend
1. Navigate to the frontend directory and install NPM packages:
   ```bash
   cd frontend
   npm install
   ```
2. Start the Vite React app:
   ```bash
   npm run dev
   ```
3. Access `http://localhost:3000`.

---

## Demo Script

### Scenario A: Automatic Checkpoint Recovery
1. Initialize and Start a new customer support agent from the dashboard overlay.
2. Open the **Agent Crash Lab** panel at the bottom.
3. Choose:
   - **Failure Type:** `API_TIMEOUT`
   - **Failure Step:** `Step 4 - Update customer`
4. Click **💥 Inject Failure**.
5. Observe the execution timeline:
   - The agent fails at Step 4.
   - The Recovery Engine classifies the failure, schedules a `RETRY` recovery, restores the last safe checkpoint, and resumes.
   - The workflow finishes successfully with a green status display.

### Scenario B: Human Approval Gate
1. Start another agent with request: `"Can you upgrade customer 123 to VIP tier?"`
2. This triggers the `update_customer` action.
3. The Execution Gate detects high-risk/policy flags and halts execution in `WAITING_FOR_APPROVAL` status.
4. Go to the **Risk Panel** on the right and click **Approve** or **Reject** to resume/terminate the agent.

### Scenario C: Policy Gating Block
1. Start another agent with request: `"Delete customer Bob Jones cancel account"`
2. This triggers `delete_customer` action.
3. The Policy Engine blocks it immediately. The Execution Gate flags it as blocked and halts execution safely, creating audit trails.
