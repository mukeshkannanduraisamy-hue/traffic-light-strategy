"""
DataStore — JSON-based persistence for paper trades, backtest results, settings.

All files are auto-created if they don't exist.  Every public method is
fully implemented with proper error handling.
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys
from datetime import datetime
from typing import Any

# ---------------------------------------------------------------------------
# Make sure the project root is importable when this module is run directly
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import (
    BACKTEST_RESULTS_FILE,
    DATA_DIR,
    DEFAULT_REFRESH_INTERVAL,
    DEFAULT_VIRTUAL_BALANCE,
    PAPER_TRADES_FILE,
    SETTINGS_FILE,
    TESTNET_URL,
)


class DataStore:
    """
    Lightweight JSON-file persistence layer.

    File layout (relative to cwd or absolute paths from config):
        data/paper_trades.json      — list of paper trade dicts
        data/backtest_results.json  — dict keyed by run_id
        data/settings.json          — flat settings dict
    """

    def __init__(self) -> None:
        """
        Initialise the DataStore.

        Creates the data/ directory and all required JSON files if they do
        not already exist.  Safe to call multiple times.
        """
        self._paper_trades_file     = PAPER_TRADES_FILE
        self._backtest_results_file = BACKTEST_RESULTS_FILE
        self._settings_file         = SETTINGS_FILE

        # Create the data directory
        os.makedirs(DATA_DIR, exist_ok=True)

        # Initialise files with appropriate empty structures
        self._ensure_file(self._paper_trades_file, [])
        self._ensure_file(self._backtest_results_file, {})
        self._ensure_file(self._settings_file, self._default_settings())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ensure_file(self, filepath: str, default: Any) -> None:
        """
        Create *filepath* populated with *default* (JSON-serialised) if it
        does not already exist, or if it exists but is empty / corrupt.

        Args:
            filepath: path to the JSON file
            default:  Python object to serialise as the initial content
        """
        # Make sure the parent directory exists
        parent = os.path.dirname(filepath)
        if parent:
            os.makedirs(parent, exist_ok=True)

        if not os.path.exists(filepath):
            self._write_json(filepath, default)
            return

        # File exists — validate that it contains parseable JSON
        try:
            with open(filepath, "r", encoding="utf-8") as fh:
                content = fh.read().strip()
            if not content:
                raise ValueError("empty file")
            json.loads(content)
        except (json.JSONDecodeError, ValueError):
            # Corrupt or empty — reset to default
            self._write_json(filepath, default)

    @staticmethod
    def _write_json(filepath: str, data: Any) -> None:
        """Serialise *data* to *filepath* with pretty-printing."""
        with open(filepath, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, default=str)

    @staticmethod
    def _read_json(filepath: str) -> Any:
        """Read and deserialise *filepath*.  Returns None on any error."""
        try:
            with open(filepath, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except (json.JSONDecodeError, OSError, ValueError):
            return None

    @staticmethod
    def _default_settings() -> dict:
        """Return the canonical default settings dictionary."""
        return {
            "base_url":        TESTNET_URL,
            "api_key":         "",
            "api_secret":      "",
            "theme":           "dark",
            "default_asset":   "BTC",
            "default_size":    1,
            "refresh_interval": DEFAULT_REFRESH_INTERVAL,
            "virtual_balance": DEFAULT_VIRTUAL_BALANCE,
        }

    # ------------------------------------------------------------------
    # Paper trades
    # ------------------------------------------------------------------

    def save_paper_trade(self, trade: dict) -> None:
        """
        Append a single paper trade record to the paper trades store.

        A UTC timestamp is injected automatically if the trade dict does not
        already contain one.

        Args:
            trade: dict representing the trade (arbitrary keys are accepted)
        """
        if not isinstance(trade, dict):
            raise TypeError(f"trade must be a dict, got {type(trade)}")

        trades = self.load_paper_trades()

        # Stamp with created_at if absent
        if "created_at" not in trade:
            trade = {**trade, "created_at": datetime.utcnow().isoformat() + "Z"}

        trades.append(trade)
        self._write_json(self._paper_trades_file, trades)

    def load_paper_trades(self) -> list:
        """
        Load all stored paper trades.

        Returns:
            List of trade dicts; returns [] if the file is missing or corrupt.
        """
        data = self._read_json(self._paper_trades_file)
        if isinstance(data, list):
            return data
        # File corrupt or unexpected structure — reset and return empty list
        self._write_json(self._paper_trades_file, [])
        return []

    def clear_paper_trades(self) -> None:
        """Remove all paper trades from the store (resets to empty list)."""
        self._write_json(self._paper_trades_file, [])

    # ------------------------------------------------------------------
    # Backtest results
    # ------------------------------------------------------------------

    def save_backtest_result(self, result: dict, run_id: str) -> None:
        """
        Persist a backtest result under the given run identifier.

        If a result with the same *run_id* already exists it will be
        overwritten.

        Args:
            result: dict containing the backtest result data
            run_id: unique string identifier for this run (e.g. a UUID or
                    timestamp-based string)
        """
        if not isinstance(result, dict):
            raise TypeError(f"result must be a dict, got {type(result)}")
        if not run_id or not isinstance(run_id, str):
            raise ValueError("run_id must be a non-empty string")

        data = self._read_json(self._backtest_results_file)
        if not isinstance(data, dict):
            data = {}

        # Stamp with saved_at
        result = {
            **result,
            "run_id":   run_id,
            "saved_at": datetime.utcnow().isoformat() + "Z",
        }
        data[run_id] = result
        self._write_json(self._backtest_results_file, data)

    def load_backtest_results(self) -> list:
        """
        Load all saved backtest results.

        Returns:
            List of result dicts sorted by *saved_at* descending (newest first).
            Returns [] if the file is missing or contains no results.
        """
        data = self._read_json(self._backtest_results_file)
        if not isinstance(data, dict):
            return []

        results = list(data.values())
        # Sort newest first; fall back gracefully if saved_at is absent
        results.sort(
            key=lambda r: r.get("saved_at", ""),
            reverse=True,
        )
        return results

    def delete_backtest_result(self, run_id: str) -> None:
        """
        Remove a single backtest result by its run identifier.

        Silently does nothing if *run_id* is not found.

        Args:
            run_id: identifier of the result to delete
        """
        data = self._read_json(self._backtest_results_file)
        if not isinstance(data, dict):
            return

        data.pop(run_id, None)
        self._write_json(self._backtest_results_file, data)

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def save_settings(self, settings: dict) -> None:
        """
        Persist the application settings dictionary.

        The provided dict is merged on top of the default settings so that
        new keys introduced in future versions always have a value.

        Args:
            settings: dict of setting key/value pairs to save
        """
        if not isinstance(settings, dict):
            raise TypeError(f"settings must be a dict, got {type(settings)}")

        merged = {**self._default_settings(), **settings}
        self._write_json(self._settings_file, merged)

    def load_settings(self) -> dict:
        """
        Load application settings.

        Missing keys are filled in from the defaults so callers can always
        rely on the full set of keys being present.

        Returns:
            Settings dict with all expected keys populated.
        """
        stored = self._read_json(self._settings_file)
        defaults = self._default_settings()

        if not isinstance(stored, dict):
            # File missing or corrupt — return and persist defaults
            self._write_json(self._settings_file, defaults)
            return defaults

        # Merge: defaults provide the base, stored values override
        return {**defaults, **stored}

    # ------------------------------------------------------------------
    # CSV export
    # ------------------------------------------------------------------

    def export_to_csv(self, data: list, filename: str = "export.csv") -> bytes:
        """
        Convert a list of dicts to a UTF-8 encoded CSV byte string.

        All keys present across *any* dict in *data* are used as column
        headers.  Missing values for a given row are written as empty strings.

        Args:
            data:     list of dicts to serialise
            filename: ignored internally — kept for API compatibility; the
                      caller is responsible for naming the download

        Returns:
            Raw UTF-8 CSV bytes suitable for ``st.download_button``.
            Returns b'' if *data* is empty or not a list.

        Examples:
            >>> store = DataStore()
            >>> csv_bytes = store.export_to_csv([{"a": 1, "b": 2}])
            >>> b'a,b' in csv_bytes
            True
        """
        if not data or not isinstance(data, list):
            return b""

        # Collect all field names preserving insertion order
        fieldnames: list[str] = []
        seen: set[str] = set()
        for row in data:
            if isinstance(row, dict):
                for key in row.keys():
                    if key not in seen:
                        fieldnames.append(str(key))
                        seen.add(key)

        if not fieldnames:
            return b""

        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=fieldnames,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        for row in data:
            if isinstance(row, dict):
                # Fill missing keys with empty string
                clean_row = {k: row.get(k, "") for k in fieldnames}
                writer.writerow(clean_row)

        return buffer.getvalue().encode("utf-8")
