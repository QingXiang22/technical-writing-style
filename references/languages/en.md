# English style and Vale reference

English prose follows the [Google Developer Documentation Style Guide](https://developers.google.com/style) (vendored locally in `vale/styles/Google/`) plus our anti-defensive rules (`vale/styles/AntiDefensiveEN/`).

## 1. Core rules

1. **Lead with the claim or action**: put the main finding, recommendation, or instruction first. Keep one idea per sentence and one topic per paragraph.
2. **Prefer active voice and present tense**: name the actor when it matters. Use imperatives for procedural steps. In API or config references, state what the interface does.
3. **Put conditions before actions**: write `"When concurrency exceeds 500, increase pool_size"` rather than hiding the condition at the end.
4. **Use RFC 2119 / 8174 keywords precisely**: reserve ALL-CAPS keywords (`MUST` / `MUST NOT`, `SHOULD` / `SHOULD NOT`, and `MAY`) for normative requirements; use lowercase for ordinary prose.
5. **State scope positively**: write what the change, test, or document covers instead of listing hypothetical claims it does not make.
6. **Preserve precision and modality**: keep real qualifiers (`can`, `might`, `should`, `associated with`) when the evidence requires them. Remove stacked hedges (`may potentially`, `could possibly`).
7. **Keep technical tokens exact**: keep code identifiers and commands in code font. Preserve filenames, config keys, and UI labels in exact visible casing.

## 2. Vale configuration (`.vale.en.ini`)

English checks run `BasedOnStyles = Google, AntiDefensiveEN`:

- **Blocking (`error`, must reach `0`)**:
  - `AntiDefensiveEN.BoilerplateEN`: zero-information disclaimers, chatty filler, and throat-clearing (`for reference only`, `hope this helps`, `great question`, `let's dive into`, `it is worth noting that`, `to be clear,`).
  - `AntiDefensiveEN.StackedHedgingEN`: redundant stacked hedges (`may potentially`, `could possibly`, `might perhaps`, `somewhat limited`).
- **Review (`warning` / `suggestion`)**:
  - `AntiDefensiveEN.DefensiveFramingEN`: defensive negations (`this does not claim`, `we do not attempt to`, `this is not to say`, `this should not be taken to mean`). Convert to positive scope unless stating a real technical boundary.
  - `AntiDefensiveEN.EmbeddedListEN`: run-in enumerations with 4 or more comma-separated items (`A, B, C, and D`, skipping tables). Convert long embedded lists into bulleted or numbered lists for scannability; ordinary 3-item phrases (`A, B, and C`) do not trigger this warning.
  - `Google.*`: clarity, word choice, and excessive claims. It also covers passive voice and typography rules. Upstream Google typography rules (such as smart-quote punctuation and Latin abbreviations) are tuned to `warning` in `.vale.en.ini` so they inform review without blocking on formatting nits.

## 3. Running checks

```powershell
python "<SKILL_DIR>/scripts/writing_workflow.py" check --file "<draft.md>" --lang en
$draft | python "<SKILL_DIR>/scripts/writing_workflow.py" check --stdin --lang en
```

Direct Vale invocation from the skill root:

```powershell
vale --no-global --config .vale.en.ini "<draft.md>"
```
