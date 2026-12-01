"""Placeholder values left over from a scaffold or copied runbook.

The skeleton writes a contact named "Incident commander (replace)", an
`operations@example.org` address, and a `+1-555-010-0000` phone. A team that
copies the skeleton and edits only the title still passes `validate`, because
the schema cannot tell a real contact from a placeholder. This check can.

It is deliberately narrow. Existing scaffold markers keep their original
scope. ``TODO`` is checked only in contact and owner fields, while
``example.com`` is checked only as an exact email domain or subdomain.
"""

from __future__ import annotations

import re

from rehearse.checks.base import Check, CheckContext
from rehearse.models import Runbook, make_finding

# The fictional 555-0100 exchange is unassigned in real life, and the scaffold
# uses `+1-555-010-0000`. Matching `555-010` leaves the demo fixtures alone:
# their numbers are `+1-555-014-xxxx`.
PLACEHOLDER_PATTERNS = ("(replace)", "example.org", "555-010")
TODO_PATTERN = re.compile(r"\bTODO\b", re.IGNORECASE)


def _example_com_email(value: str) -> bool:
    local, separator, domain = value.rpartition("@")
    if not separator or not local:
        return False
    domain = domain.casefold()
    return domain == "example.com" or domain.endswith(".example.com")


class PlaceholderCheck(Check):
    name = "placeholders"
    dimension = "completeness"

    def run(self, runbook: Runbook, ctx: CheckContext) -> list:
        hits: list[tuple[str, str, str, str]] = []
        for contact_index, contact in enumerate(runbook.contacts):
            fields = [("name", contact.name), ("email", contact.email)]
            if contact.phone:
                fields.append(("phone", contact.phone))
            for field, value in fields:
                for pattern in PLACEHOLDER_PATTERNS:
                    if pattern in value:
                        path = f"contacts[{contact_index}].{field}"
                        hits.append((contact.name, path, pattern, value))
            contact_fields = (
                ("name", contact.name),
                ("role", contact.role),
                ("email", contact.email),
                ("phone", contact.phone),
            )
            for field, value in contact_fields:
                if value and TODO_PATTERN.search(value):
                    path = f"contacts[{contact_index}].{field}"
                    hits.append((contact.name, path, "TODO", value))
            if _example_com_email(contact.email):
                path = f"contacts[{contact_index}].email"
                hits.append((contact.name, path, "example.com", contact.email))

        for field, value in (("name", runbook.owner.name), ("email", runbook.owner.email)):
            for pattern in PLACEHOLDER_PATTERNS:
                if pattern in value:
                    hits.append((runbook.owner.name, f"owner.{field}", pattern, value))
        owner_fields = (
            ("name", runbook.owner.name),
            ("email", runbook.owner.email),
            ("team", runbook.owner.team),
        )
        for field, value in owner_fields:
            if value and TODO_PATTERN.search(value):
                hits.append((runbook.owner.name, f"owner.{field}", "TODO", value))
        if _example_com_email(runbook.owner.email):
            hits.append((runbook.owner.name, "owner.email", "example.com", runbook.owner.email))

        for step_index, step in enumerate(runbook.steps):
            for asset_index, asset in enumerate(step.assets):
                for pattern in PLACEHOLDER_PATTERNS:
                    if pattern in asset.target:
                        path = f"steps[{step_index}].assets[{asset_index}].target"
                        hits.append((asset.id, path, pattern, asset.target))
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
        for target, field_path, pattern, value in hits:
            findings.append(
                make_finding(
                    check=self.name,
                    dimension=self.dimension,
                    status="warn",
                    runbook_id=runbook.id,
                    target=target,
                    message=(
                        f"{field_path} still contains the placeholder {pattern!r} "
                        f"marker: {value}"
                    ),
                    fieldPath=field_path,
                )
            )
        return findings
