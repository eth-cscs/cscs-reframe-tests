# Copyright Swiss National Supercomputing Centre (CSCS/ETH Zurich)
# ReFrame Project Developers. See the top-level LICENSE file for details.
#
# SPDX-License-Identifier: BSD-3-Clause
"""Unit tests for config/utilities/uenv.py::_query_uenv_image_inventory.

Covers the live-query code path (the only one since the inventory-file
option was removed): per-system merge with deduplication, the fallback
query without target systems, and the uenv CLI failure error.
"""

import importlib.util
import json
from pathlib import Path
from unittest import mock

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    'uenv_under_test', _REPO_ROOT / 'config' / 'utilities' / 'uenv.py'
)
uenv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(uenv)


def make_record(name, system, digest):
    return {'name': name, 'system': system, 'digest': digest}


def uenv_output(records):
    return mock.Mock(returncode=0, stdout=json.dumps({'records': records}))


class TestQueryUenvImageInventory:

    def test_per_system_queries_merge_and_dedup(self, monkeypatch):
        daint = [
            make_record('prgenv-gnu', 'daint', 'a1'),
            make_record('pytorch', 'daint', 'a2'),
        ]
        eiger = [
            make_record('prgenv-gnu', 'eiger', 'b1'),
            # duplicate of a daint record: identical JSON, must be dropped
            make_record('prgenv-gnu', 'daint', 'a1'),
        ]
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(cmd)
            if '@daint' in cmd:
                return uenv_output(daint)
            if '@eiger' in cmd:
                return uenv_output(eiger)
            raise AssertionError(f'unexpected command {cmd}')

        monkeypatch.setattr(uenv.osext, 'run_command', fake_run)
        monkeypatch.setattr(
            uenv.os, 'environ',
            {uenv.UENV_TARGET_SYSTEMS_ENVVAR: 'daint,eiger'}
        )
        records = uenv._query_uenv_image_inventory()

        assert len(calls) == 2
        assert all('image find --json @' in c for c in calls)
        # 3 unique records; the duplicate (identical JSON) is merged away
        assert len(records) == 3
        keys = {json.dumps(r, sort_keys=True) for r in records}
        assert len(keys) == 3
        assert any(r['system'] == 'eiger' for r in records)

    def test_fallback_without_target_systems(self, monkeypatch):
        recs = [make_record('prgenv-gnu', 'daint', 'a1')]

        def fake_run(cmd, **kwargs):
            # no @system suffix in the fallback query
            assert '@' not in cmd
            return uenv_output(recs)

        monkeypatch.setattr(uenv.osext, 'run_command', fake_run)
        monkeypatch.setattr(uenv.os, 'environ', {})
        records = uenv._query_uenv_image_inventory()
        assert records == recs

    def test_cli_failure_raises_actionable_error(self, monkeypatch):
        def fake_run(cmd, **kwargs):
            return mock.Mock(returncode=127, stdout='')

        monkeypatch.setattr(uenv.osext, 'run_command', fake_run)
        monkeypatch.setattr(
            uenv.os, 'environ', {uenv.UENV_TARGET_SYSTEMS_ENVVAR: 'daint'}
        )
        with pytest.raises(uenv.ConfigError, match='uenv.*CLI.*failed'):
            uenv._query_uenv_image_inventory()

    def test_invalid_json_raises(self, monkeypatch):
        def fake_run(cmd, **kwargs):
            return mock.Mock(returncode=0, stdout='not json')

        monkeypatch.setattr(uenv.osext, 'run_command', fake_run)
        monkeypatch.setattr(
            uenv.os, 'environ', {uenv.UENV_TARGET_SYSTEMS_ENVVAR: 'daint'}
        )
        with pytest.raises(uenv.ConfigError, match='Cannot parse JSON'):
            uenv._query_uenv_image_inventory()

    def test_missing_records_key_raises(self, monkeypatch):
        # the fallback (no target systems) path passes the raw CLI
        # response to the final validation unchanged
        def fake_run(cmd, **kwargs):
            return mock.Mock(returncode=0, stdout='{"foo": []}')

        monkeypatch.setattr(uenv.osext, 'run_command', fake_run)
        monkeypatch.setattr(uenv.os, 'environ', {})
        with pytest.raises(uenv.ConfigError, match="missing 'records'"):
            uenv._query_uenv_image_inventory()
