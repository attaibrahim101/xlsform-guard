"""Classify the differences between two forms by their effect on data."""
from dataclasses import dataclass

LEVELS = ("safe", "review", "breaking")


@dataclass(frozen=True)
class Change:
    level: str
    code: str
    path: str
    message: str


def _compare_external_choices(before, after, path, add):
    old = before.external_choices
    new = after.external_choices
    if before.external_file != after.external_file:
        add(
            "review", "external-choice-file-changed", path,
            f"external choice file changed from '{before.external_file}' to '{after.external_file}'",
        )
        return
    if old is None or new is None:
        add("review", "external-choice-unavailable", path,
            "external choice data could not be compared")
        return
    if old.status != "ok" or new.status != "ok":
        if old.status != new.status or old.reason != new.reason:
            add(
                "review", "external-choice-unavailable", path,
                f"external choice CSV status changed from '{old.status}' to '{new.status}'",
            )
        elif old.status != "ok":
            add(
                "review", "external-choice-unavailable", path,
                f"external choice CSV could not be compared: {new.reason or old.reason}",
            )
        return
    if (old.value_column, old.label_column) != (new.value_column, new.label_column):
        add("review", "external-choice-columns-changed", path,
            "external choice value or label column mapping changed")
        # The two datasets no longer share the same interpretation of their
        # value/label fields. Comparing their rows could create false removals,
        # additions, or relabels, so stop after flagging the mapping change.
        return
    for value, old_row in old.rows.items():
        new_row = new.rows.get(value)
        if new_row is None:
            add("breaking", "external-choice-removed", path,
                f"external choice '{value}' removed from '{before.external_file}'")
        elif old_row != new_row:
            code = (
                "external-choice-relabelled"
                if old_row.get(old.label_column) != new_row.get(new.label_column)
                else "external-choice-row-changed"
            )
            add("review", code, path,
                f"external choice '{value}' changed in '{before.external_file}'")
    for value in new.rows:
        if value not in old.rows:
            add("review", "external-choice-added", path,
                f"external choice '{value}' added to '{after.external_file}'")
    if old.order != new.order:
        add("review", "external-choice-order-changed", path,
            f"choice order changed in '{after.external_file}'")


def compare(old, new):
    changes = []

    def add(level, code, path, message):
        changes.append(Change(level, code, path, message))

    removed = [p for p in old.questions if p not in new.questions]
    added = [p for p in new.questions if p not in old.questions]

    for path in removed:
        before = old.questions[path]
        moved = [p for p in added if new.questions[p].name == before.name
                 and new.questions[p].type == before.type]
        renamed = [p for p in added if before.labels and new.questions[p].labels == before.labels
                   and new.questions[p].type == before.type]
        if len(moved) == 1:
            add("breaking", "field-moved", path, f"moved to '{moved[0]}'; data goes to a new column")
            added.remove(moved[0])
        elif len(renamed) == 1:
            add("breaking", "field-renamed", path, f"probably renamed to '{renamed[0]}'")
            added.remove(renamed[0])
        else:
            add("breaking", "field-removed", path, "field removed")

    for path in added:
        required = new.questions[path].logic["required"].lower() in ("yes", "true", "true()")
        add("review" if required else "safe", "field-added", path,
            "required field added" if required else "field added")

    for path, before in old.questions.items():
        after = new.questions.get(path)
        if after is None:
            continue
        if before.type != after.type:
            level = "review" if after.type == "text" and not before.type.startswith("begin") else "breaking"
            add(level, "type-changed", path, f"type changed from '{before.type}' to '{after.type}'")
        if before.list_name != after.list_name and (before.list_name or after.list_name):
            add(
                "review", "choice-list-changed", path,
                f"choice list changed from '{before.list_name}' to '{after.list_name}'",
            )
        if before.external_file or after.external_file:
            _compare_external_choices(before, after, path, add)
        elif before.list_name and after.list_name and before.list_name == after.list_name:
            was = old.choices.get(before.list_name, {})
            now = new.choices.get(after.list_name, {})
            for value in was:
                if value not in now:
                    add("breaking", "choice-removed", path, f"choice '{value}' removed")
                elif was[value] != now[value]:
                    add("review", "choice-relabelled", path, f"label of choice '{value}' changed")
            for value in now:
                if value not in was:
                    add("safe", "choice-added", path, f"choice '{value}' added")
        for key, value in before.logic.items():
            if value != after.logic[key]:
                add("review", "logic-changed", path, f"'{key}' changed")
        for key, value in before.metadata.items():
            if value != after.metadata[key]:
                add("review", f"{key.replace('_', '-')}-changed", path,
                    f"'{key}' changed from '{value}' to '{after.metadata[key]}'")
        if before.labels != after.labels:
            add("safe", "label-changed", path, "label changed; check the meaning is the same")

    if old.form_id != new.form_id:
        add("breaking", "form-id-changed", "settings",
            f"form_id changed from '{old.form_id}' to '{new.form_id}'")
    if changes and old.version == new.version:
        add("breaking", "version-unchanged", "settings", f"form changed but version is still '{old.version}'")

    return sorted(changes, key=lambda c: (-LEVELS.index(c.level), c.path, c.code, c.message))
