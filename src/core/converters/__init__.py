"""Format converter implementations."""
from __future__ import annotations

from core.converters.archive_converter import ArchiveConverter
from core.converters.audio_converter import AudioConverter
from core.converters.data_converter import DataConverter
from core.converters.document_converter import DocumentConverter
from core.converters.image_converter import ImageConverter
from core.converters.video_converter import VideoConverter
from core.registry import ConverterRegistry


def create_default_registry() -> ConverterRegistry:
    registry = ConverterRegistry()
    registry.register(ImageConverter())
    registry.register(VideoConverter())
    registry.register(AudioConverter())
    registry.register(DocumentConverter())
    registry.register(ArchiveConverter())
    registry.register(DataConverter())
    return registry
