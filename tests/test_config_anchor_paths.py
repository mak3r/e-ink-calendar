"""Relative config paths are anchored to the cwd *at load time* (#238).

lgpio ``chdir``s the service to ``LG_WD`` (``/tmp`` under the unit's
``PrivateTmp``) once the buttons start, i.e. *after* ``load_config`` returns.
A ``cache.path`` left relative therefore resolved into the private ``/tmp`` and
the event/weather caches were wiped on every service stop. These tests pin the
contract that ``cache.path`` and ``accounts[].credentials_file`` /
``token_file`` come back absolute, anchored to the cwd when the config was
loaded, and unaffected by any later ``chdir``.

``display.output_path`` uses the same rule and is covered in
``test_config_output_path.py``.
"""

from __future__ import annotations

import os
from pathlib import Path

from eink_calendar.config import load_config

_CONFIG = """\
display:
  driver: mock
  resolution: [800, 480]
refresh:
  daily_time: "05:30"
  timezone: "America/New_York"
view:
  default: day
  week_starts_on: monday
buttons:
  pin_map: {{A: 5, B: 6, C: 16, D: 24}}
  bindings: {{A: cycle_view, B: force_refresh, C: noop, D: noop}}
accounts:
  - name: personal
    credentials_file: "{creds}"
    token_file: "{token}"
    calendars:
      - {{id: primary, label: Example, color: red}}
cache:
  path: "{cache}"
"""


def _write_config(
    directory: Path,
    *,
    cache: str = "data/cache.json",
    creds: str = "/nonexistent/creds.json",
    token: str = "/nonexistent/token.json",
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "config.yaml"
    path.write_text(
        _CONFIG.format(cache=cache, creds=creds, token=token), encoding="utf-8"
    )
    return path


def _mkdir(path: Path) -> Path:
    path.mkdir(parents=True)
    return path


# -- cache.path -------------------------------------------------------------


def test_relative_cache_path_is_anchored_to_the_cwd_at_load(tmp_path, monkeypatch):
    cfg = _write_config(tmp_path / "etc")
    workdir = _mkdir(tmp_path / "app")
    monkeypatch.chdir(workdir)

    path = load_config(cfg).cache.path

    assert path.is_absolute()
    assert path == workdir / "data" / "cache.json"
    # ...and NOT beside the config file
    assert path != cfg.parent / "data" / "cache.json"


def test_later_chdir_does_not_move_the_loaded_cache_path(tmp_path, monkeypatch):
    """Regression for #238: lgpio chdirs to /tmp after the config is loaded."""
    cfg = _write_config(tmp_path / "etc")
    workdir = _mkdir(tmp_path / "app")
    elsewhere = _mkdir(tmp_path / "private_tmp")
    monkeypatch.chdir(workdir)

    config = load_config(cfg)
    monkeypatch.chdir(elsewhere)  # what lgpio does once the buttons start

    assert config.cache.path == workdir / "data" / "cache.json"
    # A sibling derived the way app.py derives weather_cache.json is also safe.
    assert config.cache.path.parent / "weather_cache.json" == (
        workdir / "data" / "weather_cache.json"
    )
    assert not str(config.cache.path).startswith(str(elsewhere))


def test_tilde_in_cache_path_is_expanded(tmp_path, monkeypatch):
    home = _mkdir(tmp_path / "home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(_mkdir(tmp_path / "app"))
    cfg = _write_config(tmp_path / "etc", cache="~/.config/eink-calendar/cache.json")

    assert load_config(cfg).cache.path == home / ".config" / "eink-calendar" / "cache.json"


def test_absolute_cache_path_is_used_verbatim_regardless_of_cwd(tmp_path, monkeypatch):
    target = tmp_path / "var" / "lib" / "cache.json"
    cfg = _write_config(tmp_path / "etc", cache=str(target))

    monkeypatch.chdir(_mkdir(tmp_path / "cwd_a"))
    from_a = load_config(cfg).cache.path
    monkeypatch.chdir(_mkdir(tmp_path / "cwd_b"))
    from_b = load_config(cfg).cache.path

    assert from_a == from_b == target


def test_dotdot_in_relative_cache_path_is_collapsed(tmp_path, monkeypatch):
    workdir = _mkdir(tmp_path / "app")
    monkeypatch.chdir(workdir)
    cfg = _write_config(tmp_path / "etc", cache="data/../shared/./cache.json")

    path = load_config(cfg).cache.path

    assert path == workdir / "shared" / "cache.json"
    assert ".." not in path.parts
    assert "." not in str(path).split(os.sep)


def test_symlinked_component_in_cache_path_is_not_dereferenced(tmp_path, monkeypatch):
    real = _mkdir(tmp_path / "releases" / "0.3.0")
    link = tmp_path / "app"
    link.symlink_to(real, target_is_directory=True)
    monkeypatch.chdir(_mkdir(tmp_path / "elsewhere"))
    cfg = _write_config(tmp_path / "etc", cache=str(link / "data" / "cache.json"))

    path = load_config(cfg).cache.path

    assert path == link / "data" / "cache.json"
    assert str(path).startswith(str(link) + os.sep)


def test_symlinked_cwd_is_seen_as_its_physical_target(tmp_path, monkeypatch):
    """Documents a platform fact, not a choice made by config.py: the kernel's
    cwd is the physical directory, so ``Path.cwd()`` (``getcwd``) already
    returns the symlink *target*. A service started with
    ``WorkingDirectory=~/app`` therefore anchors to the per-release dir, not to
    the ``app`` symlink path. The data lands in the same place either way."""
    real = _mkdir(tmp_path / "releases" / "0.3.0")
    link = tmp_path / "app"
    link.symlink_to(real, target_is_directory=True)
    monkeypatch.chdir(link)
    cfg = _write_config(tmp_path / "etc")

    path = load_config(cfg).cache.path

    assert path == real / "data" / "cache.json"


# -- accounts[].credentials_file / token_file --------------------------------


def test_relative_account_files_are_anchored_to_the_cwd_at_load(tmp_path, monkeypatch):
    cfg = _write_config(
        tmp_path / "etc",
        creds="secrets/credentials.json",
        token="secrets/token.json",
    )
    workdir = _mkdir(tmp_path / "app")
    monkeypatch.chdir(workdir)

    account = load_config(cfg).accounts[0]
    monkeypatch.chdir(_mkdir(tmp_path / "private_tmp"))  # later chdir is harmless

    assert account.credentials_file == workdir / "secrets" / "credentials.json"
    assert account.token_file == workdir / "secrets" / "token.json"
    assert account.credentials_file.is_absolute()
    assert account.token_file.is_absolute()


def test_tilde_and_absolute_account_files_are_unchanged_by_cwd(tmp_path, monkeypatch):
    home = _mkdir(tmp_path / "home")
    monkeypatch.setenv("HOME", str(home))
    token = tmp_path / "abs" / "token.json"
    cfg = _write_config(
        tmp_path / "etc",
        creds="~/.config/eink-calendar/credentials.json",
        token=str(token),
    )
    monkeypatch.chdir(_mkdir(tmp_path / "app"))

    account = load_config(cfg).accounts[0]

    assert account.credentials_file == (
        home / ".config" / "eink-calendar" / "credentials.json"
    )
    assert account.token_file == token
