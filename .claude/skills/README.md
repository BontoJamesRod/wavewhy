# Project skills (Claude Code)

Claude Code loads every `SKILL.md` under `.claude/skills/` when it is opened in this repo.

## From superpowers (vendored)

Copied unmodified from [obra/superpowers](https://github.com/obra/superpowers) at commit
`22f0b46` (v7.0.2), MIT licence (`SUPERPOWERS-LICENSE`):

| Skill | Use it when |
|---|---|
| `test-driven-development` | writing any feature or bug fix: failing test first |
| `systematic-debugging` | any bug or test failure: root cause before fixes |
| `verification-before-completion` | before saying "done" / "passes": run it, read it |
| `receiving-code-review` | acting on review feedback: verify, don't just agree |

Not vendored, on purpose: `using-superpowers` (its "use a skill if there's a 1% chance"
bootstrap is louder than this project needs), `brainstorming` (runs a local web server),
`writing-plans`/`executing-plans`/`subagent-driven-development`/`requesting-code-review`/
`using-git-worktrees`/`finishing-a-development-branch` (built around git branches and
subagent fleets; this repo is not under git yet and the owner works in small steps).
For the full set, install the plugin instead: `/plugin install superpowers@claude-plugins-official`.

Inside the vendored files, references like `superpowers:test-driven-development` mean the
skill of the same name in this folder. `systematic-debugging/condition-based-waiting.md`
mentions a TypeScript example file that was not copied.

## WaveWhy's own

| Skill | Use it when |
|---|---|
| `ranking-change` | changing `tracer.py`/`replay.py` ranking or fixing a benchmark miss |
| `debug-verilog-with-wavewhy` | the owner's Verilog design fails and they want help |

Project rules in `CLAUDE.md` win over any skill (see "Working method" there).
