from dataclasses import dataclass
from typing import Any, Literal

ARRAY_FIELDS = {"operation_ids", "methods"}
LINE_FIELDS = {"start_line", "end_line"}


def json_values_equal(left: Any, right: Any) -> bool:
    """Compare JSON values using PostgreSQL's distinction between booleans and numbers."""
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            json_values_equal(a, b) for a, b in zip(left, right, strict=True)
        )
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            json_values_equal(value, right[key]) for key, value in left.items()
        )
    return bool(left == right)


def validate_column_value(field: str, value: Any) -> None:
    if value is None:
        return
    if field in ARRAY_FIELDS:
        if not isinstance(value, list) or any(
            not isinstance(part, str) for part in value
        ):
            raise ValueError(
                f"Expected an array of strings for metadata field {field!r}"
            )
    elif field in LINE_FIELDS:
        if type(value) is not int:
            raise ValueError(f"Expected an integer for metadata field {field!r}")
    elif not isinstance(value, str):
        raise ValueError(f"Expected a string for metadata field {field!r}")


@dataclass(frozen=True)
class MetadataFilter:
    field: str
    operator: Literal["$eq", "$in", "$overlap"]
    value: Any

    def matches(self, metadata: dict[str, Any]) -> bool:
        if self.field not in metadata:
            return False
        value = metadata[self.field]
        if self.operator == "$in":
            return any(json_values_equal(value, option) for option in self.value)
        if self.operator == "$overlap":
            return isinstance(value, list) and any(
                json_values_equal(item, option)
                for item in value
                for option in self.value
            )
        return json_values_equal(value, self.value)


def parse_filters(
    filters: dict, fields: set[str], *, allow_overlap: bool = False
) -> list[MetadataFilter]:
    """Parse ANDed metadata equality, scalar membership, and array overlap filters."""
    conditions: list[MetadataFilter] = []
    for field, value in filters.items():
        if field not in fields:
            raise ValueError(f"Unknown metadata field {field!r}")
        operator, operand = "$eq", value
        if isinstance(value, dict):
            if len(value) != 1:
                raise ValueError(f"Expected exactly one filter operator for {field!r}")
            operator, operand = next(iter(value.items()))
        if operator == "$eq":
            validate_column_value(field, operand)
        elif (
            operator == "$in"
            and isinstance(operand, list)
            and field not in ARRAY_FIELDS
        ):
            for candidate in operand:
                validate_column_value(field, candidate)
        elif (
            operator == "$overlap"
            and isinstance(operand, list)
            and allow_overlap
            and field in ARRAY_FIELDS
        ):
            validate_column_value(field, operand)
        else:
            raise ValueError(f"Invalid metadata filter for {field!r}")
        conditions.append(MetadataFilter(field, operator, operand))
    return conditions
