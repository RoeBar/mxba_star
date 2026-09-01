"""Mouse-first widgets: buttons, lists, text inputs, checkboxes, banners, modal."""

from typing import List, Optional, Sequence, Tuple

import pygame

from gui.launcher import theme as T

Color = Tuple[int, int, int]


class Button:
    """Clickable rect with hover / pressed / disabled states and an optional shortcut."""

    def __init__(
        self,
        rect: pygame.Rect,
        label: str,
        shortcut: Optional[str] = None,
        kind: str = "normal",
        disabled: bool = False,
        disabled_reason: str = "",
    ) -> None:
        self.rect = pygame.Rect(rect)
        self.label = label
        self.shortcut = shortcut
        self.kind = kind
        self.disabled = disabled
        self.disabled_reason = disabled_reason
        self.hovered = False
        self.pressed = False

    def caption(self) -> str:
        if self.shortcut:
            return f"{self.label}  [{self.shortcut}]"
        return self.label

    def _fill(self) -> Color:
        if self.disabled:
            return T.BUTTON_DISABLED
        if self.kind == "danger":
            if self.pressed:
                return T.DANGER_HOVER
            if self.hovered:
                return T.DANGER_HOVER
            return T.DANGER
        if self.kind == "primary":
            if self.pressed:
                return T.PRIMARY_PRESSED
            if self.hovered:
                return T.PRIMARY_HOVER
            return T.PRIMARY
        if self.pressed:
            return T.BUTTON_PRESSED
        if self.hovered:
            return T.BUTTON_HOVER
        return T.BUTTON

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
            return False
        if self.disabled:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
            return False
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            was = self.pressed and self.rect.collidepoint(event.pos)
            self.pressed = False
            return was
        if event.type == pygame.KEYDOWN and self.shortcut:
            if _shortcut_matches(event, self.shortcut):
                return True
        return False

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        pygame.draw.rect(surface, self._fill(), self.rect, border_radius=4)
        border = T.ACCENT if (self.hovered and not self.disabled) else (70, 70, 70)
        pygame.draw.rect(surface, border, self.rect, 1, border_radius=4)
        color = T.MUTED if self.disabled else T.TEXT
        text = font.render(self.caption(), True, color)
        surface.blit(text, text.get_rect(center=self.rect.center))


