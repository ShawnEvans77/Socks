"""Pieces the screens share: a page, the box you type in to pick something, a form,
and the yes or no question."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from rich.cells import cell_len
from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Footer, Input, OptionList, Static
from textual.widgets.option_list import Option

from .look import GOLD_INK, SOFT


class Page(Screen):
    """A full screen. Esc goes back to the one before it."""

    BINDINGS = [Binding("escape", "back", "back")]

    def compose(self) -> ComposeResult:
        with Vertical(id="page"):
            yield from self.body()
        yield Footer(show_command_palette=False)

    def body(self) -> ComposeResult:
        yield from ()

    def action_back(self) -> None:
        self.dismiss(None)

    def leave(self) -> None:
        """Go back once this screen is up, or from a callback. Those wait for whatever
        they are given, and a screen can't wait for its own end."""
        self.dismiss(None)

    def say(self, message: str) -> None:
        self.app.notify(message, timeout=4, markup=False)

    def complain(self, message: str) -> None:
        self.app.notify(message, severity="error", timeout=8, markup=False)


# ─── Picking one thing from a list ───────────────────────────────────────────

@dataclass(frozen=True)
class Choice:
    id: str
    label: str
    detail: str = ""
    gold: bool = False


def _lines(choices: list[Choice]) -> list[Option]:
    width = max((cell_len(choice.label) for choice in choices if choice.detail), default=0) + 3
    lines = []
    for choice in choices:
        line = Text(choice.label, no_wrap=True, overflow="ellipsis")
        if choice.detail:
            line.append(" " * (width - cell_len(choice.label)))
            line.append(choice.detail, GOLD_INK if choice.gold else SOFT)
        lines.append(Option(line))
    return lines


class _Options(OptionList, can_focus=False):
    """The list under the box. The box keeps the keyboard."""


