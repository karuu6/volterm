"""Dashboard framework for NiceGUI apps with shared data feeds and auto-refresh."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import (
    Any,
    Awaitable,
    Callable,
    Dict,
    Generic,
    Hashable,
    Optional,
    Set,
    TypeVar,
    cast,
)

from nicegui import ui

P = TypeVar("P")  # params type (must be hashable via key function)
D = TypeVar("D")  # data type


def _now() -> float:
    return time.monotonic()


@dataclass(frozen=True)
class DashboardKey:
    """Uniquely identifies a shared data feed instance."""

    dashboard_id: str
    params_key: Hashable


Subscriber = Callable[[Optional[D], Optional[Exception]], Awaitable[None]]


class SharedDataFeed(Generic[P, D]):
    """Shared data feed for one dashboard/params combination."""

    def __init__(
        self,
        params: P,
        loader: Callable[[P], Awaitable[D]],
        *,
        refresh_interval_s: float = 5.0,
        stale_after_s: Optional[float] = None,
    ) -> None:
        self.params = params
        self._loader = loader
        self.refresh_interval_s = refresh_interval_s
        self.stale_after_s = stale_after_s

        self._data: Optional[D] = None
        self._data_ts: float = 0.0

        self._subscribers: Set[Subscriber[D]] = set()

        self._lock = asyncio.Lock()
        self._refresh_task: Optional[asyncio.Task[None]] = None

    async def subscribe(self, cb: Subscriber[D]) -> None:
        async with self._lock:
            self._subscribers.add(cb)
            data = self._data
            self._ensure_refresh_task_locked()
        # push last known data immediately (outside lock)
        if data is not None:
            await cb(data, None)

    async def unsubscribe(self, cb: Subscriber[D]) -> None:
        async with self._lock:
            self._subscribers.discard(cb)
            self._ensure_refresh_task_locked()

    async def load_once(self) -> D:
        """Force a load now and broadcast to all subscribers."""
        data = await self._load()
        await self._broadcast(data, None)
        return data

    async def maybe_refresh_if_stale(self) -> Optional[D]:
        """Refresh when stale_after_s is exceeded; return data if refreshed."""
        if self.stale_after_s is None:
            return None

        async with self._lock:
            data_ts = self._data_ts
            have_data = self._data is not None

        if (not have_data) or (_now() - data_ts >= self.stale_after_s):
            data = await self._load()
            await self._broadcast(data, None)
            return data
        return None

    async def get_cached_data(self) -> Optional[D]:
        """Return cached data if present."""
        async with self._lock:
            return self._data

    def _ensure_refresh_task_locked(self) -> None:
        should_run = len(self._subscribers) > 0
        running = self._refresh_task is not None and not self._refresh_task.done()

        if should_run and not running:
            self._refresh_task = asyncio.create_task(self._run_refresh_loop())
        elif (not should_run) and running:
            self._refresh_task.cancel()  # type: ignore

    async def _run_refresh_loop(self) -> None:
        try:
            while True:
                # ensure we should still run
                async with self._lock:
                    if not self._subscribers:
                        return
                    interval = self.refresh_interval_s

                try:
                    data = await self._load()
                    await self._broadcast(data, None)
                except Exception as exc:
                    await self._broadcast(None, exc)
                    return
                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            return

    async def _load(self) -> D:
        data = await self._loader(self.params)
        async with self._lock:
            self._data = data
            self._data_ts = _now()
        return data

    async def _broadcast(self, data: Optional[D], exc: Optional[Exception]) -> None:
        async with self._lock:
            subs = list(self._subscribers)
            # if nobody is listening, keep data cached but skip callbacks
            if not subs:
                return

        # Fan-out without holding the lock; isolate subscriber failures.
        async def safe_call(cb: Subscriber[D]) -> None:
            try:
                await cb(data, exc)
            except Exception:
                pass

        await asyncio.gather(*(safe_call(cb) for cb in subs), return_exceptions=True)



class FeedRegistry:
    """Registry for sharing feeds across pages with identical params."""
    def __init__(self) -> None:
        self._feeds: Dict[DashboardKey, SharedDataFeed[Any, Any]] = {}
        self._interest: Dict[DashboardKey, int] = {}
        self._lock = asyncio.Lock()

    async def register_interest(
        self,
        key: DashboardKey,
        params: Any,
        loader: Callable[[Any], Awaitable[Any]],
        *,
        refresh_interval_s: float = 5.0,
        stale_after_s: Optional[float] = None,
    ) -> SharedDataFeed[Any, Any]:
        async with self._lock:
            feed = self._feeds.get(key)
            if feed is None:
                feed = SharedDataFeed(
                    params,
                    loader,
                    refresh_interval_s=refresh_interval_s,
                    stale_after_s=stale_after_s,
                )
                self._feeds[key] = feed
                self._interest[key] = 0
            self._interest[key] = self._interest.get(key, 0) + 1
            return feed

    async def release_interest(self, key: DashboardKey) -> None:
        async with self._lock:
            if key not in self._interest:
                return

            self._interest[key] = max(0, self._interest[key] - 1)
            if self._interest[key] == 0:
                self._interest.pop(key, None)

            if key not in self._interest:
                self._feeds.pop(key, None)


REGISTRY = FeedRegistry()


class DashboardPage(Generic[P, D]):
    """Base class for dashboards with parameterized loading and shared feeds.

    Invariants:
    - Interest is held for at most one params key per client.
    - Autorefresh implies subscription; static loads do not subscribe.
    - Refresh loops run only while subscribers exist.
    """

    dashboard_id: str = "base"

    def __init__(
        self,
        *,
        title: str,
        refresh_interval_s: float = 5.0,
        stale_after_s: Optional[float] = None,
        enable_autorefresh_toggle: bool = True,
    ) -> None:
        self.title = title
        self.refresh_interval_s = refresh_interval_s
        self.stale_after_s = stale_after_s
        self.enable_autorefresh_toggle = enable_autorefresh_toggle

        self._feed: Optional[SharedDataFeed[P, D]] = None
        self._current_key: Optional[DashboardKey] = None
        self._subscriber: Subscriber[D] = self._subscriber_callback

        self._loading = False

    # ---- methods to override ----

    def build_params_ui(self) -> None:
        """Create parameter controls."""
        raise NotImplementedError

    def get_params(self) -> P:
        """Read current parameter controls into a params object."""
        raise NotImplementedError

    def params_key(self, params: P) -> Hashable:
        """Return a hashable key representing params for sharing."""
        raise NotImplementedError

    async def load_data(self, params: P) -> D:
        """Fetch or compute data for given params."""
        raise NotImplementedError

    async def render_data(self, data: D) -> None:
        """Render the dashboard UI for the provided data."""
        raise NotImplementedError

    def mount(self) -> None:
        """Mount the dashboard UI in a NiceGUI page/route."""
        ui.markdown(f"# {self.title}")
        self._status = cast(ui.label, ui.label(""))

        with ui.card().classes("w-full"):
            ui.label("Configuration").classes("text-lg font-bold")
            self.build_params_ui()

            with ui.row().classes("items-center"):                
                ui.button("Load", on_click=self._on_load_clicked)
                if self.enable_autorefresh_toggle:
                    self._autorefresh_switch = ui.switch("Auto-refresh", value=False)
                    self._stop_autorefresh_button = ui.button(
                           "Stop", on_click=self._on_stop_autorefresh_clicked
                    )
                    self._stop_autorefresh_button.disable()

        self._data_container = ui.card().classes("w-full")
        with self._data_container:
            ui.label("No data loaded yet.")

        # Ensure we unsubscribe when this client disconnects
        ui.context.client.on_disconnect(self._on_disconnect)

    async def _on_load_clicked(self) -> None:
        if self._loading:
            return

        self._loading = True

        try:
            try:
                params = self.get_params()
            except Exception as exc:
                self._set_status(f"Invalid configuration: {str(exc)}")
                return

            self._set_status("Loading…")
            await self._handle_load(params)
            self._set_status("Loaded.")
        finally:
            self._loading = False

    async def _on_stop_autorefresh_clicked(self) -> None:
        self._autorefresh_switch.value = False
        await self._unsubscribe_current()

    async def _on_disconnect(self) -> None:
        await self._detach_current(release_interest=True)

    async def _handle_load(self, params: P) -> None:
        autorefresh = self.enable_autorefresh_toggle and bool(
            self._autorefresh_switch.value
        )
        key = DashboardKey(self.dashboard_id, self.params_key(params))
        await self._switch_params_if_needed(key)

        if autorefresh:
            feed = await self._ensure_interest(key, params)
            await self._subscribe(feed)
            try:
                await feed.load_once()
            except Exception as exc:
                await self._subscriber_callback(None, exc)
                return
        else:
            await self._unsubscribe_current()
            feed = await self._ensure_interest(key, params)
            try:
                data = await self._load_static(feed)
            except Exception as exc:
                await self._subscriber_callback(None, exc)
                return
            await self._render_wrapper(data)

    async def _ensure_interest(
        self, key: DashboardKey, params: P
    ) -> SharedDataFeed[P, D]:
        if self._feed is None:
            self._feed = await REGISTRY.register_interest(
                key,
                params,
                loader=self.load_data,
                refresh_interval_s=self.refresh_interval_s,
                stale_after_s=self.stale_after_s,
            )
            self._current_key = key
        return self._feed

    async def _switch_params_if_needed(self, key: DashboardKey) -> None:
        if self._current_key is None or self._current_key == key:
            return
        await self._detach_current(release_interest=True)
        self._feed = None

    async def _subscribe(self, feed: SharedDataFeed[P, D]) -> None:
        await feed.subscribe(self._subscriber)
        await feed.maybe_refresh_if_stale()
        if self.enable_autorefresh_toggle:
            self._set_stop_enabled(True)

    async def _unsubscribe_current(self) -> None:
        if self._feed is None:
            if self.enable_autorefresh_toggle:
                self._set_stop_enabled(False)
            return
        await self._feed.unsubscribe(self._subscriber)
        if self.enable_autorefresh_toggle:
            self._set_stop_enabled(False)

    async def _detach_current(self, *, release_interest: bool) -> None:
        await self._unsubscribe_current()
        if release_interest and self._current_key is not None:
            key = self._current_key
            self._current_key = None
            await REGISTRY.release_interest(key)

    async def _render_wrapper(self, data: D) -> None:
        self._data_container.clear()
        with self._data_container:
            await self.render_data(data)

    def _set_stop_enabled(self, enabled: bool) -> None:
        if enabled:
            self._stop_autorefresh_button.enable()
        else:
            self._stop_autorefresh_button.disable()

    def _set_status(self, text: str) -> None:
        self._status.set_text(text)

    async def _load_static(self, feed: SharedDataFeed[P, D]) -> D:
        refreshed = await feed.maybe_refresh_if_stale()
        if refreshed is not None:
            return refreshed
        cached = await feed.get_cached_data()
        if cached is not None:
            return cached
        return await feed.load_once()

    async def _subscriber_callback(
        self, data: Optional[D], exc: Optional[Exception]
    ) -> None:
        if exc is not None:
            self._set_status(f"Error: {str(exc)}")
            if self.enable_autorefresh_toggle:
                self._autorefresh_switch.value = False
                await self._unsubscribe_current()
            return
        if data is not None:
            await self._render_wrapper(data)
