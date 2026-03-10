# Architecture

## Runtime Architecture

```mermaid
flowchart TD
    U[User / Client] --> API[FastAPI /chat]
    API --> P[Profile Enrichment]
    API --> I[Intent Classification]
    I -->|needs_retrieval=true| R[Chroma Retrieval]
    I -->|needs_retrieval=false| M[Memory Context]
    R --> PR[Prompt Builder]
    M --> PR
    P --> PR
    PR --> G[LLM Generation]
    G --> SE[Self-Eval Loop]
    SE --> MEM[Session Store]
    MEM --> OBS[Observability Metrics]
    OBS --> RESP[Structured API Response]
    RESP --> U
```

## Assessment Architecture

```mermaid
flowchart LR
    S[Scripted Histories JSON] --> H[Eval Harness]
    H --> A[Call /chat API per turn]
    A --> J[Gemini Judge Scoring]
    J --> CSV1[Turns CSV]
    H --> CSV2[Summary CSV]
    H --> MD[Markdown Report]
    CSV1 --> G[Gradio Dashboard]
    CSV2 --> G
    MD --> G
```

## Deployment Topology

```mermaid
flowchart TD
    subgraph App
      F[FastAPI Service]
      C[(Chroma Persist Dir)]
      S[(Session DB)]
      F --- C
      F --- S
    end

    subgraph Demo
      GD[Gradio Dashboard]
    end

    GD -->|HTTP| F
```
