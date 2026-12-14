"""A team's set is drawn from a view of the store (`TeamView`), and the view names the store's folder (`root`): what
the store keeps beside its runs (neighbours by input's setting and model files) is the same for every team. Without it,
a console with teams and neighbours' packages installed failed to draw every page of a team's set."""

from __future__ import annotations

from pathlib import Path


def test_a_team_view_names_its_store_s_folder(tmp_path, examined):
    from onetrace_console.store import Store
    from onetrace_console.team_view import TeamView

    store = Store(tmp_path / "store")
    view = TeamView(store, "beta")
    examined(1, "a team's view")
    assert Path(view.root) == Path(store.root)


def test_neighbours_read_a_team_view_as_they_read_its_store(tmp_path, examined):
    from onetrace_console.neighbours import settings
    from onetrace_console.store import Store
    from onetrace_console.team_view import TeamView

    store = Store(tmp_path / "store")
    view = TeamView(store, "beta")
    examined(2, "readings of the setting")
    assert settings.read(view) == settings.read(store) is None
