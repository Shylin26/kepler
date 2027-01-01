# Security Policy

## Reporting a vulnerability

Please do not open a public issue. Use "Report a vulnerability" under this repository's Security tab.
This is a small research project, so there is no guaranteed response time. Only `main` is maintained.

## What the sandbox does

Kepler executes code written by a language model. Each script runs in a `python:3.11-slim` Docker
container with networking disabled, a 512 MB memory limit, half a CPU and a time limit.

## What it does not do

Docker containers share a kernel, so this is not a strong isolation boundary. The container does not set
a non-root user, a process limit, dropped capabilities or a read-only filesystem.
Do not run Kepler on a machine or with inputs where a sandbox escape would be serious.

The default Neo4j password is for local development only. Set `NEO4J_PASSWORD` for anything else.
