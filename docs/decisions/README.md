# Decisions

One short file per decision, numbered in order: `0001-short-title.md`. About 10 lines:

```
# 1. Short title

Context: what was true, and what problem it caused.
Decision: what we do now, in one or two sentences.
Rejected: the best alternative, and why not.
```

A decision that changes gets a new file that names the old one; the old file stays.

## To write

- [ ] Layers by responsibility
- [ ] Dependency direction (agent above services)
- [ ] SQL stays inside services; a repository layer is deferred
- [ ] `answer.py` split by responsibility
- [ ] Routes split by admin page
- [ ] No behavior change during the move
