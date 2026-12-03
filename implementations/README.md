# Registered implementations

Each directory here is an implementation that runs the cases and reports its results:

```
implementations/<name>/implementation.json   what it is, where it lives, the levels it claims
implementations/<name>/results.jsonl         what it read and wrote, as conformance/check.mjs reads them
```

To register yours:

1. Run every case with your implementation and write `results.jsonl` (`schema/result.schema.json`): a line
   per codec saying whether you made it, refused it, or do not support it, and a line per case with what you
   read or wrote in `got`, or `null` when refused. Leave out what you do not run.
2. Check it: `node conformance/check.mjs implementations/<name>/results.jsonl --claims implementations/<name>/implementation.json`.
3. Open a pull request adding the directory. CI checks every claim again, and re-checks all registered
   implementations whenever cases change.

Claim the levels the checker reports, or lower ones. A level is a scope: an implementation that only reads, or
reads only what it writes, is conformant at its level.
