"""Agent data shared by the brand generator and the sync test (standard library only).

Mirrors agents/*.md and the catalog in rules/agentes.md; tests/test_brand_agents.py
fails if name, model, tools or the guard drift apart.
"""

# name, role (English copy), model, tools, writes (None = no Edit/Write; else the scope of
# the role, not a guarantee), guard (None = no hooks:, "bash" = guarded Bash,
# "write" = guarded Write/Edit, without Bash)
# Classified by tools, not by guarantee: the guard is a heuristic, not a sandbox.
AGENTS = [
    ("heimdall", "Maps an unfamiliar repo or area", "haiku", "Read, Grep, Glob", None, None),
    ("hermes", "Checks official docs and libraries", "sonnet", "WebSearch, WebFetch, Read, Grep, Glob", None, None),
    ("atlas", "Plans and designs the change", "claude-fable-5-2", "Read, Grep, Glob, Write", "plan", "write"),
    ("sindri", "Implements one unit of work", "sonnet", "Read, Edit, Write, Grep, Glob, Bash", "code and its tests", None),
    ("anubis", "Runs and extends the tests", "sonnet", "Read, Grep, Glob, Bash, Edit, Write", "tests", "bash"),
    ("salomon", "Reviews the diff, independently", "opus", "Read, Grep, Glob, Bash", None, "bash"),
    ("hector", "Reviews the diff for security", "opus", "Read, Grep, Glob, Bash", None, "bash"),
    ("sherlock", "Finds the root cause of a failure", "opus", "Read, Grep, Glob, Bash", None, "bash"),
    ("shakespeare", "Keeps the project docs current", "sonnet", "Read, Grep, Glob, Edit, Write", "docs", "write"),
]
