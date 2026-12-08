# agents - Capabilities

`coworker_agents/<capability>/agent.py` with prompt templates in
`<capability>/prompts/`. Shared rules: `common/system.md`; base contract:
`base.py`. See `docs/agent-specifications.md`. When changing a prompt, bump its
`version` in the front matter and run `make evaluate`.
