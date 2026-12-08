import importlib.util
import json
import re
import sys

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.database import (
    add_extension,
    add_source,
    get_extension_by_package_id,
)
from app.extensions.base import BaseExtension
from app.extensions.models import SourceInfo


PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXTENSIONS_DIR = PROJECT_ROOT / "extensions"


@dataclass
class LoadedExtension:
    package_id: str
    name: str
    version: str
    instance: BaseExtension
    database_id: int
    sources: list[SourceInfo]


class ExtensionManager:
    def __init__(self, extensions_dir: Path = EXTENSIONS_DIR):
        self.extensions_dir = extensions_dir
        self.loaded: dict[str, LoadedExtension] = {}

    def discover(self) -> list[Path]:
        """Find extension directories containing manifest.json."""

        if not self.extensions_dir.exists():
            return []

        return sorted(
            path.parent
            for path in self.extensions_dir.glob("*/manifest.json")
        )

    def _read_manifest(self, extension_dir: Path) -> dict[str, Any]:
        """Read and minimally validate an extension manifest."""

        manifest_path = extension_dir / "manifest.json"

        if not manifest_path.is_file():
            raise FileNotFoundError(
                f"Manifest not found: {manifest_path}"
            )

        with manifest_path.open("r", encoding="utf-8") as file:
            manifest = json.load(file)

        required_fields = (
            "id",
            "name",
            "version",
            "entrypoint",
            "sources",
        )

        for field in required_fields:
            if field not in manifest:
                raise ValueError(
                    f"Missing manifest field: {field}"
                )

        if not isinstance(manifest["sources"], list):
            raise ValueError("Manifest sources must be a list")

        return manifest

    def _load_class(
        self,
        extension_dir: Path,
        entrypoint: str,
        package_id: str,
    ) -> type[BaseExtension]:
        """Import an extension class using its entrypoint."""

        if ":" not in entrypoint:
            raise ValueError(
                "Entrypoint must have format 'module:ClassName'"
            )

        module_name, class_name = entrypoint.split(":", 1)

        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_.]*", module_name):
            raise ValueError("Invalid entrypoint module name")

        if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", class_name):
            raise ValueError("Invalid entrypoint class name")

        module_path = extension_dir.joinpath(
            *module_name.split(".")
        ).with_suffix(".py")

        if not module_path.is_file():
            raise FileNotFoundError(
                f"Extension module not found: {module_path}"
            )

        safe_id = re.sub(r"\W+", "_", package_id)
        internal_name = f"cataloguemanga_extension_{safe_id}"

        spec = importlib.util.spec_from_file_location(
            internal_name,
            module_path,
        )

        if spec is None or spec.loader is None:
            raise ImportError(
                f"Cannot load extension module: {module_path}"
            )

        module = importlib.util.module_from_spec(spec)
        sys.modules[internal_name] = module

        try:
            spec.loader.exec_module(module)
        except Exception:
            sys.modules.pop(internal_name, None)
            raise

        extension_class = getattr(module, class_name, None)

        if extension_class is None:
            raise AttributeError(
                f"Class '{class_name}' not found in {module_path}"
            )

        if not isinstance(extension_class, type):
            raise TypeError("Extension entrypoint must reference a class")

        if not issubclass(extension_class, BaseExtension):
            raise TypeError(
                "Extension class must inherit from BaseExtension"
            )

        return extension_class




    def load_extension(
        self,
        extension_dir: Path,
    ) -> LoadedExtension | None:
        """Load an enabled extension and register its sources."""

        extension_dir = extension_dir.resolve()
        manifest = self._read_manifest(extension_dir)

        package_id = manifest["id"]

        extension_db_id = add_extension(
            name=manifest["name"],
            package_id=package_id,
            version=manifest["version"],
        )

        for source in manifest["sources"]:
            add_source(
                extension_id=extension_db_id,
                source_key=source["id"],
                name=source["name"],
                base_url=source["base_url"],
                language_code=source["lang"],
            )

        extension_record = get_extension_by_package_id(package_id)

        if not extension_record or not extension_record["is_enabled"]:
            self.loaded.pop(package_id, None)
            return None

        if package_id in self.loaded:
            return self.loaded[package_id]

        extension_class = self._load_class(
            extension_dir=extension_dir,
            entrypoint=manifest["entrypoint"],
            package_id=package_id,
        )

        instance = extension_class()
        sources = instance.get_sources()

        if not isinstance(sources, list):
            raise TypeError("get_sources() must return a list")

        validated_sources = [
            source if isinstance(source, SourceInfo)
            else SourceInfo.model_validate(source)
            for source in sources
        ]

        manifest_source_ids = {
            source["id"] for source in manifest["sources"]
        }
        extension_source_ids = {
            source.id for source in validated_sources
        }

        if manifest_source_ids != extension_source_ids:
            raise ValueError(
                "Sources in manifest.json do not match get_sources()"
            )

        for source in validated_sources:
            add_source(
                extension_id=extension_db_id,
                source_key=source.id,
                name=source.name,
                base_url=source.base_url,
                language_code=source.lang,
            )

        loaded_extension = LoadedExtension(
            package_id=package_id,
            name=manifest["name"],
            version=manifest["version"],
            instance=instance,
            database_id=extension_db_id,
            sources=validated_sources,
        )

        self.loaded[package_id] = loaded_extension

        return loaded_extension



    def load_all(self) -> list[LoadedExtension]:
        results = []

        for extension_dir in self.discover():
            loaded_extension = self.load_extension(extension_dir)

            if loaded_extension is not None:
                results.append(loaded_extension)

        return results
