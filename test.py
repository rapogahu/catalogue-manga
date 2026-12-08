
from app.extensions.manager import ExtensionManager


manager = ExtensionManager()

print("DISCOVERED:")
for path in manager.discover():
    print(path)

print("\nLOADING EXTENSIONS:")
loaded_extensions = manager.load_all()

for extension in loaded_extensions:
    print(f"\nExtension: {extension.name}")
    print(f"Package ID: {extension.package_id}")
    print(f"Version: {extension.version}")
    print(f"Database ID: {extension.database_id}")

    print("Sources:")
    for source in extension.sources:
        print(
            f"  {source.id} | "
            f"{source.name} | "
            f"{source.lang} | "
            f"{source.base_url}"
        )
