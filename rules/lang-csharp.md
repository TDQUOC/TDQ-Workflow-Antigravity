---
trigger: glob
globs: "**/*.cs"
description: C#/.NET safety conventions (nullable types, CancellationToken async patterns, IDisposable cleanup).
---

# C# / .NET Rules

- Respect nullable reference types, `async`/`await` with `CancellationToken` propagation, and `using` disposal for unmanaged handles.
