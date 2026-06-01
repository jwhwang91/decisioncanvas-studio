# DecisionCanvas Studio — Canvas Workflow Architecture

This document supplements the README with implementation boundaries.

## Editor vs Runtime

The canvas editor creates and validates a workflow project. It does not directly execute arbitrary Python, provider calls, or external actions in the browser. Runtime execution is controlled by the backend and remains constrained to supported nodes/templates until the generic executor is implemented.

## Resource Packaging

A workflow definition references prompt, knowledge, policy, schema, and UI resources relative to its template/project root. This converts a visually authored graph into a portable domain workflow project.

## Typed Port Rule

Every data connection has a source and target type. Control edges must use Control ports only. Static graph loops are rejected; scheduled monitoring is expressed as runtime configuration rather than a raw circular connection.

## Reference Runtime Boundary

The current reference executor supports the ICT Trading manual setup import gate. A canvas can be edited and saved, but newly added nodes are not automatically arbitrary runtime code until block executors are implemented and approved.
