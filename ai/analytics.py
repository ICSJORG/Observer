"""Deterministic counts over the selected raw dataset, independent of AI."""
import pandas as pd


def summarize_scope(frame):
    if frame.empty:
        return pd.DataFrame(columns=["source", "kind", "records"])
    return (
        frame.groupby(["source", "kind"], dropna=False)
        .size().reset_index(name="records")
        .sort_values(["source", "kind"])
        .reset_index(drop=True)
    )


def filter_scope(frame, sources=(), kinds=(), countries=(), years=None):
    result = frame
    for column, selected in (
        ("source", sources), ("kind", kinds), ("country", countries)
    ):
        if selected:
            result = result[result[column].isin(selected)]
    if years is not None:
        year = pd.to_numeric(result["year"], errors="coerce")
        result = result[year.between(*years)]
    return result
