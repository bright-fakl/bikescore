"""Rule set management + decision-DSL analysis commands (Phase 30d/30e).

``list``/``show``/``export``/``reset`` manage the scenario-driven effective
rulesets; ``validate``/``contexts``/``shadow``/``coverage``/``trace``/``simulate``
are the analysis surface over the canonical decision engine (design-review A.7).
"""

from __future__ import annotations

import json as _json
from pathlib import Path

import typer

app = typer.Typer(help="Manage and analyze stage rule sets (stress, classification).")

# ruleset name -> (stage namespace, default-ruleset loader)
_RULESETS: dict[str, tuple[str, str]] = {
    "stress_segment": ("stress", "default_segment_stress_rules"),
    "stress_intersection": ("stress", "default_intersection_stress_rules"),
}


def _resolve(city: str | None) -> Path:
    from bikescore_app.bna.cli import resolve_city_dir
    return resolve_city_dir(city)


def _default_ruleset(ruleset_name: str):
    _stage, loader_name = _RULESETS[ruleset_name]
    module_name = {
        "stress_segment": "bikescore.rules.stress_segment",
        "stress_intersection": "bikescore.rules.stress_intersection",
    }[ruleset_name]
    import importlib
    module = importlib.import_module(module_name)
    return getattr(module, loader_name)()


def _get_ruleset(city_dir: Path, ruleset_name: str):
    """Return (Decision, is_custom) for the effective config."""
    from bikescore_app.bna.config_resolver import effective_ruleset

    if ruleset_name not in _RULESETS:
        raise typer.BadParameter(
            f"Unknown ruleset {ruleset_name!r}. Known: {', '.join(sorted(_RULESETS))}"
        )
    return effective_ruleset(city_dir, ruleset_name)


def _catalog(ruleset_name: str):
    from bikescore.rules import catalog_for
    return catalog_for(ruleset_name)


def _rule_variables(city_dir, ruleset_name: str) -> dict:
    """Variables visible to a ruleset's stage, for static analysis (simulate/etc.).

    Merges user-defined ``config.variables`` with the stage-provided variables (e.g.
    ``city_default_speed``) resolved from the city's effective config. Supplying these
    lets the analysis evaluate rulesets that reference ``$var:`` placeholders in their
    ``set:`` outputs; a variable resolving to None is harmlessly skipped by the engine's
    null-injection guard, so cities without the value still avoid a VarResolutionError.
    """
    from bikescore_app.bna.config_resolver import resolve_config
    from bikescore_app.bna.pipeline_registry import stage_rule_variables

    config, _ = resolve_config(city_dir)
    variables = dict(config.variables)
    stage_name = _RULESETS[ruleset_name][0]
    variables.update(stage_rule_variables(stage_name, config))
    return variables