class Picker(Vertical):
    """A box to type in, over the things that fit what is typed."""

    BINDINGS = [
        Binding("up", "move('cursor_up')", show=False),
        Binding("down", "move('cursor_down')", show=False),
        Binding("pageup", "move('page_up')", show=False),
        Binding("pagedown", "move('page_down')", show=False),
    ]

    class Picked(Message):
        def __init__(self, choice: Choice):
            super().__init__()
            self.choice = choice

    class Lit(Message):
        """Another line is lit, or none."""

        def __init__(self, choice: Choice | None):
            super().__init__()
            self.choice = choice

    def __init__(self, find: Callable[[str], list[Choice]], hint: str = "", nothing: str = "Nothing fits that."):
        super().__init__()
        self._find, self._hint, self._nothing = find, hint, nothing
        self.choices: list[Choice] = []

    def compose(self) -> ComposeResult:
        yield Input(placeholder=self._hint)
        yield Static(self._nothing, classes="nothing")
        yield _Options()

    def on_mount(self) -> None:
        self.reload()

    @property
    def lit(self) -> Choice | None:
        at = self.query_one(_Options).highlighted
        return self.choices[at] if at is not None and at < len(self.choices) else None

    def reload(self) -> None:
        """Find again, keeping the same line lit if it is still there."""
        before = self.lit
        self.choices = self._find(self.query_one(Input).value.strip())
        options = self.query_one(_Options)
        options.clear_options()
        options.add_options(_lines(self.choices))
        ids = [choice.id for choice in self.choices]
        options.highlighted = (ids.index(before.id) if before and before.id in ids else 0) if ids else None
        self.query_one(".nothing").display = not ids
        self.post_message(self.Lit(self.lit))

    def light(self, id: str) -> None:
        ids = [choice.id for choice in self.choices]
        if id in ids:
            self.query_one(_Options).highlighted = ids.index(id)

    def clear(self) -> bool:
        """Empty the box. False when it already was."""
        box = self.query_one(Input)
        had = bool(box.value)
        box.value = ""
        return had

    def action_move(self, how: str) -> None:
        getattr(self.query_one(_Options), f"action_{how}")()

    @on(Input.Changed)
    def _typed(self, event: Input.Changed) -> None:
        event.stop()
        options = self.query_one(_Options)
        options.highlighted = None  # the best fit is the first one again
        self.reload()

    @on(Input.Submitted)
    def _entered(self, event: Input.Submitted) -> None:
        event.stop()
        if self.lit:
            self.post_message(self.Picked(self.lit))

    @on(OptionList.OptionHighlighted)
    def _moved(self, event: OptionList.OptionHighlighted) -> None:
        event.stop()
        self.post_message(self.Lit(self.lit))

    @on(OptionList.OptionSelected)
    def _clicked(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        if event.option_index < len(self.choices):
            self.post_message(self.Picked(self.choices[event.option_index]))


# ─── Asking ──────────────────────────────────────────────────────────────────

class Choices(Horizontal):
    """no and yes. Neither is ever picked for anyone: arrows or Tab reach them."""

    def compose(self) -> ComposeResult:
        yield Button("no", id="no")
        yield Button("yes", id="yes")


class Confirm(ModalScreen[bool]):
    AUTO_FOCUS = ""
    BINDINGS = [
        Binding("escape,n", "answer(False)", show=False),
        Binding("y", "answer(True)", show=False),
        Binding("left", "app.focus_previous", show=False),
        Binding("right", "app.focus_next", show=False),
    ]

    def __init__(self, title: str, note: str = "This can't be undone."):
        super().__init__()
        self._title, self._note = title, note

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(self._title, classes="title", markup=False)
            if self._note:
                yield Static(self._note, classes="soft", markup=False)
            yield Choices()

    def action_answer(self, yes: bool) -> None:
        self.dismiss(yes)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")


# ─── Forms ───────────────────────────────────────────────────────────────────

class Field(Vertical):
    def __init__(self, key: str, label: str, value: str = "", note: Callable[[str], str] | None = None,
                 tidy: Callable[[str], str] | None = None):
        super().__init__(id=f"field-{key}")
        self.key, self._label, self._start, self._note, self._tidy = key, label, value, note, tidy

    def compose(self) -> ComposeResult:
        with Horizontal():
            yield Static(self._label, classes="label", markup=False)
            yield Input(self._start, select_on_focus=False)
            yield Static(self._note(self._start) if self._note else "", classes="note", markup=False)
        yield Static("", classes="wrong", markup=False)

    @property
    def value(self) -> str:
        return self.query_one(Input).value

    @property
    def changed(self) -> bool:
        return self.value != self._start

    def wrong(self, message: str = "") -> None:
        line = self.query_one(".wrong", Static)
        line.update(message)
        line.display = bool(message)

    @on(Input.Changed)
    def _typed(self, event: Input.Changed) -> None:
        self.wrong()
        if self._note:
            self.query_one(".note", Static).update(self._note(event.value))

    def on_descendant_focus(self) -> None:
        self.add_class("here")

    def on_descendant_blur(self) -> None:
        self.remove_class("here")

    @on(Input.Blurred)
    def _left(self, event: Input.Blurred) -> None:
        if self._tidy:
            event.input.value = self._tidy(event.value)


class Form(Page):
    """Fields, saved with Ctrl+S or Enter on the last one."""

    BINDINGS = [
        Binding("ctrl+s", "save", "save", key_display="ctrl+s", priority=True),
        Binding("ctrl+d", "delete", "delete", key_display="ctrl+d", priority=True),
        Binding("up", "app.focus_previous", show=False),
        Binding("down", "app.focus_next", show=False),
    ]
    title_text = ""
    can_delete = False

    def body(self) -> ComposeResult:
        yield Static(self.title_text, classes="title", markup=False)
        with VerticalScroll(id="fields", can_focus=False):
            yield from self.fields()

    def fields(self) -> ComposeResult:
        yield from ()

    def check_action(self, action: str, parameters) -> bool:
        return action != "delete" or self.can_delete

    def values(self) -> dict[str, str]:
        return {field.key: field.value for field in self.query(Field)}

    def show_wrong(self, errors: dict[str, str]) -> None:
        """Say what is wrong under each field and go to the first one."""
        first = None
        for field in self.query(Field):
            field.wrong(errors.get(field.key, ""))
            if first is None and errors.get(field.key):
                first = field
        if first:
            first.query_one(Input).focus()

    @on(Input.Submitted)
    def _entered(self) -> None:
        inputs = list(self.query(Input))
        if self.focused is inputs[-1]:
            self.action_save()
        else:
            self.focus_next()

    def action_back(self) -> None:
        if not any(field.changed for field in self.query(Field)):
            self.dismiss(None)
            return

        def answered(leave: bool | None) -> None:
            if leave:
                self.dismiss(None)

        self.app.push_screen(Confirm("Leave without saving?", ""), answered)

    def action_save(self) -> None:
        raise NotImplementedError

    def action_delete(self) -> None:
        raise NotImplementedError
