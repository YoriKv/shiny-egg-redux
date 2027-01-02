"""The open project's patch set, which a test run carries, the part of it
every picture is loaded with, and the set each level's picture was loaded
with.

Five gathers make it: the ASM data edited since the build
(:class:`~shiny_egg.preview.Gather`), Yoshi's settings
(:class:`~shiny_egg.yoshi_preview.YoshiGather`), the level settings
(:class:`~shiny_egg.settings_preview.SettingsGather`) and the custom tiles
(:class:`~shiny_egg.custom_tiles_preview.TilesGather`), gathered on the UI
thread as what is pending changes, and the graphics and tilemap files
(:class:`~shiny_egg.asset_preview.AssetGather`), gathered off it as the
inputs or the staged assets change. :attr:`PreviewSet.patches` lays the ASM
data's over Yoshi's, over the custom tiles', over the level settings', over the
assets'. A set
that cannot be gathered is said on :attr:`PreviewSet.warned`; a set that
changes from what is pending or an asset gather landing is said on
:attr:`PreviewSet.patches_changed`, and on :attr:`PreviewSet.changed` when
:attr:`PreviewSet.drawn_set`, the part a picture depends on, did, while a
gather the owner asks for itself answers whether that part changed. The asset
set's refusal stands in :attr:`PreviewSet.asset_refusal` until a gather makes
the set, for the editor windows to show.
``docs/editor/preview.md`` is the design.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from PySide6.QtCore import QObject, Signal

from shiny_egg.asset_preview import (
    AssetGather,
    AssetPreviewError,
    Held,
    held_assets,
)
from shiny_egg.build import UnpricedUntilBuilt, built_features
from shiny_egg.custom_tiles_preview import TilesGather, TilesPreviewError
from shiny_egg.levels import level_ids
from shiny_egg.preview import Gather, PreviewError, SourceTable, layer, tables
from shiny_egg.settings_preview import SettingsGather, SettingsPreviewError
from shiny_egg.ui.messages import failure_text
from shiny_egg.ui.reader import Reader
from shiny_egg.workspace import Workspace
from shiny_egg.yoshi_preview import YoshiGather
from yi_tools.yoshi_modes import YoshiModesError


class PreviewSet(QObject):
    #: :attr:`patches` differs, from a pending change or an asset gather
    #: landing; said before :attr:`changed`.
    patches_changed = Signal()
    #: The set differs where a picture depends on it.
    changed = Signal()
    #: A sentence for the status bar that is an error: a set that cannot be
    #: gathered, and is not shown.
    warned = Signal(str)
    #: :attr:`asset_refusal` changed: its sentence, or ``""`` once a gather
    #: makes the asset set.
    refusal_changed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._workspace: Workspace | None = None
        #: The ASM data edited since the build.
        self._gather = Gather()
        #: The Advanced level settings edited since the build.
        self._settings = SettingsGather()
        #: The custom tiles edited since the build.
        self._tiles = TilesGather()
        #: The numbers of Yoshi's movement edited since the build.
        self._yoshi = YoshiGather()
        #: The graphics and tilemap files edited since the build, saved or
        #: staged, gathered off the UI thread.
        self._asset_reader = Reader(self)
        self._assets: AssetGather | None = None
        self._asset_patches: dict[int, bytes] = {}
        #: The staged graphics and tilemaps the last asset gather was asked
        #: with.
        self._held: Held = ()
        self._refusal = ""
        self._patches: dict[int, bytes] = {}
        self._drawn_set: dict[int, bytes] = {}
        self._code_patches: dict[int, bytes] = {}
        #: The set each open level's picture was loaded with.
        self._drawn: dict[int, Mapping[int, bytes]] = {}

    @property
    def patches(self) -> dict[int, bytes]:
        """The whole set: what a test run carries."""
        return self._patches

    @property
    def drawn_set(self) -> dict[int, bytes]:
        """The set a picture is a function of: :attr:`patches` less the
        tables no picture is loaded for (``preview.UNDRAWN``) and Yoshi's
        settings, and with the
        level settings as they were when one a picture depends on last moved
        (:attr:`~shiny_egg.settings_preview.SettingsGather.drawn`). A load
        over either shows the same, and every picture is loaded over this
        one, so the worker keeps its warm state between a tab's load and a
        list's."""
        return self._drawn_set

    @property
    def code_patches(self) -> dict[int, bytes]:
        """:attr:`drawn_set` but the asset set and the level settings' set:
        the tables' and the custom tiles'."""
        return self._code_patches

    @property
    def asset_patches(self) -> dict[int, bytes]:
        """The graphics and tilemap files' set :attr:`patches` lays in."""
        return self._asset_patches

    @property
    def gathering_assets(self) -> bool:
        """The asset set asked for has not landed yet."""
        return self._asset_reader.reading

    @property
    def asset_refusal(self) -> str:
        """Why the last asset gather landed could not make the set, in the
        build's own words; ``""`` while it made it."""
        return self._refusal

    def set_workspace(self, workspace: Workspace | None) -> None:
        """Gather for ``workspace``'s project from now on: every set empty,
        and nothing asked before landing. The first gathers are asked for
        by :meth:`regather` and :meth:`gather_assets`."""
        self._workspace = workspace
        self._gather = self._tables_gather()
        self._settings = SettingsGather()
        self._tiles = TilesGather()
        self._yoshi = YoshiGather()
        self._asset_reader.forget()
        self._assets = None if workspace is None else AssetGather(workspace.project)
        self._asset_patches = {}
        self._refuse("")
        self._combine()

    def built(self, rebuilt: bool) -> bool:
        """A build left the project's ROM current: the tables and the
        settings are gathered against it, read anew, and the assets asked
        for again. One that ``rebuilt`` it wrote the assets, so their set is
        empty until a gather against the new ROM says otherwise. Whether
        the set changed where a picture depends on it."""
        # The tables a ROM holds follow the features it was built with.
        self._gather = self._tables_gather()
        self._settings.forget()
        self._tiles.forget()
        self._yoshi.forget()
        if rebuilt:
            self._asset_patches = {}
        shown = self.regather()
        self.gather_assets()
        return shown

    def regather(self) -> bool:
        """Gather the tables, the settings and the custom tiles again;
        whether :attr:`drawn_set` changed: a change to :attr:`patches` alone
        loads no picture again, and a test run carries it all the same. One
        that cannot be gathered is said, and none is shown."""
        before = self._drawn_set
        project = self._workspace.project
        rom = project.rom if project.built else None
        try:
            self._gather.gather(self._workspace.read_file, rom)
        except PreviewError as error:
            self.warned.emit(
                f"Edits to the data in the source files are not shown: {error}"
            )
        try:
            self._settings.gather(
                self._workspace.read_file, rom, lambda: level_ids(project)
            )
        except SettingsPreviewError as error:
            self.warned.emit(f"The edited level settings are not shown: {error}")
        try:
            self._tiles.gather(self._workspace.read_file, rom)
        except TilesPreviewError as error:
            self.warned.emit(f"The edited custom tiles are not shown: {error}")
        try:
            self._yoshi.gather(self._workspace.read_file, rom)
        except YoshiModesError as error:
            self.warned.emit(f"The edited Yoshi settings do not play: {error}")
        self._combine()
        return self._drawn_set != before

    def gather_assets(self) -> None:
        """Gather the asset set again off the UI thread, of the workspace as
        it stands: the set shown stays until the new one lands, and a gather
        a newer one overtakes is dropped."""
        view = self._workspace.view()
        self._held = held_assets(view.changes)
        assets = self._assets
        self._asset_reader.ask(
            lambda: (assets.gather(view), assets.refused),
            self._assets_gathered,
            self._assets_refused,
        )

    def sources_changed(self) -> None:
        """What is pending changed: the asset set is gathered again when the
        staged graphics or tilemaps moved, any other change costing their
        comparison, and :attr:`patches_changed` and :attr:`changed` say
        when the tables' or the settings' set changed."""
        if held_assets(self._workspace.view().changes) != self._held:
            self.gather_assets()
        patches = self._patches
        drawn = self.regather()
        if self._patches != patches:
            self.patches_changed.emit()
        if drawn:
            self.changed.emit()

    def drew(self, level: int, patches: Mapping[int, bytes]) -> None:
        """``level``'s picture shown was loaded with ``patches``."""
        self._drawn[level] = patches

    def forget_drawn(self, level: int) -> None:
        """``level``'s tab is gone."""
        self._drawn.pop(level, None)

    def drawn_patches(self, level: int) -> Mapping[int, bytes] | None:
        """The set ``level``'s picture was loaded with; ``None`` before its
        first picture."""
        return self._drawn.get(level)

    def drawn_data(self, level: int, table: SourceTable) -> bytes | None:
        """``table``'s bytes as ``level``'s picture was loaded with them;
        ``None`` before its first picture, or with no built ROM."""
        patches = self._drawn.get(level)
        return None if patches is None else self._gather.shown(table, patches)

    def tables_shown(
        self, tables: Iterable[SourceTable], patches: Mapping[int, bytes]
    ) -> tuple[bytes, ...] | None:
        """``tables``' bytes under ``patches``, over the built ROM the
        tables were last gathered against
        (:meth:`~shiny_egg.preview.Gather.tables_shown`)."""
        return self._gather.tables_shown(tables, patches)

    def close(self) -> None:
        """End the asset gather's thread; a gather in flight is dropped."""
        self._asset_reader.close()

    def _tables_gather(self) -> Gather:
        """A gather of the tables the workspace's built ROM holds."""
        if self._workspace is None:
            return Gather()
        return Gather(tables(built_features(self._workspace.project)))

    def _combine(self) -> None:
        def laid(
            settings: dict[int, bytes], tables: dict[int, bytes]
        ) -> dict[int, bytes]:
            below = layer(layer(self._asset_patches, settings), self._tiles.patches)
            return layer(below, tables)

        self._patches = laid(
            self._settings.patches, layer(self._yoshi.patches, self._gather.patches)
        )
        self._drawn_set = laid(self._settings.drawn, self._gather.drawn)
        self._code_patches = layer(self._tiles.patches, self._gather.drawn)

    def _assets_gathered(
        self, found: tuple[dict[int, bytes], AssetPreviewError | None]
    ) -> None:
        """A gather landed with the asset set, or with the refusal it raised
        before, which still stands for the same inputs."""
        patches, refused = found
        self._refuse("" if refused is None else str(refused))
        self._show_assets(patches)

    def _assets_refused(self, error: Exception) -> None:
        """The asset set cannot be gathered: said, standing, and no asset
        patch is shown. One that waits on a build to price the compressed
        files is no refusal and says nothing: a built project's cache is
        cold when its features moved, and the level waits on that build to
        be shown already; :meth:`built` gathers again."""
        if isinstance(error, UnpricedUntilBuilt):
            self._refuse("")
            self._show_assets({})
            return
        sentence = failure_text(error, AssetPreviewError)
        self.warned.emit(f"The edited graphics and tilemaps are not shown: {sentence}")
        self._refuse(sentence)
        self._show_assets({})

    def _refuse(self, sentence: str) -> None:
        """:attr:`asset_refusal` is ``sentence``, said when it changed."""
        if sentence != self._refusal:
            self._refusal = sentence
            self.refusal_changed.emit(sentence)

    def _show_assets(self, patches: dict[int, bytes]) -> None:
        """:attr:`patches_changed` and :attr:`changed` say when ``patches``
        differs from the asset set shown."""
        if patches == self._asset_patches:
            return
        self._asset_patches = patches
        self._combine()
        self.patches_changed.emit()
        self.changed.emit()
