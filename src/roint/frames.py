"""pandas helpers: ``pip install "roint[pandas]"``."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Optional, Union

from .client import Client


def _pandas():
    try:
        import pandas as pd  # type: ignore[import-not-found]
    except ImportError as error:  # pragma: no cover
        raise ImportError('pandas helpers need pandas: pip install "roint[pandas]"') from error
    return pd


def readings_frame(client: Client, node_id: str, start: Union[datetime, str, None] = None, end: Union[datetime, str, None] = None, sensor: Optional[str] = None):
    """A node's readings as a DataFrame indexed by UTC time (columns: sensor, gpio, raw, pinMv, flag, upload)."""
    pd = _pandas()
    frame = pd.DataFrame(list(client.readings(node_id, start, end, sensor)))
    if frame.empty:
        return frame
    frame["ts"] = pd.to_datetime(frame["ts"], utc=True)
    return frame.set_index("ts")


def dataset_frame(client: Client, day: str, format: str = "parquet"):  # noqa: A002
    """One published day as a DataFrame. Parquet (default, needs pyarrow) adds simulated/city/country_code."""
    pd = _pandas()
    content = client.download_dataset(day, format=format)
    if format == "parquet":
        return pd.read_parquet(io.BytesIO(content))
    return pd.read_csv(io.BytesIO(content), parse_dates=["timestamp_utc"])
