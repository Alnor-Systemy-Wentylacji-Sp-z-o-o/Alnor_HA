"""Validate local source and translation consistency without importing HA."""
import ast
import json
from pathlib import Path
from test_support import integration_constants

ROOT = Path(__file__).resolve().parents[1]


def leaf_keys(value, prefix=()):
    if isinstance(value, dict):
        return {key for name, child in value.items() for key in leaf_keys(child, (*prefix, name))}
    return {prefix}


def main():
    for path in [*ROOT.glob("*.py"), *(ROOT / "pyalnor").glob("*.py")]:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    companion = ROOT / "frontend" / "custom_components" / "alnor_frontend"
    for path in companion.rglob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    json.loads((companion / "manifest.json").read_text(encoding="utf-8"))
    frontend_strings = json.loads((companion / "strings.json").read_text(encoding="utf-8"))
    for path in (companion / "translations").glob("*.json"):
        assert leaf_keys(json.loads(path.read_text(encoding="utf-8"))) == leaf_keys(frontend_strings), path
    source = json.loads((ROOT / "strings.json").read_text(encoding="utf-8"))
    for path in (ROOT / "translations").glob("*.json"):
        translated = json.loads(path.read_text(encoding="utf-8"))
        assert leaf_keys(translated) == leaf_keys(source), f"Translation keys differ: {path}"
    constants = integration_constants()
    products = constants["BINDING_PRODUCTS"]
    assert constants["DEFAULT_BINDING_MODEL"] in products
    assert set(source["entity"]["select"]["binding_model"]["state"]) == set(products)
    assert {item["product_id"] for item in products.values()} <= set(constants["SUPPORTED_PRODUCTS"])
    json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    print("Python syntax, JSON, translation keys and binding configuration: OK")


if __name__ == "__main__":
    main()