class ListView:
    """Virtualized row list with hover, selection, wheel scroll, and a scrollbar."""

    def __init__(self, rect: pygame.Rect, row_height: int = T.ROW_HEIGHT) -> None:
        self.rect = pygame.Rect(rect)
        self.row_height = row_height
        self.items: List[str] = []
        self.selected = 0
        self.hover = -1
        self.scroll = 0
        self.focused = True
        self._last_click_at = 0.0
        self._last_click_index = -1

    @property
    def visible_rows(self) -> int:
        return max(1, self.rect.height // self.row_height)

    def set_items(self, items: Sequence[str], keep_selection: bool = False) -> None:
        prev = self.selected
        self.items = list(items)
        if not self.items:
            self.selected = 0
            self.scroll = 0
            return
        if keep_selection:
            self.selected = max(0, min(prev, len(self.items) - 1))
        else:
            self.selected = 0
        self._clamp_scroll()

    def _clamp_scroll(self) -> None:
        max_scroll = max(0, len(self.items) - self.visible_rows)
        self.scroll = max(0, min(self.scroll, max_scroll))
        if self.selected < self.scroll:
            self.scroll = self.selected
        elif self.selected >= self.scroll + self.visible_rows:
            self.scroll = self.selected - self.visible_rows + 1

    def _index_at(self, pos: Tuple[int, int]) -> Optional[int]:
        if not self.rect.collidepoint(pos):
            return None
        rel = pos[1] - self.rect.y
        idx = self.scroll + rel // self.row_height
        if 0 <= idx < len(self.items):
            return int(idx)
        return None

    def handle_event(self, event: pygame.event.Event) -> Optional[str]:
        """Return 'select' on click, 'activate' on double-click / Enter."""
        if event.type == pygame.MOUSEMOTION:
            hit = self._index_at(event.pos)
            self.hover = hit if hit is not None else -1
            return None

        if event.type == pygame.MOUSEWHEEL and self.rect.collidepoint(pygame.mouse.get_pos()):
            self.scroll = max(0, min(self.scroll - event.y, max(0, len(self.items) - self.visible_rows)))
            return None

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            idx = self._index_at(event.pos)
            self.focused = idx is not None
            if idx is None:
                return None
            now = pygame.time.get_ticks() / 1000.0
            double = idx == self._last_click_index and (now - self._last_click_at) < 0.35
            self.selected = idx
            self._last_click_at = now
            self._last_click_index = idx
            self._clamp_scroll()
            return "activate" if double else "select"

        if event.type == pygame.KEYDOWN:
            if not self.items or not self.focused:
                return None
            if event.key == pygame.K_UP:
                self.selected = max(0, self.selected - 1)
                self._clamp_scroll()
                return "select"
            if event.key == pygame.K_DOWN:
                self.selected = min(len(self.items) - 1, self.selected + 1)
                self._clamp_scroll()
                return "select"
            if event.key == pygame.K_PAGEUP:
                self.selected = max(0, self.selected - self.visible_rows)
                self._clamp_scroll()
                return "select"
            if event.key == pygame.K_PAGEDOWN:
                self.selected = min(len(self.items) - 1, self.selected + self.visible_rows)
                self._clamp_scroll()
                return "select"
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                return "activate"
        return None

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        pygame.draw.rect(surface, T.PANEL_ALT, self.rect)
        pygame.draw.rect(surface, (70, 70, 70), self.rect, 1)

        if not self.items:
            empty = font.render("(empty)", True, T.MUTED)
            surface.blit(empty, (self.rect.x + T.SPACE, self.rect.y + T.SPACE))
            return

        end = min(len(self.items), self.scroll + self.visible_rows)
        for i in range(self.scroll, end):
            y = self.rect.y + (i - self.scroll) * self.row_height
            row = pygame.Rect(self.rect.x, y, self.rect.width - 8, self.row_height)
            if i == self.selected:
                pygame.draw.rect(surface, T.ROW_SELECTED, row)
                pygame.draw.rect(surface, T.ACCENT, pygame.Rect(self.rect.x, y, 3, self.row_height))
            elif i == self.hover:
                pygame.draw.rect(surface, T.ROW_HOVER, row)
            label = self.items[i]
            if len(label) > 70:
                label = label[:69] + "~"
            color = T.ACCENT if i == self.selected else T.TEXT
            surface.blit(font.render(label, True, color), (self.rect.x + 10, y + 2))

        total = len(self.items)
        if total > self.visible_rows:
            track = pygame.Rect(self.rect.right - 7, self.rect.y + 2, 5, self.rect.height - 4)
            pygame.draw.rect(surface, (50, 50, 50), track, border_radius=2)
            thumb_h = max(16, int(track.height * self.visible_rows / total))
            thumb_y = track.y + int((track.height - thumb_h) * self.scroll / max(1, total - self.visible_rows))
            pygame.draw.rect(surface, T.SCROLLBAR, pygame.Rect(track.x, thumb_y, track.width, thumb_h), border_radius=2)


class TextInput:
    """Single-line field with a focus border and blinking cursor."""

    _REPEAT_DELAY_MS = 400
    _REPEAT_INTERVAL_MS = 40
    _DELETE_KEYS = (pygame.K_BACKSPACE, pygame.K_DELETE)

    def __init__(self, rect: pygame.Rect, value: str = "", placeholder: str = "", max_len: int = 200) -> None:
        self.rect = pygame.Rect(rect)
        self.value = value
        self.placeholder = placeholder
        self.max_len = max_len
        self.focused = False
        self._blink_at = 0.0
        self._repeat_held = False
        self._repeat_started_at = 0
        self._last_repeat_at = 0

    def _delete_one(self) -> bool:
        if not self.value:
            self._stop_repeat()
            return False
        self.value = self.value[:-1]
        if not self.value:
            self._stop_repeat()
        return True

    def _start_repeat(self) -> None:
        now = pygame.time.get_ticks()
        self._repeat_held = True
        self._repeat_started_at = now
        self._last_repeat_at = now

    def _stop_repeat(self) -> None:
        self._repeat_held = False

    def _tick_repeat(self) -> None:
        if not self.focused:
            self._stop_repeat()
            return
        if not self._repeat_held:
            return
        keys = pygame.key.get_pressed()
        if not (keys[pygame.K_BACKSPACE] or keys[pygame.K_DELETE]):
            self._stop_repeat()
            return
        now = pygame.time.get_ticks()
        if now - self._repeat_started_at < self._REPEAT_DELAY_MS:
            return
        if now - self._last_repeat_at >= self._REPEAT_INTERVAL_MS:
            self._delete_one()
            self._last_repeat_at = now

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Return True if the value changed."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focused = self.rect.collidepoint(event.pos)
            if not self.focused:
                self._stop_repeat()
            return False
        if event.type == pygame.KEYUP and event.key in self._DELETE_KEYS:
            self._stop_repeat()
            return False
        if not self.focused or event.type != pygame.KEYDOWN:
            return False
        if event.key in self._DELETE_KEYS:
            changed = self._delete_one()
            if self.value:
                self._start_repeat()
            return changed
        if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_TAB, pygame.K_ESCAPE):
            return False
        if event.unicode and event.unicode.isprintable() and len(self.value) < self.max_len:
            self.value += event.unicode
            return True
        return False

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        self._tick_repeat()
        pygame.draw.rect(surface, T.INPUT_BG, self.rect, border_radius=3)
        border = T.INPUT_FOCUS if self.focused else T.INPUT_BORDER
        pygame.draw.rect(surface, border, self.rect, 1, border_radius=3)
        shown = self.value
        color = T.TEXT
        if not shown:
            shown = self.placeholder
            color = T.MUTED
        text = font.render(shown, True, color)
        clip = surface.subsurface(self.rect.inflate(-8, -4)).get_rect()
        # blit inside padded rect
        pad = pygame.Rect(self.rect.x + 6, self.rect.y, self.rect.width - 12, self.rect.height)
        surface.set_clip(pad)
        surface.blit(text, text.get_rect(midleft=(pad.x, self.rect.centery)))
        if self.focused:
            now = pygame.time.get_ticks() / 400
            if int(now) % 2 == 0:
                cursor_x = pad.x + font.size(self.value)[0] + 1
                pygame.draw.line(
                    surface, T.ACCENT,
                    (cursor_x, self.rect.y + 5),
                    (cursor_x, self.rect.bottom - 5),
                    1,
                )
        surface.set_clip(None)


