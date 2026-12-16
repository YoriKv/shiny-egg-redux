"""What Level > Statistics and the Validation dock show of a reading: the
level's reading joined with the counts landed, its own findings, and each
stage it is played in with that stage's. Qt-free; ``docs/editor/statistics.md``
is the design.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import partial

from shiny_egg.findings import (
    Finding,
    Place,
    Severity,
    budget_findings,
    level_findings,
    ordered,
    tally,
)
from shiny_egg.level_stats import Measure
from shiny_egg.nicknames import Nicknames, level_name, short_name
from shiny_egg.stage_stats import Reading, StageStats
from shiny_egg.stages import StageMap


@dataclass(frozen=True)
class StageReport:
    """A stage the level is played in, its levels named as that stage's,
    and its findings."""

    stats: StageStats
    name: Callable[[int], str]
    findings: tuple[Finding, ...]


@dataclass(frozen=True)
class LevelReport:
    """A reading as shown: joined with the counts landed, why the others
    failed, the level's own findings worst first, each stage's, and how many
    of each severity there are in all. ``name`` names a level as the tabs
    do."""

    reading: Reading
    failures: Mapping[int, str]
    name: Callable[[int], str]
    said: tuple[Finding, ...]
    stages: tuple[StageReport, ...]
    tally: dict[Severity, int]

    @property
    def own_list(self) -> bool:
        """The level's own findings are listed: a level in a stage has a
        list of its own only when it has findings; the stage's follows."""
        return bool(self.said) or not self.stages


def compose(
    reading: Reading,
    measures: Mapping[int, Measure],
    failures: Mapping[int, str],
    stage_map: StageMap,
    nicknames: Nicknames,
) -> LevelReport:
    """``reading`` with the ``measures`` landed, ``failures`` the levels whose
    count failed and why."""
    joined = reading.joined(measures)

    def name(level: int) -> str:
        return short_name(stage_map, nicknames, level)

    level = joined.level_id
    said = budget_findings(level, joined.budget, name, joined.unpriced)
    if level in failures:
        said.append(
            Finding(
                Severity.NOTE,
                "Coins",
                f"not counted: {failures[level]}",
                (Place(level),),
            )
        )
    if not joined.stages:
        # A level in no stage: what is found of it alone.
        said += level_findings(joined.level, name)
    stages = []
    for stats in joined.stage_stats():
        named = partial(level_name, stats.stage, nicknames)
        stages.append(StageReport(stats, named, tuple(stats.findings(named, failures))))
    said = tuple(ordered(said))
    return LevelReport(
        joined,
        failures,
        name,
        said,
        tuple(stages),
        # Counted over everything found, shown or not.
        tally([*said, *(found for stage in stages for found in stage.findings)]),
    )
