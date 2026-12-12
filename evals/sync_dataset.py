"""Push both dataset splits to LangSmith (technical_plan §17.1).

One example per report, keyed by `report_id` in its metadata, so running it again updates
examples instead of adding copies.
"""

import sys

from labels import Label, Split, load_labels
from langsmith import Client

from app.config import settings

DATASET_NAMES: dict[Split, str] = {
    "test": settings.LANGSMITH_DATASET,
    "dev": settings.LANGSMITH_DEV_DATASET,
}


def example_fields(label: Label) -> tuple[dict[str, str], dict[str, object]]:
    """The inputs and reference outputs of one example."""
    inputs = {
        "report_id": label.id,
        "report_md": label.report_path().read_text(encoding="utf-8"),
    }
    return inputs, label.model_dump(mode="json")


def sync_split(client: Client, name: str, labels: list[Label]) -> None:
    if client.has_dataset(dataset_name=name):
        dataset = client.read_dataset(dataset_name=name)
    else:
        dataset = client.create_dataset(name, description="vrPipe eval reports")
    existing = {
        str((example.metadata or {}).get("report_id")): example.id
        for example in client.list_examples(dataset_id=dataset.id)
    }
    created = updated = 0
    for label in labels:
        inputs, outputs = example_fields(label)
        metadata = {"report_id": label.id, "category": label.category}
        example_id = existing.pop(label.id, None)
        if example_id is None:
            client.create_examples(
                dataset_id=dataset.id,
                examples=[{"inputs": inputs, "outputs": outputs, "metadata": metadata}],
            )
            created += 1
        else:
            client.update_example(
                example_id, inputs=inputs, outputs=outputs, metadata=metadata
            )
            updated += 1
    print(f"{name}: {created} created, {updated} updated")
    if existing:
        print(f"{name}: not in labels.jsonl any more: {sorted(existing)}")


def main() -> int:
    if not settings.LANGSMITH_API_KEY:
        print("LANGSMITH_API_KEY is not set")
        return 1
    client = Client(api_key=settings.LANGSMITH_API_KEY)
    labels = load_labels()
    for split, name in DATASET_NAMES.items():
        sync_split(client, name, [label for label in labels if label.split == split])
    return 0


if __name__ == "__main__":
    sys.exit(main())