class Checkbox:
    def __init__(self, rect: pygame.Rect, label: str, checked: bool = False) -> None:
        self.rect = pygame.Rect(rect)
        self.label = label
        self.checked = checked
        self.hovered = False
        self.disabled = False
        self.disabled_reason = ""

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
            return False
        if self.disabled:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self.checked = not self.checked
            return True
        return False

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        box = pygame.Rect(self.rect.x, self.rect.centery - 8, 16, 16)
        pygame.draw.rect(surface, T.INPUT_BG, box)
        pygame.draw.rect(surface, T.ACCENT if self.hovered else T.INPUT_BORDER, box, 1)
        if self.checked:
            pygame.draw.rect(surface, T.ACCENT, box.inflate(-6, -6))
        color = T.MUTED if self.disabled else T.TEXT
        surface.blit(font.render(self.label, True, color), (box.right + 8, self.rect.centery - 8))


def draw_title(surface: pygame.Surface, text: str, font: pygame.font.Font, y: int = T.SPACE) -> None:
    surface.blit(font.render(text, True, T.TEXT), (T.SPACE * 2, y))


def draw_breadcrumb(surface: pygame.Surface, trail: str, font: pygame.font.Font, y: int) -> None:
    surface.blit(font.render(trail, True, T.MUTED), (T.SPACE * 2, y))


def draw_status(
    surface: pygame.Surface,
    rect: pygame.Rect,
    message: Optional[str],
    kind: str,
    font: pygame.font.Font,
) -> None:
    if not message:
        return
    color = T.ERROR if kind == "error" else T.ACCENT
    pygame.draw.rect(surface, T.PANEL_ALT, rect)
    pygame.draw.rect(surface, color, rect, 1)
    surface.blit(font.render(message, True, color), (rect.x + 8, rect.y + 4))


def draw_counter(surface: pygame.Surface, text: str, font: pygame.font.Font, pos: Tuple[int, int]) -> None:
    surface.blit(font.render(text, True, T.MUTED), pos)


def wrap_text(text: str, font: pygame.font.Font, width: int) -> List[str]:
    if not text:
        return []
    words = text.split()
    lines: List[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if font.size(trial)[0] <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_modal(
    surface: pygame.Surface,
    title: str,
    body: str,
    fonts: dict,
    yes_label: str = "Delete  [Y]",
    no_label: str = "Cancel  [Esc]",
) -> Tuple[pygame.Rect, pygame.Rect]:
    """Dim the screen and draw a confirmation card. Returns (yes_rect, no_rect)."""
    overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    overlay.fill(T.OVERLAY)
    surface.blit(overlay, (0, 0))

    w, h = 420, 180
    card = pygame.Rect((surface.get_width() - w) // 2, (surface.get_height() - h) // 2, w, h)
    pygame.draw.rect(surface, T.PANEL, card, border_radius=6)
    pygame.draw.rect(surface, T.ERROR, card, 1, border_radius=6)
    surface.blit(fonts["title"].render(title, True, T.TEXT), (card.x + 20, card.y + 18))
    for i, line in enumerate(wrap_text(body, fonts["body"], w - 40)[:3]):
        surface.blit(fonts["body"].render(line, True, T.MUTED), (card.x + 20, card.y + 56 + i * 20))

    yes = pygame.Rect(card.x + 20, card.bottom - 52, 170, T.BUTTON_HEIGHT)
    no = pygame.Rect(card.right - 190, card.bottom - 52, 170, T.BUTTON_HEIGHT)
    pygame.draw.rect(surface, T.DANGER, yes, border_radius=4)
    pygame.draw.rect(surface, T.BUTTON, no, border_radius=4)
    yt = fonts["body"].render(yes_label, True, T.TEXT)
    nt = fonts["body"].render(no_label, True, T.TEXT)
    surface.blit(yt, yt.get_rect(center=yes.center))
    surface.blit(nt, nt.get_rect(center=no.center))
    return yes, no


def _shortcut_matches(event: pygame.event.Event, shortcut: str) -> bool:
    key = shortcut.lower()
    mapping = {
        "enter": (pygame.K_RETURN, pygame.K_KP_ENTER),
        "esc": (pygame.K_ESCAPE,),
        "escape": (pygame.K_ESCAPE,),
        "tab": (pygame.K_TAB,),
        "del": (pygame.K_DELETE,),
        "delete": (pygame.K_DELETE,),
        "backspace": (pygame.K_BACKSPACE,),
    }
    if key in mapping:
        return event.key in mapping[key]
    if len(key) == 1:
        return event.key == getattr(pygame, f"K_{key}", None)
    return False
