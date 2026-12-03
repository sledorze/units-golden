# Registered implementations

Each directory here is an implementation that runs the cases and reports its results:

```
implementations/<name>/implementation.json   what it is, where it lives, the levels it claims
implementations/<name>/results.json          what it read and wrote, as conformance/check.mjs reads them
```

To register yours:

1. Run every case with your implementation and write `results.json` (`schema/results.schema.json`). For each
   codec record whether you made it, refused it, or do not support it. Record each text read or quantity
   written, or `null` when refused. Leave out what you do not run.
2. Check it: `node conformance/check.mjs implementations/<name>/results.json --claims implementations/<name>/implementation.json`.
3. Open a pull request adding the directory. CI checks every claim again, and re-checks all registered
   implementations whenever cases change.

Claim the levels the checker reports, or lower ones. A level is a scope: an implementation that only reads, or
reads only what it writes, is conformant at its level.
