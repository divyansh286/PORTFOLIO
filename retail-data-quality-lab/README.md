# Retail data quality & reporting lab

A reproducible Python + SQL case study demonstrating how a retail data operations team could ingest daily sales, quarantine invalid records, prevent duplicates and reconcile reporting totals. This AI-assisted portfolio implementation uses **entirely synthetic data**, not employer or customer information.

## Run (Python 3.10+)

No third-party dependencies.

```bash
cd retail-data-quality-lab
python -m unittest -v
python pipeline.py --output metrics.json
```

## Data flow

```mermaid
flowchart LR
    A[Synthetic sales batch] --> B[Schema and business rules]
    B -->|Valid| C[Deduplicate by event ID]
    B -->|Invalid| D[Quarantine with reason]
    C -->|Duplicate or conflict| D
    C -->|New event| E[SQLite sales fact]
    E --> F[SQL daily store aggregation]
    F --> G[Revenue and row reconciliation]
```

The load uses a transaction and a unique batch ID to make replay a no-op. Duplicate event IDs are distinguished from conflicting updates; the original accepted row is retained. Quarantine records preserve the original payload and rejection reason. Revenue is stored and aggregated in integer cents to avoid floating-point currency rounding errors.

## Recorded local results

| Test measure | Result |
|---|---:|
| Generated source rows | 1,150 |
| Accepted unique events | 1,000 |
| Duplicates quarantined | 100 |
| Invalid units quarantined | 25 |
| Missing keys quarantined | 25 |
| Daily store report groups | 28 |
| Expected and actual revenue | 1,062,500 cents each |
| Row and revenue reconciliation | Passed |
| Batch replay | 0 new rows |
| Automated unit tests | 5 passed |

See [metrics.json](metrics.json) for the machine-readable results. Tests cover reconciliation, replay, conflicting IDs, type/date validation and transaction rollback.

## Engineering trade-offs

SQLite makes the demonstration runnable on any laptop; it is not a benchmark for Snowflake or dbt. In a production implementation, the same principles could be extended with staging tables, dbt schema and business-rule tests, orchestration, durable batch metadata and alerting. The current lab intentionally does not claim production scale or cloud deployment. It assumes immutable sales events and treats corrections as exceptions rather than implementing an update policy.
