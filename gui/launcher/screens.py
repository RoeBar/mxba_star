"""Launcher screens: home, stored, pick map/scen, run setup, stats, error."""

from typing import List, Optional, Tuple

import pygame

from core.algorithm_registry import ALGORITHM_REGISTRY
from core.launcher.app import MODE_FAST, MODE_VISUALIZE, LaunchRequest
from core.launcher.library import Scenario
from core.launcher.scen_browser import (
    MapInfo,
    ScenEntry,
    list_map_types,
    list_maps,
    load_scen_entries,
)
from gui.launcher import theme as T
from gui.launcher.preview import MapPreview
from gui.launcher.widgets import (
    Button,
    Checkbox,
    ListView,
    TextInput,
    draw_breadcrumb,
    draw_counter,
    draw_modal,
    draw_status,
    draw_title,
    wrap_text,
)

STAT_GROUPS = [
    ("Result", [("cost", "Cost"), ("time", "Time (s)"), ("start_h", "Start h"), ("algorithm", "Algorithm")]),
    ("Search effort", [
        ("expanded", "Expanded"),
        ("expanded_forward", "  forward"),
        ("expanded_backward", "  backward"),
        ("generated", "Generated"),
    ]),
    ("Sensing", [
        ("sensing", "Sensing"),
        ("walls_added", "Walls added"),
        ("lazy_switch", "Lazy switches"),
        ("direction_flip_count", "Direction flips"),
    ]),
    ("Oracle", [
        ("local_expanded", "Oracle expanded"),
        ("local_generated", "Oracle generated"),
        ("local_walls", "Oracle walls"),
    ]),
    ("Verification", [
        ("admissibility_checks", "Admissibility checks"),
        ("admissibility_violations", "Admissibility violations"),
    ]),
]


def parse_watch(text: str) -> Tuple[Optional[Tuple[int, int]], Optional[str]]:
    raw = text.strip()
    if not raw:
        return None, None
    parts = raw.replace(",", " ").split()
    if len(parts) != 2:
        return None, "Watch node must be 'row, col' or empty"
    try:
        return (int(parts[0]), int(parts[1])), None
    except ValueError:
        return None, "Watch node must be two integers"


def parse_cost(text: str) -> Tuple[Optional[float], Optional[str]]:
    raw = text.strip()
    if not raw:
        return None, None
    try:
        return float(raw), None
    except ValueError:
        return None, f"Not a number: {raw}"


def parse_coord(text: str, dims: int) -> Tuple[Optional[Tuple[int, ...]], Optional[str]]:
    """Parse a start/goal filter. Empty or incomplete input is not a constraint."""
    raw = text.strip()
    if not raw:
        return None, None
    parts = raw.replace(",", " ").split()
    if len(parts) < dims:
        return None, None
    if len(parts) > dims:
        expected = "row, col" if dims == 2 else "x, y, z"
        return None, f"Need {dims} integers ({expected})"
    try:
        return tuple(int(p) for p in parts), None
    except ValueError:
        return None, "Coordinates must be integers"


class HomeScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.buttons: List[Button] = []

    def enter(self) -> None:
        w, h = self.win.width, self.win.height
        cx, cy = w // 2, h // 2
        bw, bh = 360, 48
        count = len(self.win.library.scenarios)
        self.buttons = [
            Button(pygame.Rect(cx - bw // 2, cy - 90, bw, bh), f"Stored scenarios ({count})", "S", "primary"),
            Button(pygame.Rect(cx - bw // 2, cy - 30, bw, bh), "New scenario", "N", "primary"),
            Button(pygame.Rect(cx - bw // 2, cy + 30, bw, bh), "Benchmark", "B", "primary"),
            Button(pygame.Rect(cx - bw // 2, cy + 90, bw, bh), "Quit", "Esc"),
        ]

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        if self.buttons[0].handle_event(event):
            return "stored"
        if self.buttons[1].handle_event(event):
            return "pick_map"
        if self.buttons[2].handle_event(event):
            return "bench_pick"
        if self.buttons[3].handle_event(event):
            return "quit"
        return None

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        title = fonts["hero"].render("MXBA* Launcher", True, T.TEXT)
        sub = fonts["body"].render("Pick a stored scenario, build a new one, or run a batch benchmark.", True, T.MUTED)
        surface.blit(title, title.get_rect(center=(self.win.width // 2, 150)))
        surface.blit(sub, sub.get_rect(center=(self.win.width // 2, 190)))
        for b in self.buttons:
            b.draw(surface, fonts["body"])


class StoredScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.preview: Optional[MapPreview] = None
        self.list_view: Optional[ListView] = None
        self.name_input: Optional[TextInput] = None
        self.note_input: Optional[TextInput] = None
        self.watch_input: Optional[TextInput] = None
        self.algo_list: Optional[ListView] = None
        self.buttons: List[Button] = []
        self.place_mode: Optional[str] = None
        self.confirm_delete = False
        self.status = ""
        self.status_kind = "info"
        self._flush_index = -1

    def enter(self) -> None:
        w, h = self.win.width, self.win.height
        panel = 420
        self.preview = MapPreview(pygame.Rect(T.SPACE, 72, w - panel - T.SPACE * 2, h - 88))
        x0 = w - panel
        self.list_view = ListView(pygame.Rect(x0, 72, panel - T.SPACE, 200))
        y = 284
        self.name_input = TextInput(pygame.Rect(x0 + 60, y, panel - 76, T.INPUT_HEIGHT), placeholder="name")
        y += 36
        self.note_input = TextInput(pygame.Rect(x0 + 60, y, panel - 76, T.INPUT_HEIGHT), placeholder="note")
        y += 36
        self.watch_input = TextInput(pygame.Rect(x0 + 60, y, panel - 76, T.INPUT_HEIGHT), placeholder="row, col")
        y += 40
        self.algo_list = ListView(pygame.Rect(x0, y, panel - T.SPACE, 150))
        self.algo_list.set_items([name for name, _ in ALGORITHM_REGISTRY])
        by = h - 52
        self.buttons = [
            Button(pygame.Rect(x0, by, 90, T.BUTTON_HEIGHT), "Back", "Esc"),
            Button(pygame.Rect(x0 + 98, by, 130, T.BUTTON_HEIGHT), "Set start/goal"),
            Button(pygame.Rect(x0 + 236, by, 80, T.BUTTON_HEIGHT), "Delete", "Del", "danger"),
            Button(pygame.Rect(x0 + 324, by, 88, T.BUTTON_HEIGHT), "Continue", "Enter", "primary"),
        ]
        self.place_mode = None
        self.confirm_delete = False
        self.status = ""
        self._load_list()
        if self.win.session.stored_index < len(self.win.library.scenarios):
            self.list_view.selected = self.win.session.stored_index
            self.list_view._clamp_scroll()
        self._load_selected()

    def leave(self) -> None:
        self._flush_fields()
        if self.win.session.library_dirty:
            self.win.save_library()

    def _load_list(self) -> None:
        items = []
        for s in self.win.library.scenarios:
            mark = "" if s.exists() else " [missing]"
            items.append(f"{s.name}{mark}")
        keep = bool(self.list_view.items)
        self.list_view.set_items(items, keep_selection=keep)

    def _selected(self) -> Optional[Scenario]:
        if not self.win.library.scenarios:
            return None
        idx = self.list_view.selected
        if 0 <= idx < len(self.win.library.scenarios):
            return self.win.library.scenarios[idx]
        return None

    def _flush_fields(self) -> None:
        if self._flush_index < 0 or self._flush_index >= len(self.win.library.scenarios):
            return
        scen = self.win.library.scenarios[self._flush_index]
        name = self.name_input.value.strip() or scen.name
        note = self.note_input.value
        watch, err = parse_watch(self.watch_input.value)
        if err:
            self.status, self.status_kind = err, "error"
            return
        algo = ALGORITHM_REGISTRY[self.algo_list.selected][0] if self.algo_list.items else scen.algorithm
        if (scen.name, scen.note, scen.watch_node, scen.algorithm) != (name, note, watch, algo):
            scen.name = name
            scen.note = note
            scen.watch_node = watch
            scen.algorithm = algo
            self.win.session.library_dirty = True

    def _load_selected(self) -> None:
        self._flush_index = self.list_view.selected if self.win.library.scenarios else -1
        scen = self._selected()
        if scen is None:
            self.preview.set(None, None, False)
            return
        self.name_input.value = scen.name
        self.note_input.value = scen.note
        self.watch_input.value = f"{scen.watch_node[0]}, {scen.watch_node[1]}" if scen.watch_node else ""
        for i, (name, _) in enumerate(ALGORITHM_REGISTRY):
            if name == scen.algorithm:
                self.algo_list.selected = i
                self.algo_list._clamp_scroll()
                break
        self.preview.set(
            scen.map_file, scen.map_path, scen.is_3d,
            scen.start, scen.goal, scen.watch_node, scen.exists(),
        )
        self.win.session.stored_index = self.list_view.selected

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        if self.confirm_delete:
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_y:
                    self._delete()
                    self.confirm_delete = False
                elif event.key in (pygame.K_ESCAPE, pygame.K_n):
                    self.confirm_delete = False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                yes, no = self.win.session.modal_rects
                if yes.collidepoint(event.pos):
                    self._delete()
                    self.confirm_delete = False
                elif no.collidepoint(event.pos):
                    self.confirm_delete = False
            return None

        if self.place_mode:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.place_mode = None
                self.status, self.status_kind = "Placement cancelled", "info"
                return None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                cell = self.preview.cell_at(event.pos)
                scen = self._selected()
                if cell and scen and not scen.is_3d:
                    if self.place_mode == "start":
                        scen.start = cell
                        self.place_mode = "goal"
                        self.status, self.status_kind = f"Start {cell} — click the goal", "info"
                    else:
                        scen.goal = cell
                        self.place_mode = None
                        self.status, self.status_kind = f"Goal {cell}", "info"
                    self.win.session.library_dirty = True
                    self.preview.set(
                        scen.map_file, scen.map_path, scen.is_3d,
                        scen.start, scen.goal, scen.watch_node, scen.exists(),
                    )
            return None

        if self.list_view.handle_event(event) in ("select", "activate"):
            self._flush_fields()
            self._load_selected()
            self._load_list()

        self.name_input.handle_event(event)
        self.note_input.handle_event(event)
        if self.watch_input.handle_event(event):
            watch, err = parse_watch(self.watch_input.value)
            if not err:
                scen = self._selected()
                if scen is not None:
                    scen.watch_node = watch
                    self.win.session.library_dirty = True
                    self.preview.watch = watch

        if self.algo_list.handle_event(event) in ("select", "activate"):
            scen = self._selected()
            if scen is not None:
                scen.algorithm = ALGORITHM_REGISTRY[self.algo_list.selected][0]
                self.win.session.library_dirty = True

        typing = (
            self.name_input.focused
            or self.note_input.focused
            or self.watch_input.focused
        )
        if typing and event.type == pygame.KEYDOWN:
            return None
        if self.buttons[0].handle_event(event):
            return "home"
        if self.buttons[1].handle_event(event):
            scen = self._selected()
            if scen is None:
                self.status, self.status_kind = "No scenario selected", "error"
            elif scen.is_3d:
                self.status, self.status_kind = "3D maps cannot click start/goal", "error"
            else:
                self.place_mode = "start"
                self.status, self.status_kind = "Click the map to set start, then goal", "info"
        if self.buttons[2].handle_event(event):
            if self._selected() is not None:
                self.confirm_delete = True
        if self.buttons[3].handle_event(event):
            return self._continue()
        return None

    def _delete(self) -> None:
        scen = self._selected()
        if scen is None:
            return
        self.win.library.scenarios.pop(self.list_view.selected)
        self.win.session.library_dirty = True
        self.status, self.status_kind = f"Deleted '{scen.name}'", "info"
        self._load_list()
        self._load_selected()

    def _continue(self) -> Optional[str]:
        self._flush_fields()
        scen = self._selected()
        if scen is None:
            self.status, self.status_kind = "No scenarios — create one from New scenario", "error"
            return None
        if not scen.exists():
            self.status, self.status_kind = f"Map not found: {scen.map_file}", "error"
            return None
        self.win.session.scenario = scen
        self.win.session.from_new = False
        return "setup"

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        draw_title(surface, "Stored scenarios", fonts["title"])
        draw_breadcrumb(surface, "Home  >  Stored scenarios", fonts["small"], 36)
        self.preview.draw(surface, fonts["body"])
        x0 = self.win.width - 420
        surface.blit(fonts["small"].render("Scenarios", True, T.MUTED), (x0, 56))
        self.list_view.draw(surface, fonts["small"])
        n = len(self.win.library.scenarios)
        draw_counter(surface, f"{self.list_view.selected + 1 if n else 0} of {n}", fonts["small"], (x0, 274))
        if n == 0:
            empty = fonts["body"].render("No scenarios saved — create one from New scenario.", True, T.MUTED)
            surface.blit(empty, (T.SPACE * 2, self.win.height // 2))
        labels = [("Name", 284), ("Note", 320), ("Watch", 356)]
        for label, y in labels:
            surface.blit(fonts["small"].render(label, True, T.MUTED), (x0, y + 6))
        self.name_input.draw(surface, fonts["small"])
        self.note_input.draw(surface, fonts["small"])
        self.watch_input.draw(surface, fonts["small"])
        surface.blit(fonts["small"].render("Algorithm", True, T.MUTED), (x0, 392))
        self.algo_list.draw(surface, fonts["small"])
        for b in self.buttons:
            b.draw(surface, fonts["small"])
        draw_status(
            surface,
            pygame.Rect(T.SPACE, self.win.height - 52, self.win.width - 440, T.BUTTON_HEIGHT),
            self.status, self.status_kind, fonts["small"],
        )
        if self.confirm_delete:
            scen = self._selected()
            name = scen.name if scen else ""
            yes, no = draw_modal(surface, "Delete scenario?", f"Remove '{name}' from the library.", fonts)
            self.win.session.modal_rects = (yes, no)


class PickMapScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.types: List[str] = []
        self.maps: List[MapInfo] = []
        self.type_list: Optional[ListView] = None
        self.map_list: Optional[ListView] = None
        self.preview: Optional[MapPreview] = None
        self.back: Optional[Button] = None
        self.cont: Optional[Button] = None
        self.status = ""
        self.status_kind = "info"

    def enter(self) -> None:
        w, h = self.win.width, self.win.height
        self.types = list_map_types()
        self.type_list = ListView(pygame.Rect(T.SPACE, 72, 180, h - 140))
        self.type_list.set_items(self.types)
        self.map_list = ListView(pygame.Rect(200, 72, 280, h - 140))
        self.preview = MapPreview(pygame.Rect(496, 72, w - 508, h - 140))
        self.back = Button(pygame.Rect(T.SPACE, h - 52, 120, T.BUTTON_HEIGHT), "Back", "Esc")
        self.cont = Button(pygame.Rect(w - 160, h - 52, 144, T.BUTTON_HEIGHT), "Continue", "Enter", "primary")
        self.status = ""
        self._reload_maps()

    def _reload_maps(self) -> None:
        if not self.types:
            self.maps = []
            self.map_list.set_items([])
            return
        map_type = self.types[self.type_list.selected]
        self.maps = list_maps(map_type)
        self.map_list.set_items([m.map_name for m in self.maps])
        self._update_preview()

    def _selected_map(self) -> Optional[MapInfo]:
        if 0 <= self.map_list.selected < len(self.maps):
            return self.maps[self.map_list.selected]
        return None

    def _update_preview(self) -> None:
        info = self._selected_map()
        if info is None:
            self.preview.set(None, None, False)
            return
        self.preview.set(info.map_rel, info.map_path, info.is_3d, exists=True)

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        action = self.type_list.handle_event(event)
        if action in ("select", "activate"):
            self._reload_maps()
        action = self.map_list.handle_event(event)
        if action == "select":
            self._update_preview()
        elif action == "activate":
            return self._continue()
        if self.back.handle_event(event):
            return "home"
        if self.cont.handle_event(event):
            return self._continue()
        return None

    def _continue(self) -> Optional[str]:
        info = self._selected_map()
        if info is None:
            self.status, self.status_kind = "Pick a map first", "error"
            return None
        self.win.session.map_info = info
        return "pick_scen"

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        draw_title(surface, "New scenario — pick a map", fonts["title"])
        draw_breadcrumb(surface, "Home  >  New scenario  >  Pick map", fonts["small"], 36)
        surface.blit(fonts["small"].render("Type", True, T.MUTED), (T.SPACE, 56))
        surface.blit(fonts["small"].render("Map", True, T.MUTED), (200, 56))
        self.type_list.draw(surface, fonts["small"])
        self.map_list.draw(surface, fonts["small"])
        self.preview.draw(surface, fonts["body"])
        draw_counter(
            surface,
            f"{len(self.maps)} maps",
            fonts["small"],
            (200, self.win.height - 80),
        )
        self.back.draw(surface, fonts["body"])
        self.cont.draw(surface, fonts["body"])
        draw_status(
            surface,
            pygame.Rect(150, self.win.height - 52, 400, T.BUTTON_HEIGHT),
            self.status, self.status_kind, fonts["small"],
        )


class PickScenScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.entries: List[ScenEntry] = []
        self.filtered: List[ScenEntry] = []
        self.preview: Optional[MapPreview] = None
        self.list_view: Optional[ListView] = None
        self.min_input: Optional[TextInput] = None
        self.max_input: Optional[TextInput] = None
        self.start_input: Optional[TextInput] = None
        self.goal_input: Optional[TextInput] = None
        self.back: Optional[Button] = None
        self.cont: Optional[Button] = None
        self.start: Optional[Tuple] = None
        self.goal: Optional[Tuple] = None
        self.place_mode: Optional[str] = None
        self.status = ""
        self.status_kind = "info"

    def _coord_dims(self) -> int:
        info = self.win.session.map_info
        return 3 if info and info.is_3d else 2

    def _filter_inputs(self) -> List[TextInput]:
        fields = [self.min_input, self.max_input, self.start_input, self.goal_input]
        return [field for field in fields if field is not None]

    def enter(self) -> None:
        w, h = self.win.width, self.win.height
        info = self.win.session.map_info
        panel = 420
        self.preview = MapPreview(pygame.Rect(T.SPACE, 72, w - panel - T.SPACE * 2, h - 140))
        x0 = w - panel
        coord_ph = "x, y, z" if info and info.is_3d else "row, col"
        label_w = 48
        field_w = panel - T.SPACE - label_w
        self.min_input = TextInput(pygame.Rect(x0 + 40, 72, 80, T.INPUT_HEIGHT), placeholder="min")
        self.max_input = TextInput(pygame.Rect(x0 + 170, 72, 80, T.INPUT_HEIGHT), placeholder="max")
        self.start_input = TextInput(
            pygame.Rect(x0 + label_w, 108, field_w, T.INPUT_HEIGHT), placeholder=coord_ph,
        )
        self.goal_input = TextInput(
            pygame.Rect(x0 + label_w, 144, field_w, T.INPUT_HEIGHT), placeholder=coord_ph,
        )
        self.list_view = ListView(pygame.Rect(x0, 180, panel - T.SPACE, h - 248))
        self.back = Button(pygame.Rect(T.SPACE, h - 52, 120, T.BUTTON_HEIGHT), "Back", "Esc")
        self.cont = Button(pygame.Rect(w - 160, h - 52, 144, T.BUTTON_HEIGHT), "Continue", "Enter", "primary")
        self.place_mode = None
        self.start = None
        self.goal = None
        self.status = "Click the map for start then goal, or pick a .scen row"
        self.status_kind = "info"
        try:
            self.entries = load_scen_entries(info.map_rel) if info else []
        except Exception as exc:
            self.entries = []
            self.status, self.status_kind = f"Failed to load scenarios: {exc}", "error"
        if info and info.is_3d:
            self.status = "3D map — pick a scenario from the list (no click preview)"
        self._apply_filter()
        self._update_preview()

    def _apply_filter(self) -> None:
        min_c, err_a = parse_cost(self.min_input.value)
        max_c, err_b = parse_cost(self.max_input.value)
        dims = self._coord_dims()
        start_f, err_c = parse_coord(self.start_input.value, dims)
        goal_f, err_d = parse_coord(self.goal_input.value, dims)
        err = err_a or err_b or err_c or err_d
        if err:
            self.status, self.status_kind = err, "error"
            return
        self.filtered = [
            e for e in self.entries
            if (min_c is None or e.optimal_cost >= min_c)
            and (max_c is None or e.optimal_cost <= max_c)
            and (start_f is None or e.start == start_f)
            and (goal_f is None or e.goal == goal_f)
        ]
        self.list_view.set_items([e.label() for e in self.filtered])

    def _update_preview(self) -> None:
        info = self.win.session.map_info
        if info is None:
            return
        self.preview.set(info.map_rel, info.map_path, info.is_3d, self.start, self.goal, exists=True)

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        info = self.win.session.map_info
        if self.place_mode:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.place_mode = None
                return None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                cell = self.preview.cell_at(event.pos)
                if cell:
                    if self.place_mode == "start":
                        self.start = cell
                        self.place_mode = "goal"
                        self.status, self.status_kind = f"Start {cell} — click the goal", "info"
                    else:
                        self.goal = cell
                        self.place_mode = None
                        self.status, self.status_kind = f"Goal {cell}", "info"
                    self._update_preview()
            return None

        changed = False
        for field in self._filter_inputs():
            if field.handle_event(event):
                changed = True
        if changed:
            self._apply_filter()

        typing = any(field.focused for field in self._filter_inputs())
        if typing and event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._apply_filter()
            return None

        action = None if typing else self.list_view.handle_event(event)
        if action in ("select", "activate") and self.filtered:
            entry = self.filtered[self.list_view.selected]
            self.start, self.goal = entry.start, entry.goal
            self.status, self.status_kind = f"From .scen  cost {entry.optimal_cost}", "info"
            self._update_preview()
            if action == "activate":
                return self._continue()

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and info and not info.is_3d:
            cell = self.preview.cell_at(event.pos)
            if cell:
                if self.start is None or (self.start is not None and self.goal is not None):
                    self.start, self.goal = cell, None
                    self.status, self.status_kind = f"Start {cell} — click the goal", "info"
                else:
                    self.goal = cell
                    self.status, self.status_kind = f"Goal {cell}", "info"
                self._update_preview()

        if self.back.handle_event(event):
            return "pick_map"
        if self.cont.handle_event(event):
            return self._continue()
        return None

    def _continue(self) -> Optional[str]:
        info = self.win.session.map_info
        if info is None:
            return "pick_map"
        if self.start is None or self.goal is None:
            self.status, self.status_kind = "Pick start and goal first", "error"
            return None
        name = f"{info.map_name} {self.start} -> {self.goal}"
        self.win.session.scenario = Scenario(
            name=name,
            map_file=info.map_rel,
            start=self.start,
            goal=self.goal,
            algorithm="MxbaMG",
        )
        self.win.session.from_new = True
        return "setup"

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        info = self.win.session.map_info
        title = info.map_name if info else "Pick scenario"
        draw_title(surface, f"New scenario — {title}", fonts["title"])
        draw_breadcrumb(surface, "Home  >  New scenario  >  Pick map  >  Pick scen", fonts["small"], 36)
        self.preview.draw(surface, fonts["body"])
        x0 = self.win.width - 420
        surface.blit(fonts["small"].render("Min", True, T.MUTED), (x0, 78))
        surface.blit(fonts["small"].render("Max", True, T.MUTED), (x0 + 130, 78))
        surface.blit(fonts["small"].render("Start", True, T.MUTED), (x0, 114))
        surface.blit(fonts["small"].render("Goal", True, T.MUTED), (x0, 150))
        self.min_input.draw(surface, fonts["small"])
        self.max_input.draw(surface, fonts["small"])
        self.start_input.draw(surface, fonts["small"])
        self.goal_input.draw(surface, fonts["small"])
        self.list_view.draw(surface, fonts["small"])
        draw_counter(
            surface,
            f"{len(self.filtered)} of {len(self.entries)} scenarios",
            fonts["small"],
            (x0, self.win.height - 80),
        )
        self.back.draw(surface, fonts["body"])
        self.cont.draw(surface, fonts["body"])
        draw_status(
            surface,
            pygame.Rect(150, self.win.height - 52, self.win.width - 330, T.BUTTON_HEIGHT),
            self.status, self.status_kind, fonts["small"],
        )


class RunSetupScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.algo_list: Optional[ListView] = None
        self.watch_box: Optional[Checkbox] = None
        self.admis_box: Optional[Checkbox] = None
        self.name_input: Optional[TextInput] = None
        self.timeout_input: Optional[TextInput] = None
        self.buttons: List[Button] = []
        self.status = ""
        self.status_kind = "info"

    def enter(self) -> None:
        w, h = self.win.width, self.win.height
        scen = self.win.session.scenario
        self.algo_list = ListView(pygame.Rect(T.SPACE, 200, 280, h - 280))
        self.algo_list.set_items([name for name, _ in ALGORITHM_REGISTRY])
        if scen:
            for i, (name, _) in enumerate(ALGORITHM_REGISTRY):
                if name == scen.algorithm:
                    self.algo_list.selected = i
                    self.algo_list._clamp_scroll()
                    break
        self.watch_box = Checkbox(pygame.Rect(320, 210, 400, 28), "Watch node (HeuristicWatch)", False)
        self.admis_box = Checkbox(pygame.Rect(320, 246, 400, 28), "Admissibility check", False)
        if scen and scen.watch_node:
            self.watch_box.checked = True
        self.name_input = TextInput(
            pygame.Rect(320, 300, 280, T.INPUT_HEIGHT),
            value=scen.name if scen else "",
            placeholder="name to save",
        )
        self.timeout_input = TextInput(
            pygame.Rect(320, 362, 120, T.INPUT_HEIGHT),
            value="600",
        )
        viz_disabled = bool(scen and scen.is_3d)
        self.buttons = [
            Button(pygame.Rect(T.SPACE, h - 52, 120, T.BUTTON_HEIGHT), "Back", "Esc"),
            Button(
                pygame.Rect(320, 420, 220, 48),
                "Visualize",
                "V",
                "primary",
                disabled=viz_disabled,
                disabled_reason="3D map — no visualizer",
            ),
            Button(pygame.Rect(560, 420, 220, 48), "Fast run", "F", "primary"),
            Button(pygame.Rect(612, 296, 180, T.BUTTON_HEIGHT), "Save to library"),
        ]
        self.status = "3D map — no visualizer" if viz_disabled else ""
        self.status_kind = "info"

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        typing = self.name_input.focused or self.timeout_input.focused
        self.algo_list.handle_event(event)
        self.watch_box.handle_event(event)
        self.admis_box.handle_event(event)
        self.name_input.handle_event(event)
        self.timeout_input.handle_event(event)

        if typing and event.type == pygame.KEYDOWN:
            return None

        if self.buttons[0].handle_event(event):
            return "pick_scen" if self.win.session.from_new else "stored"
        if self.buttons[3].handle_event(event) and self.win.session.from_new:
            return self._save()
        if self.buttons[1].handle_event(event):
            return self._run(MODE_VISUALIZE)
        if self.buttons[2].handle_event(event):
            return self._run(MODE_FAST)
        return None

    def _save(self) -> Optional[str]:
        scen = self.win.session.scenario
        if scen is None:
            return None
        name = self.name_input.value.strip()
        if not name:
            self.status, self.status_kind = "Enter a name before saving", "error"
            return None
        scen.name = name
        scen.algorithm = ALGORITHM_REGISTRY[self.algo_list.selected][0]
        self.win.library.scenarios.append(scen)
        self.win.session.library_dirty = True
        self.win.session.from_new = False
        self.win.save_library()
        self.status, self.status_kind = f"Saved '{name}' to the library", "info"
        return None

    def _run(self, mode: str) -> Optional[str]:
        scen = self.win.session.scenario
        if scen is None:
            self.status, self.status_kind = "No scenario selected", "error"
            return None
        name, cls = ALGORITHM_REGISTRY[self.algo_list.selected]
        scen.algorithm = name
        if self.name_input.value.strip():
            scen.name = self.name_input.value.strip()
        timeout_seconds = 600
        if mode == MODE_FAST:
            try:
                timeout_seconds = int(self.timeout_input.value.strip())
            except ValueError:
                self.status, self.status_kind = "Timeout must be a number", "error"
                return None
            if timeout_seconds < 1:
                self.status, self.status_kind = "Timeout must be >= 1", "error"
                return None
        self.win.session.request = LaunchRequest(
            scenario=scen,
            algorithm_class=cls,
            algorithm_name=name,
            mode=mode,
            watch_enabled=self.watch_box.checked,
            verify_admissibility=self.admis_box.checked,
            timeout_seconds=timeout_seconds,
        )
        return "run_viz" if mode == MODE_VISUALIZE else "run_fast"

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        scen = self.win.session.scenario
        draw_title(surface, "Run setup", fonts["title"])
        crumb = "Home  >  New scenario  >  Run setup" if self.win.session.from_new else "Home  >  Stored  >  Run setup"
        draw_breadcrumb(surface, crumb, fonts["small"], 36)
        y = 72
        if scen:
            lines = [
                f"Map: {scen.map_file}",
                f"Start: {scen.start}    Goal: {scen.goal}",
                f"Watch: {scen.watch_node or 'none'}",
                f"Note: {scen.note or '(none)'}",
            ]
            for line in lines:
                surface.blit(fonts["body"].render(line, True, T.TEXT), (T.SPACE * 2, y))
                y += 22
        surface.blit(fonts["small"].render("Algorithm", True, T.MUTED), (T.SPACE, 184))
        self.algo_list.draw(surface, fonts["small"])
        self.watch_box.draw(surface, fonts["body"])
        self.admis_box.draw(surface, fonts["body"])
        if self.win.session.from_new:
            surface.blit(fonts["small"].render("Save as", True, T.MUTED), (320, 284))
            self.name_input.draw(surface, fonts["small"])
            self.buttons[3].draw(surface, fonts["small"])
        surface.blit(fonts["small"].render("Timeout (seconds)", True, T.MUTED), (320, 344))
        self.timeout_input.draw(surface, fonts["small"])
        self.buttons[1].draw(surface, fonts["body"])
        self.buttons[2].draw(surface, fonts["body"])
        if self.buttons[1].disabled:
            surface.blit(
                fonts["small"].render(self.buttons[1].disabled_reason, True, T.MUTED),
                (320, 478),
            )
        self.buttons[0].draw(surface, fonts["body"])
        draw_status(
            surface,
            pygame.Rect(150, self.win.height - 52, 700, T.BUTTON_HEIGHT),
            self.status, self.status_kind, fonts["small"],
        )


class RunningScreen:
    def __init__(self, win) -> None:
        self.win = win

    def enter(self) -> None:
        pass

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        return None

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        req = self.win.session.request
        draw_title(surface, "Running…", fonts["title"])
        if req:
            lines = [
                f"{req.algorithm_name} on {req.scenario.map_name}",
                f"{req.scenario.start} -> {req.scenario.goal}",
                "Check the console for progress.",
            ]
            for i, line in enumerate(lines):
                surface.blit(fonts["body"].render(line, True, T.TEXT), (T.SPACE * 2, 80 + i * 28))


class RunDoneScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.cont: Optional[Button] = None

    def enter(self) -> None:
        self.cont = Button(
            pygame.Rect(self.win.width // 2 - 140, 320, 280, 52),
            "Continue", "Enter", "primary",
        )

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        if self.cont.handle_event(event):
            return "stats"
        return None

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        draw_title(surface, "Run finished", fonts["title"])
        surface.blit(
            fonts["body"].render("The search completed. Continue for the statistics report.", True, T.TEXT),
            (T.SPACE * 2, 80),
        )
        req = self.win.session.request
        stats = self.win.session.last_stats or {}
        if req:
            surface.blit(
                fonts["body"].render(
                    f"{req.algorithm_name}  cost {stats.get('cost', '?')}  time {stats.get('time', '?')}s",
                    True, T.ACCENT,
                ),
                (T.SPACE * 2, 120),
            )
        self.cont.draw(surface, fonts["body"])


class StatsScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.buttons: List[Button] = []

    def enter(self) -> None:
        h = self.win.height
        self.buttons = [
            Button(pygame.Rect(T.SPACE, h - 52, 140, T.BUTTON_HEIGHT), "Run again", "R", "primary"),
            Button(pygame.Rect(160, h - 52, 160, T.BUTTON_HEIGHT), "Back to menu", "Esc"),
            Button(pygame.Rect(340, h - 52, 100, T.BUTTON_HEIGHT), "Quit", "Q"),
        ]

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        if self.buttons[0].handle_event(event):
            return "setup"
        if self.buttons[1].handle_event(event):
            return "home"
        if self.buttons[2].handle_event(event):
            return "quit"
        return None

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        draw_title(surface, "Statistics report", fonts["title"])
        draw_breadcrumb(surface, "Home  >  Run  >  Report", fonts["small"], 36)
        stats = self.win.session.last_stats or {}
        x, y = T.SPACE * 2, 72
        col_w = 360
        col = 0
        for heading, fields in STAT_GROUPS:
            rows = [(label, stats[key]) for key, label in fields if key in stats]
            if not rows:
                continue
            if y + 40 + len(rows) * 22 > self.win.height - 70:
                col += 1
                y = 72
                x = T.SPACE * 2 + col * col_w
            surface.blit(fonts["body"].render(heading, True, T.ACCENT), (x, y))
            y += 26
            for label, value in rows:
                surface.blit(fonts["body"].render(f"{label}", True, T.MUTED), (x, y))
                surface.blit(fonts["body"].render(str(value), True, T.TEXT), (x + 200, y))
                y += 22
            y += 12
        footer = fonts["small"].render("This run was appended to tests/results.csv", True, T.MUTED)
        surface.blit(footer, (T.SPACE * 2, self.win.height - 80))
        for b in self.buttons:
            b.draw(surface, fonts["body"])


class ErrorScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.back: Optional[Button] = None

    def enter(self) -> None:
        self.back = Button(
            pygame.Rect(T.SPACE, self.win.height - 52, 160, T.BUTTON_HEIGHT),
            "Back to menu", "Esc", "primary",
        )

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        if self.back.handle_event(event):
            return "home"
        return None

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        draw_title(surface, "Run failed", fonts["title"])
        draw_breadcrumb(surface, "Home  >  Error", fonts["small"], 36)
        msg = self.win.session.error_message or "Unknown error"
        for i, line in enumerate(wrap_text(msg, fonts["body"], self.win.width - 40)[:4]):
            surface.blit(fonts["body"].render(line, True, T.ERROR), (T.SPACE * 2, 72 + i * 22))
        tb = self.win.session.error_traceback or ""
        lines = tb.strip().splitlines()[-10:]
        y = 180
        surface.blit(fonts["small"].render("Traceback (last lines) — full text is in the console", True, T.MUTED), (T.SPACE * 2, y))
        y += 24
        for line in lines:
            if y > self.win.height - 80:
                break
            shown = line if len(line) < 110 else line[:109] + "~"
            surface.blit(fonts["small"].render(shown, True, T.TEXT), (T.SPACE * 2, y))
            y += 18
        self.back.draw(surface, fonts["body"])
