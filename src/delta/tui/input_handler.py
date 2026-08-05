from __future__ import annotations

from delta import config as cfg_mod


def handle_filter_key(app, event) -> None:
    event.prevent_default()
    event.stop()
    key = event.key

    if key == "enter":
        app.filtering = False
        app.apply_filter()
    elif key == "backspace":
        if app.filter_text:
            app.filter_text = app.filter_text[:-1]
            app.apply_filter()
    elif key == "escape":
        app.filtering = False
        app.filter_text = ""
        app.filtered = app.repos
        app._reload_table()
    elif len(key) == 1 and key.isprintable():
        app.filter_text += key
        app.apply_filter()

    app.update_footer()


def handle_add_key(app, event) -> None:
    event.prevent_default()
    event.stop()
    key = event.key

    if key == "enter":
        path = app.add_text.strip().strip('"')
        if path:
            try:
                cfg_mod.add_folder(app.config, path)
                cfg_mod.save(app.config, app.config_path)
                app.adding = False
                app.add_text = ""
                app.start_scan()
                return
            except ValueError as e:
                app.error = str(e)
        app.adding = False
        app.add_text = ""
    elif key == "backspace":
        if app.add_text:
            app.add_text = app.add_text[:-1]
    elif key == "escape":
        app.adding = False
        app.add_text = ""
    elif len(key) == 1 and key.isprintable():
        app.add_text += key

    app.update_footer()


def handle_main_key(app, event) -> None:
    from delta.tui.repo_list import RepoList
    from delta.tui.detail_screen import DetailScreen

    event.prevent_default()
    event.stop()
    key = event.key
    repo_list = app.query_one("#repo-list", RepoList)

    if key in ("j", "down"):
        repo_list.move_cursor(1)
    elif key in ("k", "up"):
        repo_list.move_cursor(-1)
    elif key == "enter":
        repo = repo_list.get_selected_repo()
        if repo:
            app.push_screen(DetailScreen(repo))
    elif key == "escape":
        pass
