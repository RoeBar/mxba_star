"""Benchmark wizard screens: pick a list, generate one, set up, run, stats."""

import os
from datetime import datetime
from typing import List, Optional, Sequence, Set

import pygame

from core.algorithm_registry import ALGORITHM_REGISTRY
from core.launcher.benchmark_control import (
    RAW_NAME,
    RUNS_DIR,
    BenchmarkConfig,
    BenchmarkProcess,
    ListInfo,
    RunInfo,
    aggregate_raw_csv,
    count_timeout_pairs,
    find_benchmark_python,
    generate_list,
    list_runs,
    list_scenario_lists,
    load_config,
    run_dir_for,
    sanitize_run_name,
)
from core.launcher.scen_browser import list_map_types
from gui.launcher import theme as T
from gui.launcher.widgets import (
    Button,
    ListView,
    TextInput,
    draw_breadcrumb,
    draw_modal,
    draw_status,
    draw_title,
)


def _typing(inputs: Sequence[Optional[TextInput]]) -> bool:
    return any(i is not None and i.focused for i in inputs)


class ToggleList:
    """ListView whose rows are prefixed [x] / [ ] and toggle on click or Space."""

    def __init__(self, rect: pygame.Rect, names: Sequence[str], checked: Optional[Set[int]] = None) -> None:
        self.view = ListView(rect)
        self.names = list(names)
        self.checked: Set[int] = set(checked or set())
        self._refresh()

    def _refresh(self) -> None:
        labels = []
        for i, name in enumerate(self.names):
            mark = "[x]" if i in self.checked else "[ ]"
            labels.append(f"{mark}  {name}")
        self.view.set_items(labels, keep_selection=True)

    def selected_names(self) -> List[str]:
        return [self.names[i] for i in sorted(self.checked) if 0 <= i < len(self.names)]

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        action = self.view.handle_event(event)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and action in ("select", "activate"):
            self._toggle(self.view.selected)
            return "toggle"
        if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE and self.view.focused:
            self._toggle(self.view.selected)
            return "toggle"
        return action

    def _toggle(self, index: int) -> None:
        if index < 0 or index >= len(self.names):
            return
        if index in self.checked:
            self.checked.discard(index)
        else:
            self.checked.add(index)
        self._refresh()

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        self.view.draw(surface, font)


def _launch(win, config: BenchmarkConfig) -> Optional[str]:
    try:
        proc = BenchmarkProcess()
        proc.start(config, resume=True)
    except Exception as exc:
        win.session.error_message = f"{type(exc).__name__}: {exc}"
        win.session.error_traceback = str(exc)
        return "error"
    win.session.bench_config = config
    win.session.bench_process = proc
    win.session.bench_resume = True
    return "bench_running"


class BenchPickScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.lists: List[ListInfo] = []
        self.runs: List[RunInfo] = []
        self.list_view: Optional[ListView] = None
        self.run_view: Optional[ListView] = None
        self.buttons: List[Button] = []
        self.status = ""
        self.status_kind = "info"

    def enter(self) -> None:
        w, h = self.win.width, self.win.height
        self.lists = list_scenario_lists()
        self.runs = list_runs()
        self.list_view = ListView(pygame.Rect(T.SPACE, 88, w // 2 - 20, h - 180))
        self.run_view = ListView(pygame.Rect(w // 2 + 4, 88, w // 2 - 20, h - 180))
        self.list_view.set_items([
            f"{info.name}  —  {info.rows} scenarios  —  {', '.join(info.map_types) or '?'}"
            for info in self.lists
        ])
        self.run_view.set_items([
            self._run_label(r) for r in self.runs
        ])
        self.run_view.focused = False
        wanted = getattr(self.win.session, "bench_list_file", "") or ""
        if wanted:
            for i, info in enumerate(self.lists):
                if info.rel_path == wanted or info.name == wanted:
                    self.list_view.selected = i
                    self.list_view._clamp_scroll()
                    break
        self.buttons = [
            Button(pygame.Rect(T.SPACE, h - 52, 110, T.BUTTON_HEIGHT), "Back", "Esc"),
            Button(pygame.Rect(126, h - 52, 140, T.BUTTON_HEIGHT), "New list", "N", "primary"),
            Button(pygame.Rect(274, h - 52, 180, T.BUTTON_HEIGHT), "Start list", "Enter", "primary"),
            Button(pygame.Rect(462, h - 52, 130, T.BUTTON_HEIGHT), "Resume", "R"),
            Button(pygame.Rect(600, h - 52, 200, T.BUTTON_HEIGHT), "Retry timeouts", "T"),
        ]
        self.status = getattr(self.win.session, "bench_pick_banner", "") or ""
        self.status_kind = getattr(self.win.session, "bench_pick_banner_kind", "info") or "info"
        self.win.session.bench_pick_banner = ""

    def _run_label(self, run: RunInfo) -> str:
        state = "finished" if run.finished else "stopped"
        if not run.resumable:
            state = "external run"
        return f"{run.run_name}  —  {run.done_pairs} done  —  {state}"

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        left = self.list_view.handle_event(event)
        if left:
            self.run_view.focused = False
        right = self.run_view.handle_event(event)
        if right:
            self.list_view.focused = False
        if self.buttons[0].handle_event(event):
            return "home"
        if self.buttons[1].handle_event(event):
            return "bench_new_list"
        if self.buttons[2].handle_event(event):
            return self._start_list()
        if self.buttons[3].handle_event(event):
            return self._resume_run()
        if self.buttons[4].handle_event(event):
            return self._retry_timeouts()
        return None

    def _selected_list(self) -> Optional[ListInfo]:
        if not self.lists:
            return None
        idx = self.list_view.selected
        if 0 <= idx < len(self.lists):
            return self.lists[idx]
        return None

    def _selected_run(self) -> Optional[RunInfo]:
        if not self.runs:
            return None
        idx = self.run_view.selected
        if 0 <= idx < len(self.runs):
            return self.runs[idx]
        return None

    def _start_list(self) -> Optional[str]:
        info = self._selected_list()
        if info is None:
            self.status, self.status_kind = "Select a scenario list first", "error"
            return None
        self.win.session.bench_list_file = info.rel_path
        self.win.session.bench_resume = False
        return "bench_setup"

    def _resume_run(self) -> Optional[str]:
        run = self._selected_run()
        if run is None:
            self.status, self.status_kind = "Select a previous run first", "error"
            return None
        if not run.resumable:
            self.status, self.status_kind = "That run has no launcher_config.json (external run)", "error"
            return None
        if run.finished:
            self.status, self.status_kind = "Run already finished — the runner will regenerate the summary", "info"
        try:
            config = load_config(os.path.join(RUNS_DIR, run.run_name))
        except Exception as exc:
            self.status, self.status_kind = f"Could not load config: {exc}", "error"
            return None
        self.win.session.bench_list_file = config.list_file
        self.win.session.bench_resume = True
        return _launch(self.win, config)

    def _retry_timeouts(self) -> Optional[str]:
        run = self._selected_run()
        if run is None:
            self.status, self.status_kind = "Select a previous run first", "error"
            return None
        if not run.resumable:
            self.status, self.status_kind = "That run has no launcher_config.json (external run)", "error"
            return None
        self.win.session.bench_retry_run = run.run_name
        return "bench_retry"

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        draw_title(surface, "Benchmark", fonts["title"])
        draw_breadcrumb(surface, "Home  >  Benchmark", fonts["small"], 36)
        surface.blit(fonts["small"].render("Scenario lists", True, T.MUTED), (T.SPACE, 68))
        surface.blit(fonts["small"].render("Previous runs", True, T.MUTED), (self.win.width // 2 + 4, 68))
        self.list_view.draw(surface, fonts["small"])
        self.run_view.draw(surface, fonts["small"])
        for b in self.buttons:
            b.draw(surface, fonts["body"])
        draw_status(
            surface,
            pygame.Rect(816, self.win.height - 52, self.win.width - 832, T.BUTTON_HEIGHT),
            self.status, self.status_kind, fonts["small"],
        )


class BenchNewListScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.type_list: Optional[ToggleList] = None
        self.maps_input: Optional[TextInput] = None
        self.scens_input: Optional[TextInput] = None
        self.min_input: Optional[TextInput] = None
        self.max_input: Optional[TextInput] = None
        self.name_input: Optional[TextInput] = None
        self.buttons: List[Button] = []
        self.status = "Space or click toggles a map type"
        self.status_kind = "info"

    def enter(self) -> None:
        w, h = self.win.width, self.win.height
        types = list_map_types()
        self.type_list = ToggleList(pygame.Rect(T.SPACE, 88, 280, h - 180), types)
        self.maps_input = TextInput(pygame.Rect(320, 110, 120, T.INPUT_HEIGHT), "5")
        self.scens_input = TextInput(pygame.Rect(320, 170, 120, T.INPUT_HEIGHT), "10")
        self.min_input = TextInput(pygame.Rect(320, 230, 120, T.INPUT_HEIGHT), "120")
        self.max_input = TextInput(pygame.Rect(460, 230, 120, T.INPUT_HEIGHT), "250")
        self.name_input = TextInput(
            pygame.Rect(320, 300, 420, T.INPUT_HEIGHT),
            "",
            placeholder="auto: gui_<types>_minN_maxN.csv",
        )
        self.buttons = [
            Button(pygame.Rect(T.SPACE, h - 52, 120, T.BUTTON_HEIGHT), "Back", "Esc"),
            Button(pygame.Rect(160, h - 52, 180, T.BUTTON_HEIGHT), "Generate", "Enter", "primary"),
        ]
        self.status = "Space or click toggles a map type"
        self.status_kind = "info"

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        typing = _typing([self.maps_input, self.scens_input, self.min_input, self.max_input, self.name_input])
        if not typing:
            self.type_list.handle_event(event)
        for field in (self.maps_input, self.scens_input, self.min_input, self.max_input, self.name_input):
            field.handle_event(event)
        if typing and event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._generate()
            return None
        if self.buttons[0].handle_event(event):
            return "bench_pick"
        if self.buttons[1].handle_event(event):
            return self._generate()
        return None

    def _generate(self) -> Optional[str]:
        types = self.type_list.selected_names()
        try:
            maps_n = int(self.maps_input.value.strip())
            scens_n = int(self.scens_input.value.strip())
            min_c = float(self.min_input.value.strip())
            max_c = float(self.max_input.value.strip())
        except ValueError:
            self.status, self.status_kind = "Maps, scenarios, min, and max must be numbers", "error"
            return None
        name = self.name_input.value.strip()
        if not name:
            slug = "-".join(types) if types else "list"
            name = f"gui_{slug}_min{int(min_c)}_max{int(max_c)}.csv"
        try:
            rel, stats = generate_list(types, maps_n, scens_n, min_c, max_c, name)
        except ValueError as exc:
            self.status, self.status_kind = str(exc), "error"
            return None
        self.win.session.bench_list_file = rel
        self.win.session.bench_pick_banner = f"Wrote {stats['rows']} scenarios to {rel}"
        self.win.session.bench_pick_banner_kind = "info"
        return "bench_pick"

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        draw_title(surface, "New scenario list", fonts["title"])
        draw_breadcrumb(surface, "Home  >  Benchmark  >  New list", fonts["small"], 36)
        surface.blit(fonts["small"].render("Map types  (Space / click)", True, T.MUTED), (T.SPACE, 68))
        self.type_list.draw(surface, fonts["small"])
        labels = [
            (110, "Maps per type"),
            (170, "Scenarios per map"),
            (230, "Cost band  min / max"),
            (300, "Output name"),
        ]
        for y, text in labels:
            surface.blit(fonts["small"].render(text, True, T.MUTED), (320, y - 18))
        self.maps_input.draw(surface, fonts["small"])
        self.scens_input.draw(surface, fonts["small"])
        self.min_input.draw(surface, fonts["small"])
        self.max_input.draw(surface, fonts["small"])
        self.name_input.draw(surface, fonts["small"])
        for b in self.buttons:
            b.draw(surface, fonts["body"])
        draw_status(
            surface,
            pygame.Rect(360, self.win.height - 52, self.win.width - 380, T.BUTTON_HEIGHT),
            self.status, self.status_kind, fonts["small"],
        )


class BenchSetupScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.algo_list: Optional[ToggleList] = None
        self.cores_input: Optional[TextInput] = None
        self.timeout_input: Optional[TextInput] = None
        self.max_input: Optional[TextInput] = None
        self.name_input: Optional[TextInput] = None
        self.buttons: List[Button] = []
        self.status = ""
        self.status_kind = "info"
        self.confirm_existing = False
        self.list_summary = ""
        self.exe_caption = ""
        self.is_pypy = True

    def enter(self) -> None:
        w, h = self.win.width, self.win.height
        names = [name for name, _ in ALGORITHM_REGISTRY]
        checked = {i for i, name in enumerate(names) if name == "MxbaMG"}
        self.algo_list = ToggleList(pygame.Rect(T.SPACE, 110, 300, h - 200), names, checked)
        self.cores_input = TextInput(pygame.Rect(340, 130, 120, T.INPUT_HEIGHT), "2")
        self.timeout_input = TextInput(pygame.Rect(340, 190, 120, T.INPUT_HEIGHT), "300")
        self.max_input = TextInput(pygame.Rect(340, 250, 120, T.INPUT_HEIGHT), "250")
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        self.name_input = TextInput(pygame.Rect(340, 310, 320, T.INPUT_HEIGHT), f"run_{stamp}")
        self.buttons = [
            Button(pygame.Rect(T.SPACE, h - 52, 120, T.BUTTON_HEIGHT), "Back", "Esc"),
            Button(pygame.Rect(160, h - 52, 220, T.BUTTON_HEIGHT), "Start benchmark", "Enter", "primary"),
        ]
        list_file = getattr(self.win.session, "bench_list_file", "") or ""
        rows = 0
        for info in list_scenario_lists():
            if info.rel_path == list_file:
                rows = info.rows
                break
        self.list_summary = f"{list_file}  —  {rows} scenarios"
        exe, is_pypy = find_benchmark_python()
        self.is_pypy = is_pypy
        if is_pypy:
            self.exe_caption = f"PyPy: {exe}"
        else:
            self.exe_caption = f"CPython fallback (slower): {exe}"
        self.status = "" if is_pypy else "No .venv-pypy found — the run will use CPython"
        self.status_kind = "info" if is_pypy else "error"
        self.confirm_existing = False

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        if self.confirm_existing:
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_y:
                    self.confirm_existing = False
                    return self._start(force_resume=True)
                if event.key == pygame.K_ESCAPE:
                    self.confirm_existing = False
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                yes, no = self.win.session.modal_rects
                if yes.collidepoint(event.pos):
                    self.confirm_existing = False
                    return self._start(force_resume=True)
                if no.collidepoint(event.pos):
                    self.confirm_existing = False
            return None

        typing = _typing([self.cores_input, self.timeout_input, self.max_input, self.name_input])
        if not typing:
            self.algo_list.handle_event(event)
        for field in (self.cores_input, self.timeout_input, self.max_input, self.name_input):
            field.handle_event(event)
        if typing and event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._start()
            return None
        if self.buttons[0].handle_event(event):
            return "bench_pick"
        if self.buttons[1].handle_event(event):
            return self._start()
        return None

    def _parse_config(self) -> Optional[BenchmarkConfig]:
        algos = self.algo_list.selected_names()
        if not algos:
            self.status, self.status_kind = "Pick at least one algorithm", "error"
            return None
        list_file = getattr(self.win.session, "bench_list_file", "") or ""
        if not list_file:
            self.status, self.status_kind = "No scenario list selected", "error"
            return None
        try:
            cores = int(self.cores_input.value.strip())
            timeout = int(self.timeout_input.value.strip())
            max_cost = float(self.max_input.value.strip())
        except ValueError:
            self.status, self.status_kind = "Cores, timeout, and max cost must be numbers", "error"
            return None
        try:
            name = sanitize_run_name(self.name_input.value)
        except ValueError as exc:
            self.status, self.status_kind = str(exc), "error"
            return None
        return BenchmarkConfig(
            list_file=list_file,
            algorithms=algos,
            cores=cores,
            timeout=timeout,
            max_cost=max_cost,
            run_name=name,
        )

    def _start(self, force_resume: bool = False) -> Optional[str]:
        config = self._parse_config()
        if config is None:
            return None
        existing = run_dir_for(config.run_name)
        if os.path.isdir(existing) and not force_resume:
            self.confirm_existing = True
            return None
        self.win.session.bench_resume = force_resume
        return _launch(self.win, config)

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        draw_title(surface, "Benchmark setup", fonts["title"])
        draw_breadcrumb(surface, "Home  >  Benchmark  >  Setup", fonts["small"], 36)
        surface.blit(fonts["small"].render(self.list_summary, True, T.TEXT), (T.SPACE, 68))
        surface.blit(fonts["small"].render("Algorithms  (Space / click)", True, T.MUTED), (T.SPACE, 90))
        self.algo_list.draw(surface, fonts["small"])
        for y, text in ((130, "Cores"), (190, "Timeout (seconds)"), (250, "Max cost"), (310, "Run name")):
            surface.blit(fonts["small"].render(text, True, T.MUTED), (340, y - 18))
        self.cores_input.draw(surface, fonts["small"])
        self.timeout_input.draw(surface, fonts["small"])
        self.max_input.draw(surface, fonts["small"])
        self.name_input.draw(surface, fonts["small"])
        cap_color = T.TEXT if self.is_pypy else T.ERROR
        surface.blit(fonts["small"].render(self.exe_caption, True, cap_color), (340, 360))
        for b in self.buttons:
            b.draw(surface, fonts["body"])
        draw_status(
            surface,
            pygame.Rect(400, self.win.height - 52, self.win.width - 420, T.BUTTON_HEIGHT),
            self.status, self.status_kind, fonts["small"],
        )
        if self.confirm_existing:
            self.win.session.modal_rects = draw_modal(
                surface,
                "Run folder exists",
                "A folder with this run name already exists. Resume that run instead of starting a new one?",
                fonts,
                yes_label="Resume  [Y]",
                no_label="Cancel  [Esc]",
            )


class BenchRunningScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.stop_btn: Optional[Button] = None
        self.cont_btn: Optional[Button] = None
        self.back_btn: Optional[Button] = None
        self.status = ""
        self.status_kind = "info"
        self._settled = False

    def enter(self) -> None:
        h = self.win.height
        self.stop_btn = Button(pygame.Rect(T.SPACE, h - 52, 140, T.BUTTON_HEIGHT), "Stop", "S", "danger")
        self.cont_btn = Button(pygame.Rect(160, h - 52, 160, T.BUTTON_HEIGHT), "Continue", "C", "primary")
        self.back_btn = Button(pygame.Rect(340, h - 52, 180, T.BUTTON_HEIGHT), "Back to menu", "Esc")
        self.status = ""
        self.status_kind = "info"
        self._settled = False

    def tick(self) -> Optional[str]:
        proc = self.win.session.bench_process
        if proc is None:
            return None
        snap = proc.snapshot()
        if snap.running or self._settled:
            return None
        if snap.user_stopped:
            self._settled = True
            self.status, self.status_kind = "Stopped — Continue resumes from the saved CSV", "info"
            return None
        self._settled = True
        if snap.finished_ok:
            return "bench_stats"
        code = snap.exit_code if snap.exit_code is not None else -1
        tail = snap.recent_lines[-15:]
        self.win.session.error_message = f"Benchmark process exited with code {code}"
        self.win.session.error_traceback = "\n".join(tail) if tail else "(no output)"
        return "error"

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        proc = self.win.session.bench_process
        snap = proc.snapshot() if proc is not None else None
        running = bool(snap and snap.running)

        if running:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.status, self.status_kind = "Stop the benchmark first", "error"
                return None
            if self.stop_btn.handle_event(event):
                if proc is not None:
                    proc.stop()
                    self.status, self.status_kind = "Stopping…", "info"
                    self._settled = False
                return None
            return None

        if self.cont_btn.handle_event(event):
            config = self.win.session.bench_config
            if config is None:
                self.status, self.status_kind = "No config to resume", "error"
                return None
            self._settled = False
            return _launch(self.win, config)
        if self.back_btn.handle_event(event):
            return "home"
        return None

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        proc = self.win.session.bench_process
        snap = proc.snapshot() if proc is not None else None
        config = self.win.session.bench_config
        draw_title(surface, "Benchmark running", fonts["title"])
        draw_breadcrumb(surface, "Home  >  Benchmark  >  Run", fonts["small"], 36)

        name = config.run_name if config else "?"
        algos = ", ".join(config.algorithms) if config else "?"
        interp = ""
        if snap:
            tag = "PyPy" if snap.is_pypy else "CPython"
            interp = f"{tag}: {snap.interpreter}"
        surface.blit(fonts["body"].render(f"{name}    {algos}", True, T.TEXT), (T.SPACE * 2, 68))
        surface.blit(fonts["small"].render(interp, True, T.MUTED), (T.SPACE * 2, 92))

        done = snap.done if snap else 0
        total = snap.total if snap else 0
        errors = snap.errors if snap else 0
        csv_done = snap.csv_done if snap else 0
        elapsed = snap.elapsed if snap else 0.0
        running = bool(snap and snap.running)

        bar = pygame.Rect(T.SPACE * 2, 124, self.win.width - 32, 18)
        pygame.draw.rect(surface, T.PANEL_ALT, bar)
        if total > 0:
            fill_w = int(bar.width * min(1.0, done / total))
            pygame.draw.rect(surface, T.PRIMARY, pygame.Rect(bar.x, bar.y, fill_w, bar.height))
        pygame.draw.rect(surface, (70, 70, 70), bar, 1)

        if snap is None or (running and total == 0 and done == 0):
            progress = "starting…"
        else:
            progress = f"{done} / {total} this session    saved pairs: {csv_done}"
        surface.blit(fonts["body"].render(progress, True, T.TEXT), (T.SPACE * 2, 150))
        err_color = T.ERROR if errors > 0 else T.MUTED
        mins, secs = divmod(int(elapsed), 60)
        surface.blit(
            fonts["body"].render(f"errors: {errors}    elapsed {mins}:{secs:02d}", True, err_color),
            (T.SPACE * 2, 174),
        )

        panel = pygame.Rect(T.SPACE * 2, 210, self.win.width - 32, self.win.height - 280)
        pygame.draw.rect(surface, T.PANEL_ALT, panel)
        pygame.draw.rect(surface, (70, 70, 70), panel, 1)
        lines = (snap.recent_lines if snap else [])[-14:]
        y = panel.y + 6
        max_w = panel.width - 16
        for line in lines:
            shown = line.replace("\t", " ")
            while shown and fonts["small"].size(shown)[0] > max_w:
                shown = shown[:-1]
            surface.blit(fonts["small"].render(shown, True, T.TEXT), (panel.x + 8, y))
            y += 18

        if running:
            self.stop_btn.draw(surface, fonts["body"])
        else:
            self.cont_btn.draw(surface, fonts["body"])
            self.back_btn.draw(surface, fonts["body"])
        draw_status(
            surface,
            pygame.Rect(540, self.win.height - 52, self.win.width - 556, T.BUTTON_HEIGHT),
            self.status, self.status_kind, fonts["small"],
        )


class BenchStatsScreen:
    def __init__(self, win) -> None:
        self.win = win
        self.buttons: List[Button] = []
        self.rows: List[dict] = []
        self.raw_rel = ""
        self.summary_rel = ""
        self.missing = ""

    def enter(self) -> None:
        h = self.win.height
        self.buttons = [
            Button(pygame.Rect(T.SPACE, h - 52, 160, T.BUTTON_HEIGHT), "Back to menu", "Esc"),
            Button(pygame.Rect(180, h - 52, 100, T.BUTTON_HEIGHT), "Quit", "Q"),
        ]
        config = self.win.session.bench_config
        name = config.run_name if config else ""
        run_dir = run_dir_for(name) if name else ""
        raw = os.path.join(run_dir, "benchmark_raw.csv") if run_dir else ""
        summary = os.path.join(run_dir, "benchmark_summary.txt") if run_dir else ""
        self.raw_rel = f"tests/benchmark_runs/{name}/benchmark_raw.csv" if name else ""
        self.summary_rel = f"tests/benchmark_runs/{name}/benchmark_summary.txt" if name else ""
        missing = []
        if not raw or not os.path.isfile(raw):
            missing.append(self.raw_rel)
        if not summary or not os.path.isfile(summary):
            missing.append(self.summary_rel)
        self.missing = ", ".join(missing)
        self.rows = aggregate_raw_csv(raw) if raw and os.path.isfile(raw) else []

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        if self.buttons[0].handle_event(event):
            return "home"
        if self.buttons[1].handle_event(event):
            return "quit"
        return None

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        config = self.win.session.bench_config
        name = config.run_name if config else "?"
        draw_title(surface, "Benchmark statistics", fonts["title"])
        draw_breadcrumb(surface, "Home  >  Benchmark  >  Report", fonts["small"], 36)
        surface.blit(fonts["body"].render(name, True, T.ACCENT), (T.SPACE * 2, 68))

        headers = ["algorithm", "total", "SUCCESS", "TIMEOUT", "SUBOPT", "ERROR", "avg time", "avg sensing"]
        x0 = T.SPACE * 2
        y = 104
        cols = [200, 70, 80, 80, 80, 70, 90, 110]
        x = x0
        for i, head in enumerate(headers):
            surface.blit(fonts["small"].render(head, True, T.MUTED), (x, y))
            x += cols[i]
        y += 24
        for row in self.rows:
            values = [
                str(row["algorithm"]),
                str(row["total"]),
                str(row["SUCCESS"]),
                str(row["TIMEOUT"]),
                str(row["SUBOPTIMAL_ERROR"]),
                str(row["ERROR"]),
                f"{row['avg_time']:.3f}",
                f"{row['avg_sensing']:.1f}",
            ]
            x = x0
            for i, val in enumerate(values):
                surface.blit(fonts["small"].render(val, True, T.TEXT), (x, y))
                x += cols[i]
            y += 22

        y += 16
        surface.blit(fonts["small"].render("Artifacts", True, T.MUTED), (x0, y))
        y += 22
        surface.blit(fonts["body"].render(self.raw_rel, True, T.TEXT), (x0, y))
        y += 24
        surface.blit(fonts["body"].render(self.summary_rel, True, T.TEXT), (x0, y))
        if self.missing:
            draw_status(
                surface,
                pygame.Rect(300, self.win.height - 52, self.win.width - 320, T.BUTTON_HEIGHT),
                f"Missing: {self.missing}", "error", fonts["small"],
            )
        for b in self.buttons:
            b.draw(surface, fonts["body"])


class BenchRetryTimeoutScreen:
    """Re-run TIMEOUT pairs from a previous run with a new timeout threshold."""

    def __init__(self, win) -> None:
        self.win = win
        self.config: Optional[BenchmarkConfig] = None
        self.timeout_input: Optional[TextInput] = None
        self.buttons: List[Button] = []
        self.status = ""
        self.status_kind = "info"
        self.run_name = ""
        self.algo_caption = ""
        self.current_timeout = 0
        self.timeout_count = 0
        self.exe_caption = ""
        self.is_pypy = True

    def enter(self) -> None:
        h = self.win.height
        self.run_name = getattr(self.win.session, "bench_retry_run", "") or ""
        self.config = None
        self.status = ""
        self.status_kind = "info"
        self.algo_caption = ""
        self.current_timeout = 0
        self.timeout_count = 0

        exe, is_pypy = find_benchmark_python()
        self.is_pypy = is_pypy
        if is_pypy:
            self.exe_caption = f"PyPy: {exe}"
        else:
            self.exe_caption = f"CPython fallback (slower): {exe}"
            self.status = "No .venv-pypy found — the run will use CPython"
            self.status_kind = "error"

        try:
            self.config = load_config(os.path.join(RUNS_DIR, self.run_name))
        except Exception as exc:
            self.status, self.status_kind = f"Could not load config: {exc}", "error"

        if self.config is not None:
            self.algo_caption = ", ".join(self.config.algorithms)
            self.current_timeout = self.config.timeout
            raw = os.path.join(run_dir_for(self.config.run_name), RAW_NAME)
            self.timeout_count = count_timeout_pairs(raw)
            self.timeout_input = TextInput(
                pygame.Rect(T.SPACE * 2, 190, 160, T.INPUT_HEIGHT),
                str(self.config.timeout),
            )
        else:
            self.timeout_input = TextInput(
                pygame.Rect(T.SPACE * 2, 190, 160, T.INPUT_HEIGHT),
                "300",
            )

        self.buttons = [
            Button(pygame.Rect(T.SPACE, h - 52, 120, T.BUTTON_HEIGHT), "Back", "Esc"),
            Button(pygame.Rect(148, h - 52, 240, T.BUTTON_HEIGHT), "Retry timeouts", "Enter", "primary"),
        ]

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        typing = _typing([self.timeout_input])
        if self.timeout_input is not None:
            self.timeout_input.handle_event(event)
        if typing and event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return self._start()
            return None
        if self.buttons[0].handle_event(event):
            return "bench_pick"
        if self.buttons[1].handle_event(event):
            return self._start()
        return None

    def _start(self) -> Optional[str]:
        if self.config is None:
            self.status, self.status_kind = "No run config to retry", "error"
            return None
        try:
            timeout = int((self.timeout_input.value if self.timeout_input else "").strip())
        except ValueError:
            self.status, self.status_kind = "Timeout must be a number", "error"
            return None
        if timeout < 1:
            self.status, self.status_kind = "Timeout must be >= 1", "error"
            return None
        config = BenchmarkConfig(
            list_file=self.config.list_file,
            algorithms=list(self.config.algorithms),
            cores=self.config.cores,
            timeout=timeout,
            max_cost=self.config.max_cost,
            run_name=self.config.run_name,
        )
        self.win.session.bench_list_file = config.list_file
        self.win.session.bench_resume = True
        return _launch(self.win, config)

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.win.fonts
        draw_title(surface, "Retry timeouts", fonts["title"])
        draw_breadcrumb(surface, "Home  >  Benchmark  >  Retry timeouts", fonts["small"], 36)

        x0 = T.SPACE * 2
        y = 68
        surface.blit(fonts["body"].render(self.run_name or "(no run)", True, T.ACCENT), (x0, y))
        y += 28
        if self.algo_caption:
            surface.blit(fonts["small"].render(f"Algorithms: {self.algo_caption}", True, T.TEXT), (x0, y))
            y += 22
        surface.blit(
            fonts["small"].render(
                f"Current timeout: {self.current_timeout}s    TIMEOUT pairs: {self.timeout_count}",
                True,
                T.TEXT,
            ),
            (x0, y),
        )
        surface.blit(fonts["small"].render("New timeout (seconds)", True, T.MUTED), (x0, 172))
        if self.timeout_input is not None:
            self.timeout_input.draw(surface, fonts["small"])
        cap_color = T.TEXT if self.is_pypy else T.ERROR
        surface.blit(fonts["small"].render(self.exe_caption, True, cap_color), (x0, 240))

        for b in self.buttons:
            b.draw(surface, fonts["body"])
        draw_status(
            surface,
            pygame.Rect(408, self.win.height - 52, self.win.width - 424, T.BUTTON_HEIGHT),
            self.status, self.status_kind, fonts["small"],
        )
