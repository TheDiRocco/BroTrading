"""Gèle les oracles (sha256, fins de ligne LF) et marque les items `passing` avec la preuve donnée en argument."""
import hashlib, json, pathlib, sys
root = pathlib.Path(__file__).resolve().parents[3]; path = pathlib.Path(__file__).with_name("FEATURES.json")
data = json.loads(path.read_text("utf-8")); digest = lambda p: hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
oracles = []
for item in data["items"]:
    test = next((root / "tests/acceptance").glob(f"test_{item['id'].lower().replace('-', '')}_*.py"))
    oracles.append({"chemin": str(test.relative_to(root)).replace("\\", "/"), "item": item["id"], "sha256": digest(test)})
    item["statut"], item["preuve"] = "passing", sys.argv[1]
for double in sorted((root / "tests/fixtures/updown").glob("*.py")):
    oracles.append({"chemin": str(double.relative_to(root)).replace("\\", "/"), "item": "doublure", "sha256": digest(double)})
data["oracles"] = oracles
path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8"); print(len(oracles), "fichiers gelés")
