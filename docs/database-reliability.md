# Database Reliability Experiment

## Problem

During integration testing, PostgreSQL connections intermittently
terminated while processing authentication and session queries.

These failures caused HTTP 500 responses from the evaluation
token and profile endpoints.

## Environment

- FastAPI
- Python 3.12
- Psycopg 3
- Neon PostgreSQL
- Ubuntu WSL2
- Local development environment

## Investigation

Three connection configurations were benchmarked using
20 sequential database requests per configuration.

| Metric | Direct | Neon Pooling | Neon + Application Pool |
|---|---:|---:|---:|
| Average latency | 894 ms | 1588 ms | 359 ms |
| Median latency | 787 ms | 690 ms | 293 ms |
| Fastest | 724 ms | 678 ms | 285 ms |
| Slowest | 2373 ms | 15691 ms | 1062 ms |
| Successful requests | 20/20 | 18/20 | 20/20 |

Latency statistics include successful requests only.

## Changes

- Enabled the Neon pooled endpoint.
- Implemented application-level Psycopg connection pooling.
- Limited the pool to four connections per process.
- Added connection health checks.
- Added a bounded retry for eligible disconnected operations.
- Prevented automatic write retries when commit status is uncertain.

## Results

- Average benchmark latency decreased by 59.8% against
  the direct connection baseline.
- Median benchmark latency decreased by 62.8%.
- Three consecutive regression runs passed all 17 tests each.
- Two interrupted authentication reads recovered through retries.

## Limitations

The underlying connection termination cause remains unconfirmed.
The experiment used sequential development requests with a small
sample size. Production latency and concurrent traffic require
additional measurement.

These results are engineering benchmarks and are separate from
the official end-to-end AI agent evaluations.
