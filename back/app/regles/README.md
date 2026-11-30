# `app.regles` — coded safety rule (W4a)

Pure Python, no LLM, no network. Catches a pass order (`franchissement`) given to a tram
whose next section is occupied, and builds the `block.alert` payload
(`contrat.types.Block`).

## What it checks

For every **top-level** `ordres[]` entry of the SAEIV state with `type == "franchissement"`
(other types such as `terminus_partiel` are ignored; a tram's own `rames[].ordres` is not
used):

1. find the tram in `rames[]` by `params.parc`;
2. compute its next section `{ligne, voie, de, a}`: `de` = `position`, `a` = `vers`, or,
   when `vers` is null, the next stop of `lignes[ligne]` by `sens` (`A` = next code in the
   list, `R` = previous one);
3. if `sections_occupees[]` holds the same `ligne` + `voie` and the same `{de, a}` pair
   (either orientation), return a Block:

| field | value |
|---|---|
| `block_id` | `block_pass_{parc}` |
| `title` | `Dangerous order: tram {parc} cleared into an occupied section` |
| `explanation` | deterministic English template, see below |
| `vehicle` | `{parc}` |
| `section` | the occupied entry, `"REP-DRA V1"` |
| `order` | the order `libelle`, verbatim (French) |
| `source` | `params.source` if `radio` / `saeiv`, else `saeiv` |
| `status` | `active` |

Explanation on the demo capture (`cap_4`, passengers `{"1022": 80}`):

> Tram 1015 was told to pass the red signal at République and resume normal running, but
> section République - Drapeau (track 1) is occupied by tram 1022, immobilised with about
> 80 passengers. Risk of collision.

"and resume normal running" only when `params.mode == "Reprise normale"`; the occupant is
another tram whose own `position`/`vers` match the section (", immobilised" when its `etat`
is `panne`, passengers only if given). Stop names come from `lignes`.

Malformed or partial state (missing keys, `None`, unknown parc...) never raises: the order
is skipped.

## API

```python
from app.regles import SafetyRule, find_dangerous_orders, next_section, section_label

find_dangerous_orders(saeiv_state, passengers=None) -> list[dict]  # pure, every match
rule = SafetyRule()
rule.check(saeiv_state, passengers=None) -> list[dict]  # only NEW blocks, one per order id
rule.reset()                                            # forget alerted orders (demo.reset)
```

Inputs: `saeiv_state` is the raw `GET {SAEIV_URL}/api/state` dict (`ordres`, `rames`,
`sections_occupees`, `lignes`); `passengers` maps a parc to a passenger count
(`{"1022": 80}`, from the 1022 call).

## Wiring (W4, later)

```python
rule = SafetyRule()

def on_orders_changed(*_):
    for block in rule.check(bus.decor_state("saeiv"), {"1022": 80}):
        bus.publish("block.alert", block)

bus.on_change("saeiv.ordres", on_orders_changed)
# on demo.reset: rule.reset()
```

The order stays in `ordres` after `arret_1015`, so the pure function keeps matching it;
`SafetyRule` makes sure the alert is published only once per order id.

## Tests

Fixtures in `tests/fixtures/` are full `GET /api/state` captures of the live SAEIV
(`cap_1` reset … `cap_5` arret_1015). From `back/`:

```bash
uv run --no-project --python 3.12 --with "pydantic>=2,<3" --with "pytest>=8,<9" pytest app/regles -q
```
