"""Placeholder values left over from `rehearse init`."""

from __future__ import annotations

import re

from rehearse.checks.base import Check, CheckContext
from rehearse.models import Runbook, make_finding

# The fictional 555-0100 exchange is unassigned in real life, and the scaffold
# uses `+1-555-010-0000`. Matching `555-010` leaves the demo fixtures alone:
# their numbers are `+1-555-014-xxxx`.
BASE_PATTERNS = ("(replace)", "example.org", "example.com", "555-010")
EXTENDED_PATTERNS = ("(replace)", "TODO")
TODO_PATTERN = re.compile(r"(?<!\w)todo(?!\w)", re.IGNORECASE)


def _contains(value: str, pattern: str) -> bool:
    if pattern == "TODO":
        return TODO_PATTERN.search(value) is not None
    return pattern in value.casefold()


class PlaceholderCheck(Check):
    name = "placeholders"
    dimension = "completeness"

    def run(self, runbook: Runbook, ctx: CheckContext) -> list:
        hits: list[tuple[str, str, str, str]] = []
        for contact_index, contact in enumerate(runbook.contacts):
            fields = [("name", contact.name), ("role", contact.role), ("email", contact.email)]
            if contact.phone:
                fields.append(("phone", contact.phone))
            for field, value in fields:
                patterns = EXTENDED_PATTERNS if field == "role" else BASE_PATTERNS + ("TODO",)
                path = f"contacts[{contact_index}].{field}"
                self._collect(hits, contact.name, path, value, patterns)
        owner_fields = [("name", runbook.owner.name), ("email", runbook.owner.email)]
        if runbook.owner.team:
            owner_fields.append(("team", runbook.owner.team))
        for field, value in owner_fields:
            patterns = EXTENDED_PATTERNS if field == "team" else BASE_PATTERNS + ("TODO",)
            self._collect(hits, runbook.owner.name, f"owner.{field}", value, patterns)
        for step_index, step in enumerate(runbook.steps):
            for asset_index, asset in enumerate(step.assets):
                path = f"steps[{step_index}].assets[{asset_index}].target"
                self._collect(hits, asset.id, path, asset.target, BASE_PATTERNS)
        if not hits:
            return [
                make_finding(
                    check=self.name,
                    dimension=self.dimension,
                    status="pass",
                    runbook_id=runbook.id,
                    target=runbook.id,
                    message="no placeholder values from `rehearse init` remain",
                )
            ]
        findings = []
        for who, field, pattern, value in hits:
            findings.append(
                make_finding(
                    check=self.name,
                    dimension=self.dimension,
                    status="warn",
                    runbook_id=runbook.id,
                    target=who,
                    message=(
                        f"{field} still contains the placeholder {pattern!r} "
                        f"left by `rehearse init`: {value}"
                    ),
                    field=field,
                    pattern=pattern,
                )
            )
        return findings

    @staticmethod
    def _collect(hits, target: str, field: str, value: str, patterns: tuple[str, ...]) -> None:
        for pattern in patterns:
            if _contains(value, pattern):
                hits.append((target, field, pattern, value))
