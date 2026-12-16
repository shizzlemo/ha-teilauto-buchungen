"""Bild-Entität: Foto des Fahrzeugs der nächsten Buchung."""
from __future__ import annotations

import logging
import mimetypes
from pathlib import Path

import aiohttp

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import USER_AGENT
from .coordinator import TeilautoConfigEntry, TeilautoCoordinator
from .entity import TeilautoEntity

_LOGGER = logging.getLogger(__name__)
MAX_IMAGE_BYTES = 5_000_000


async def async_setup_entry(
    hass: HomeAssistant, entry: TeilautoConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([NextBookingImage(hass, entry.runtime_data)])


class NextBookingImage(TeilautoEntity, ImageEntity):
    """Modellfoto der nächsten Buchung."""

    def __init__(self, hass: HomeAssistant, coordinator: TeilautoCoordinator) -> None:
        TeilautoEntity.__init__(self, coordinator, "next_booking_photo")
        ImageEntity.__init__(self, hass)
        self._attr_image_url = self._current_url()
        self._attr_image_last_updated = dt_util.utcnow()
        self._session = async_get_clientsession(hass)
        self._cache_url: str | None = None
        self._cache_data: bytes | None = None
        self._cache_type = "image/jpeg"

    async def async_image(self) -> bytes | None:
        """Lädt das Bild selbst (mit eigenem User-Agent) und hält es im Speicher."""
        url = self._attr_image_url
        if not url:
            return None
        if url != self._cache_url or not self._cache_data:
            data, ctype = await self._load(url)
            if data is None:
                return None
            self._cache_url, self._cache_data, self._cache_type = url, data, ctype or "image/jpeg"
        self._attr_content_type = self._cache_type
        return self._cache_data

    async def _load(self, url: str) -> tuple[bytes | None, str | None]:
        if url.startswith("/local/"):
            return await self.hass.async_add_executor_job(self._read_local, url)
        if not url.startswith("https://"):
            return None, None
        try:
            async with self._session.get(
                url, headers={"User-Agent": USER_AGENT}, timeout=aiohttp.ClientTimeout(total=20)
            ) as resp:
                if resp.status != 200:
                    _LOGGER.warning("Fahrzeugfoto konnte nicht geladen werden (HTTP %s): %s", resp.status, url)
                    return None, None
                ctype = resp.headers.get("Content-Type", "").split(";")[0].strip()
                if not ctype.startswith("image/"):
                    _LOGGER.warning("Fahrzeugfoto hat unerwarteten Typ %r: %s", ctype, url)
                    return None, None
                chunks: list[bytes] = []
                size = 0
                async for chunk in resp.content.iter_chunked(65536):
                    size += len(chunk)
                    if size > MAX_IMAGE_BYTES:
                        _LOGGER.warning("Fahrzeugfoto ist zu groß: %s", url)
                        return None, None
                    chunks.append(chunk)
                return b"".join(chunks), ctype
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.warning("Fahrzeugfoto konnte nicht geladen werden (%s): %s", err, url)
            return None, None

    def _read_local(self, url: str) -> tuple[bytes | None, str | None]:
        """Liest /local/… aus dem www-Ordner (mit Schutz vor Pfad-Tricks)."""
        base = Path(self.hass.config.path("www")).resolve()
        target = (base / url[len("/local/"):].split("?")[0]).resolve()
        ctype = mimetypes.guess_type(target.name)[0] or ""
        if base not in target.parents or not target.is_file() or not ctype.startswith("image/"):
            _LOGGER.warning("Eigenes Fahrzeugfoto nicht gefunden oder ungültig: %s", url)
            return None, None
        if target.stat().st_size > MAX_IMAGE_BYTES:
            return None, None
        return target.read_bytes(), ctype

    def _current_url(self) -> str | None:
        return self._next["photo"] if self._next else None

    @callback
    def _handle_coordinator_update(self) -> None:
        url = self._current_url()
        if url != self._attr_image_url:
            self._attr_image_url = url
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()