@app.command("list")
def rules_list(
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """List known rule sets and whether they are customised in the workspace."""
    city_dir = _resolve(city)
    rows = []
    for name, (stage, _) in _RULESETS.items():
        _, is_custom = _get_ruleset(city_dir, name)
        rows.append({"name": name, "stage": stage, "custom": is_custom})

    if json_out:
        typer.echo(_json.dumps(rows))
        return

    typer.echo(f"{'NAME':<22} {'STAGE':<10} SOURCE")
    typer.echo("-" * 45)
    for row in rows:
        source = "scenario" if row["custom"] else "default"
        typer.echo(f"{row['name']:<22} {row['stage']:<10} {source}")


@app.command("show")
def rules_show(
    ruleset_name: str = typer.Argument(..., help="Ruleset name."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Print the active ruleset (workspace override or built-in default) as YAML."""
    city_dir = _resolve(city)
    ruleset, is_custom = _get_ruleset(city_dir, ruleset_name)
    typer.echo(f"# source: {'scenario' if is_custom else 'default'}")
    typer.echo(ruleset.to_yaml(), nl=False)


@app.command("export")
def rules_export(
    ruleset_name: str = typer.Argument(..., help="Ruleset name."),
    output: Path | None = typer.Option(None, "--output", help="Write to this file (default: stdout)."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Export the active ruleset to a YAML file (or stdout)."""
    city_dir = _resolve(city)
    ruleset, _ = _get_ruleset(city_dir, ruleset_name)
    if output is None:
        typer.echo(ruleset.to_yaml(), nl=False)
        return
    ruleset.save_yaml(output)
    typer.echo(f"Exported {ruleset_name} -> {output}")


# ── Analysis: static validation ──────────────────────────────────────────────

@app.command("validate")
def rules_validate(
    target: str = typer.Argument(..., help="Ruleset name OR a YAML file to validate."),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """Statically validate a ruleset (catalog-aware): unknown fields, op/type
    mismatches, enum-domain typos, duplicate ids, unresolved placeholders."""
    import yaml
    from bikescore.decision import load_decision

    from bikescore_app.bna.decision_analysis import validate_decision

    path = Path(target)
    if path.exists():
        try:
            decision = load_decision(yaml.safe_load(path.read_text(encoding="utf-8")))
        except Exception as exc:
            typer.echo(f"ERROR parse: {exc}", err=True)
            raise typer.Exit(1)
        catalog = None
        name = target
    elif target in _RULESETS:
        decision, _ = _get_ruleset(_resolve(city), target)
        catalog = _catalog(target)
        name = target
    else:
        raise typer.BadParameter(
            f"{target!r} is neither a file nor a known ruleset "
            f"({', '.join(sorted(_RULESETS))})"
        )

    issues = validate_decision(decision, catalog)
    if json_out:
        typer.echo(_json.dumps([
            {"severity": i.severity, "code": i.code, "message": i.message, "rule": i.rule_id}
            for i in issues
        ]))
    else:
        if not issues:
            typer.echo(f"OK: {name}")
        for i in issues:
            typer.echo(str(i), err=(i.severity == "error"))
    if any(i.severity == "error" for i in issues):
        raise typer.Exit(1)


# ── Analysis: unique decision contexts ───────────────────────────────────────

@app.command("contexts")
def rules_contexts(
    ruleset_name: str = typer.Argument(..., help="Ruleset name."),
    output: str | None = typer.Option(None, "--output", help="Restrict to one output column."),
    pass_name: str | None = typer.Option(None, "--pass", help="Analyze a specific pass."),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """Enumerate the exact, finite unique decision contexts the rules distinguish
    and the decision in each (continuous fields binned at their thresholds)."""
    from bikescore_app.bna.decision_analysis import unique_contexts

    decision, _ = _get_ruleset(_resolve(city), ruleset_name)
    catalog = _catalog(ruleset_name)
    try:
        ct = unique_contexts(
            decision, catalog, pass_name=pass_name,
            outputs=[output] if output else None,
        )
    except ValueError as exc:
        typer.echo(f"ERROR: {exc}", err=True)
        raise typer.Exit(1)

    if json_out:
        typer.echo(_json.dumps({
            "fields": ct.fields, "outputs": ct.outputs,
            "n_cells": ct.n_cells, "n_contexts": len(ct.rows),
            "groups": ct.grouped(),
        }, default=str))
        return

    typer.echo(f"fields: {', '.join(f'{f}({ct.n_cells[f]})' for f in ct.fields)}")
    typer.echo(f"{len(ct.rows)} unique contexts → outputs {ct.outputs}")
    typer.echo("-" * 50)
    for g in sorted(ct.grouped(), key=lambda g: -g["contexts"]):
        typer.echo(f"{g['outputs']}  ({g['contexts']} cells)")


# ── Analysis: shadowing / exhaustiveness ─────────────────────────────────────

@app.command("shadow")
def rules_shadow(
    ruleset_name: str = typer.Argument(..., help="Ruleset name."),
    pass_name: str | None = typer.Option(None, "--pass", help="Analyze a specific pass."),
    output: str | None = typer.Option(None, "--output", help="Restrict exhaustiveness to one output."),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """Report unreachable (shadowed) rules and non-exhaustive (missing-default) outputs."""
    from bikescore_app.bna.decision_analysis import check_exhaustive, find_unreachable

    decision, _ = _get_ruleset(_resolve(city), ruleset_name)
    catalog = _catalog(ruleset_name)
    issues = find_unreachable(decision)
    try:
        issues += check_exhaustive(
            decision, catalog, pass_name=pass_name,
            outputs=[output] if output else None,
        )
    except ValueError as exc:
        typer.echo(f"WARN exhaustiveness skipped: {exc}", err=True)

    if json_out:
        typer.echo(_json.dumps([
            {"severity": i.severity, "code": i.code, "message": i.message, "rule": i.rule_id}
            for i in issues
        ]))
        return
    if not issues:
        typer.echo(f"OK: {ruleset_name} — no shadowing, exhaustive")
    for i in issues:
        typer.echo(str(i))


# ── Analysis: coverage over a dataset ────────────────────────────────────────

@app.command("coverage")
def rules_coverage(
    ruleset_name: str = typer.Argument(..., help="Ruleset name."),
    data: Path = typer.Option(..., "--data", help="Feature parquet to tally over."),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """Tally winning rules over a dataset; flag never-fired authored rules."""
    import pandas as pd

    from bikescore_app.bna.decision_analysis import coverage

    decision, _ = _get_ruleset(_resolve(city), ruleset_name)
    catalog = _catalog(ruleset_name)
    df = pd.read_parquet(data)
    report = coverage(decision, df, catalog)

    if json_out:
        typer.echo(_json.dumps({
            "total_rows": report.total_rows,
            "counts": report.counts(),
            "never_fired": report.never_fired,
        }))
        return
    typer.echo(f"rows: {report.total_rows}")
    for rid, n in sorted(report.counts().items(), key=lambda kv: -kv[1]):
        typer.echo(f"  {n:>8}  {rid}")
    if report.never_fired:
        typer.echo(f"never fired ({len(report.never_fired)}): {', '.join(report.never_fired)}")


# ── Analysis: per-feature trace ──────────────────────────────────────────────

@app.command("trace")
def rules_trace(
    ruleset_name: str = typer.Argument(..., help="Ruleset name."),
    data: Path = typer.Option(..., "--data", help="Feature parquet."),
    row: int = typer.Option(0, "--row", help="Positional row to trace."),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """Trace one feature: each clause ✓/✗ and the winning rule per pass."""
    import pandas as pd

    from bikescore_app.bna.decision_analysis import trace

    decision, _ = _get_ruleset(_resolve(city), ruleset_name)
    catalog = _catalog(ruleset_name)
    df = pd.read_parquet(data)
    idx = df.index[row]
    ft = trace(decision, df, catalog, index=idx)

    if json_out:
        typer.echo(_json.dumps({
            "index": str(idx),
            "passes": [
                {"name": p.name,
                 "produced": p.produced,
                 "rules": [
                     {"id": r.id, "matched": r.matched, "won": r.won,
                      "clauses": [
                          {"field": c.field, "op": c.op, "value": c.value,
                           "actual": c.actual, "ok": c.ok} for c in r.clauses]}
                     for r in p.rules if r.matched]}
                for p in ft.passes
            ],
        }, default=str))
        return
    typer.echo(f"trace row {row} (index {idx})")
    for p in ft.passes:
        typer.echo(f"== pass {p.name} ==")
        for r in p.rules:
            if r.matched:
                typer.echo(f"  MATCH {r.id}  won={r.won}")
        if p.default_won:
            typer.echo(f"  default → {p.default_won}")
        typer.echo(f"  produced: {p.produced}")


# ── Analysis: simulate a rule change ─────────────────────────────────────────

@app.command("simulate")
def rules_simulate(
    ruleset_name: str = typer.Argument(..., help="Ruleset name (the 'before' version)."),
    against: Path = typer.Option(..., "--against", help="YAML of the 'after' ruleset version."),
    output: str | None = typer.Option(None, "--output", help="Restrict to one output column."),
    pass_name: str | None = typer.Option(None, "--pass", help="Analyze a specific pass."),
    city: str | None = typer.Option(None, "--city"),
    json_out: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """Diff the active ruleset against another version over the cell partition."""
    import yaml
    from bikescore.decision import load_decision

    from bikescore_app.bna.decision_analysis import simulate

    city_dir = _resolve(city)
    before, _ = _get_ruleset(city_dir, ruleset_name)
    after = load_decision(yaml.safe_load(against.read_text(encoding="utf-8")))
    catalog = _catalog(ruleset_name)
    variables = _rule_variables(city_dir, ruleset_name)
    try:
        rep = simulate(
            before, after, catalog, pass_name=pass_name,
            outputs=[output] if output else None,
            variables=variables,
        )
    except ValueError as exc:
        typer.echo(f"ERROR: {exc}", err=True)
        raise typer.Exit(1)

    if json_out:
        typer.echo(_json.dumps({
            "outputs": rep.outputs, "n_contexts": rep.n_contexts,
            "changed": [{"labels": d.labels, "before": d.a, "after": d.b} for d in rep.diffs],
        }, default=str))
        return
    typer.echo(f"{len(rep.diffs)} of {rep.n_contexts} context cells change")
    for d in rep.diffs[:50]:
        typer.echo(f"  {d.labels}  {d.a} → {d.b}")


@app.command("reset")
def rules_reset(
    ruleset_name: str = typer.Argument(..., help="Ruleset name."),
    city: str | None = typer.Option(None, "--city"),
) -> None:
    """Rulesets are scenario-managed now — edit/remove the scenario that sets them."""
    if ruleset_name not in _RULESETS:
        raise typer.BadParameter(
            f"Unknown ruleset {ruleset_name!r}. Known: {', '.join(sorted(_RULESETS))}"
        )
    typer.echo(
        "Rulesets are managed via the scenario library now. To revert "
        f"{ruleset_name!r} to defaults, drop the scenario that overrides it from the "
        "city's scenario (bikescore scenario apply / scenario list)."
    )
