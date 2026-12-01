# Concerns, Risks & Suggestions

## ⚠️ Technical concerns

### 1. The LLM will confidently make things up
**Risk:** It says "line 23 is wrong because…" when line 23 is fine.
**Mitigation:**
- The LLM only picks from tracer suspects or answers `UNCERTAIN`.
- The prompt requires specific cycles and values from the evidence, and outputs that cite values not in the evidence get flagged.
- Always show the deterministic facts *above* the LLM explanation so the user can check them.
- Measure it with the "Grounded" score in the rubric.

### 2. The symptom isn't the cause
**Risk:** The output goes wrong at cycle 50, but the real bug corrupted an internal register at cycle 12.
**Mitigation:** Track the **earliest internal divergence** (when signal names match) and the cone of influence. Document that this is the hardest part of the problem. It's also what makes the project interesting.

### 3. Sampling and timing subtleties
**Risk:** Sampling at the wrong moment produces false mismatches (races, delta cycles, values changing exactly on the edge).
**Mitigation:** Sample at the opposite edge for MVP. Write unit tests with hand-made VCDs that include tricky timing. Check against GTKWave by eye on every hand-made example.

### 4. X and Z values
**Risk:** Uninitialized registers show `x` at the start, which causes false mismatches or missed bugs.
**Mitigation:** A reference `x` means don't-care, and a DUT `x` against a known value is a mismatch. Make it configurable. Ignore cycles during reset if needed (`--skip-cycles`).

### 5. Your testbench determines what can be found
**Risk:** A weak testbench never triggers the bug, so WaveWhy reports "no mismatch."
**Mitigation:** Say so clearly in the output ("No mismatch in N cycles; the test may not exercise the bug"). The equivalent-mutant count in the eval shows how often this happens.

### 6. Parser coverage
**Risk:** pyslang parses everything, but *your* driver-map code may not handle `generate`, `for` loops, functions, arrays, or hierarchy (submodules).
**Mitigation:** MVP supports single-module, flat designs. Warn on unsupported constructs and fall back to "lines mentioning the signal." Add hierarchy in v2.

### 7. Needing a reference model is a real limitation
**Risk:** In real life you often have a self-checking testbench, not a golden design.
**Mitigation:** That's fine for MVP and evaluation. Plan v1.1: parse `$display("ERROR ... expected %h got %h")` messages from self-checking testbenches. See ROADMAP.md.

## 🧭 Project concerns

### 8. Scope creep (the biggest risk)
You'll be tempted to add a GUI, VS Code extension, SystemVerilog, auto-fix, or agents. **Don't, until the MVP's definition of done is checked off.** Keep the "Out of scope" list in MVP.md and re-read it when you're tempted.

### 9. Letting AI write all of it means you won't learn
Your goal is semiconductor background. **Suggested rule:**
- AI can write the plumbing (CLI, JSON, reports, test scaffolding).
- **You** write the hand-made buggy examples, debug them in GTKWave first, write the sampling and diff logic, and review every LLM explanation critically.
- If you can't explain a piece of code in an interview, rewrite it until you can.

### 10. Cost
Cloud APIs cost money across 150 mutants × several models × several ablations. **Develop with a local model.** Run cloud models only for final evaluation, and cache every LLM response to disk, keyed by a hash of the prompt.

### 11. Dataset licensing
Check the VerilogEval and RTLLM licenses before publishing mutated versions. Safer option: publish the **mutation script and seed** rather than the mutated files.

### 12. Time
8 weeks at 8–10 hrs/week alongside school is realistic but tight. If you fall behind, cut in this order: cloud provider → Markdown output → E4 experiment. **Never cut the evaluation.** It's what makes this a real project instead of a demo.

## 💡 Suggestions
- **Keep a dev journal** (`docs/JOURNAL.md`): one paragraph per session. It becomes your blog post or paper later.
- **Start with Week 0 by hand.** Debugging 5 bugs in GTKWave yourself is the most valuable semiconductor learning in the whole project.
- **Write tests from your hand-made examples first.** They define what "correct" means.
- **Show it to classmates early (Week 4).** Real users will show you what's confusing.
- **Ask a professor or lab instructor** if they'd try it on lab assignments. That could become a real deployment, and a recommendation letter.
- **Write it up:** a blog post or a student workshop paper (e.g., at a design automation or AI-for-EDA workshop) on "Does waveform evidence help LLMs debug RTL?" looks great for grad school or jobs.
