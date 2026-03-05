"""Tests for renamed-file checkbox logic and run filter.

The logic:
  - After scan: if entry.renamed, set checkbox = process_renamed preference
  - At run time: checkbox state is authoritative — no extra filtering
"""
from __future__ import annotations


class _Entry:
    def __init__(self, renamed: bool, name: str = "f.jpg"):
        self.renamed = renamed
        self.name    = name


class _Row:
    def __init__(self, checked: bool = True):
        self._checked = checked
    def set_checked(self, v: bool) -> None: self._checked = v
    def is_checked(self) -> bool:          return self._checked


def _apply_scan_checkboxes(entries, rows, process_renamed: bool) -> None:
    """Mirrors _on_scan_complete checkbox logic."""
    for entry, row in zip(entries, rows):
        if entry.renamed:
            row.set_checked(process_renamed)


def _apply_run_filter(entries, rows):
    """Mirrors _on_run — checkbox is authoritative."""
    checked, unchecked = [], []
    for entry, row in zip(entries, rows):
        (checked if row.is_checked() else unchecked).append(entry.name)
    return checked, unchecked


class TestScanCheckboxLogic:
    def test_normal_files_stay_checked(self):
        entries = [_Entry(False), _Entry(False)]
        rows    = [_Row(), _Row()]
        _apply_scan_checkboxes(entries, rows, process_renamed=False)
        assert all(r.is_checked() for r in rows)

    def test_renamed_unchecked_when_pref_off(self):
        entries = [_Entry(True, "dup.jpg")]
        rows    = [_Row(True)]
        _apply_scan_checkboxes(entries, rows, process_renamed=False)
        assert not rows[0].is_checked()

    def test_renamed_checked_when_pref_on(self):
        entries = [_Entry(True, "dup.jpg")]
        rows    = [_Row(False)]
        _apply_scan_checkboxes(entries, rows, process_renamed=True)
        assert rows[0].is_checked()

    def test_mixed_pref_off(self):
        entries = [_Entry(False, "a.jpg"), _Entry(True, "b.jpg"), _Entry(True, "c.jpg")]
        rows    = [_Row(), _Row(), _Row()]
        _apply_scan_checkboxes(entries, rows, process_renamed=False)
        assert rows[0].is_checked()
        assert not rows[1].is_checked()
        assert not rows[2].is_checked()

    def test_mixed_pref_on(self):
        entries = [_Entry(False, "a.jpg"), _Entry(True, "b.jpg")]
        rows    = [_Row(), _Row(False)]
        _apply_scan_checkboxes(entries, rows, process_renamed=True)
        assert rows[0].is_checked()
        assert rows[1].is_checked()

    def test_only_renamed_files_are_affected(self):
        """Non-renamed files must not have their checkbox changed."""
        entries = [_Entry(False, "a.jpg")]
        rows    = [_Row(False)]   # already unchecked by user
        _apply_scan_checkboxes(entries, rows, process_renamed=True)
        assert not rows[0].is_checked()   # must stay unchecked


class TestRunFilter:
    def test_checked_file_processed(self):
        entries = [_Entry(False, "a.jpg")]
        rows    = [_Row(True)]
        checked, _ = _apply_run_filter(entries, rows)
        assert "a.jpg" in checked

    def test_unchecked_file_skipped(self):
        entries = [_Entry(False, "a.jpg")]
        rows    = [_Row(False)]
        checked, unchecked = _apply_run_filter(entries, rows)
        assert checked == [] and "a.jpg" in unchecked

    def test_renamed_checked_is_processed(self):
        entries = [_Entry(True, "dup.jpg")]
        rows    = [_Row(True)]
        checked, _ = _apply_run_filter(entries, rows)
        assert "dup.jpg" in checked

    def test_renamed_unchecked_is_skipped(self):
        entries = [_Entry(True, "dup.jpg")]
        rows    = [_Row(False)]
        checked, unchecked = _apply_run_filter(entries, rows)
        assert checked == [] and "dup.jpg" in unchecked

    def test_mixed(self):
        entries = [_Entry(False,"a.jpg"), _Entry(False,"b.jpg"),
                   _Entry(True,"c.jpg"),  _Entry(True,"d.jpg")]
        rows    = [_Row(True), _Row(False), _Row(True), _Row(False)]
        checked, unchecked = _apply_run_filter(entries, rows)
        assert set(checked)   == {"a.jpg", "c.jpg"}
        assert set(unchecked) == {"b.jpg", "d.jpg"}
