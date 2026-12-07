"""Validate local source and translation consistency without importing HA."""
import ast
import json
from pathlib import Path
from test_support import integration_constants

REPOSITORY = Path(__file__).resolve().parents[1]
ROOT = REPOSITORY / "custom_components/alnor_brdg_discovery"


def leaf_keys(value, prefix=()):
    if isinstance(value, dict):
        return {key for name, child in value.items() for key in leaf_keys(child, (*prefix, name))}
    return {prefix}


def main():
    for path in [*ROOT.glob("*.py"), *(REPOSITORY / "pyalnor").glob("*.py")]:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for path in (ROOT / "frontend").glob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    source = json.loads((ROOT / "strings.json").read_text(encoding="utf-8"))
    for path in (ROOT / "translations").glob("*.json"):
        translated = json.loads(path.read_text(encoding="utf-8"))
        assert leaf_keys(translated) == leaf_keys(source), f"Translation keys differ: {path}"
    constants = integration_constants()
    products = constants["BINDING_PRODUCTS"]
    assert constants["DEFAULT_BINDING_MODEL"] in products
    assert set(source["entity"]["select"]["binding_model"]["state"]) == {model.lower() for model in products}
    assert {item["product_id"] for item in products.values()} <= set(constants["SUPPORTED_PRODUCTS"])
    json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    print("Python syntax, JSON, translation keys and binding configuration: OK")


if __name__ == "__main__":
    main()
