from __future__ import annotations

from delta import config as cfg_mod


def handle_filter_key(app, event) -> None:
    event.prevent_default()
    event.stop()
    if event.key == "enter":
        app.filtering = False
    elif event.key == "backspace":
        app.filter_text = app.filter_text[:-1]
    elif event.key == "escape":
        app.filtering = False
        app.filter_text = ""
    elif event.character and event.character.isprintable():
        app.filter_text += event.character
    app.apply_filter()


def handle_add_key(app, event) -> None:
    event.prevent_default()
    event.stop()
    if event.key == "enter":
        path = app.add_text.strip().strip('"')
        if path:
            try:
                cfg_mod.add_folder(app.config, path)
                cfg_mod.save(app.config, app.config_path)
                app.adding = False
                app.add_text = ""
                app.start_scan()
                return
            except (ValueError, OSError) as exc:
                app.error = str(exc)
        app.adding = False
        app.add_text = ""
    elif event.key == "backspace":
        app.add_text = app.add_text[:-1]
    elif event.key == "escape":
        app.adding = False
        app.add_text = ""
    elif event.character and event.character.isprintable():
        app.add_text += event.character
    app.update_footer()


def handle_main_key(app, event) -> None:
    from delta.tui.detail_panel import DetailPanel
    from delta.tui.detail_screen import DetailScreen
    from delta.tui.repo_list import RepoList

    key = event.key
    if key in {"up", "down", "j", "k"} and isinstance(app.focused, DetailPanel):
        return
    actions = {
        "q": app.exit, "r": app.action_refresh, "a": app.action_add_folder,
        "/": app.action_filter, "slash": app.action_filter, "s": app.action_sort,
        "g": app.action_category, "c": app.action_catalogue, "m": app.action_manage,
    }
    repo_list = app.query_one("#repo-list", RepoList)
    if key in actions:
        actions[key]()
    elif key in {"j", "down"}:
        repo_list.move_cursor(1)
    elif key in {"k", "up"}:
        repo_list.move_cursor(-1)
    elif key == "enter":
        repo = repo_list.get_selected_repo()
        if repo:
            app.push_screen(DetailScreen(repo))
    elif key == "escape" and app.filter_text:
        app.filter_text = ""
        app.apply_filter()
    else:
        return
    event.prevent_default()
    event.stop()
