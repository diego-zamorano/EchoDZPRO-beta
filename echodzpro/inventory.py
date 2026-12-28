"""Validate the v1.00 requirements inventory; standard library only."""
from pathlib import Path
import csv
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))

def load_inventory():
    meta = json.loads((DOCS / "inventory.json").read_text(encoding="utf-8"))
    return meta, read_csv(DOCS / "matriz_paridad.csv"), read_csv(DOCS / "inventario_modulos_matlab.csv")

def validate_inventory(reference=None):
    meta, requirements, modules = load_inventory()
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    require(meta["project"] == "EchoDZPRO" and meta["version"] == "1.00", "Invalid release identity.")
    require(len(requirements) == meta["requirements"], "Requirement count mismatch.")
    require(len(modules) == meta["matlab_files"], "Module count mismatch.")
    by_id = {r["id"]: r for r in requirements}
    by_name = {m["nombre"]: m for m in modules}
    require(len(by_id) == len(requirements), "Duplicate requirement ID.")
    require(len(by_name) == len(modules), "Duplicate module basename.")
    require(len({m["archivo"] for m in modules}) == len(modules), "Duplicate source path.")
    require(sum(m["nombre_contiene_test"] == "true" for m in modules) == meta["test_named_files"], "Test filename count mismatch.")
    require(sum(r["id"].startswith("F") for r in requirements) == meta["filter_types"], "Filter count mismatch.")
    inverse = {n: set() for n in by_name}
    for r in requirements:
        require(bool(r["criterio_aceptacion"].strip()), f"Missing acceptance criterion: {r['id']}")
        require(r["modalidad"] in {"Común", "RSD", "Seismics", "3D", "Radar", "Excluido"}, f"Unexpected scope: {r['id']}")
        expected_status = "excluido" if r["modalidad"] == "Excluido" or r["id"] == "S08" else ("implementado" if r["id"] in ({"C03", "C14", "P01", "S01", "S02", "S03"} | {f"F{i:02d}" for i in range(1,15)}) else "pendiente")
        if r["id"] in {"D01", "X01", "C01", "C02", "C05", "C06", "C07", "C08", "C10", "R04", "R05", "R06", "R07", "R08", "R09", "R10", "R11", "R12", "R13", "R15", "R17", "S04", "S06", "S07", "P02", "P03", "P04", "P05", "P06", "S09", "S10", "S11", "S12", "F28", "F29", "F15", "F16", "F17", "F18", "F19", "F20", "F21", "F22", "F23", "F24", "F25", "C04", "C09", "C11", "C12", "R01", "R02", "R03", "R14", "R18", "S05", "S16", "S13", "S14", "S15", "F30", "F31", "S19", "P07", "F27", "C13", "R16", "S17", "S18", "F26"}:
            expected_status = "implementado_parcial"
        require(r["estado_python"] == expected_status, f"Unexpected implementation status: {r['id']}")
        require(r["hito"] == "fuera" if r["modalidad"] == "Excluido" else r["hito"] in {f"1.{i:02d}" for i in range(60)}, "Invalid milestone.")
        if r["modalidad"] == "3D":
            require(r["hito"] in {f"1.{i:02d}" for i in range(50,60)}, "3D must remain after the 2D release.")
        refs = r["referencia_matlab"].split("; ")
        for n in refs:
            require(n in by_name, f"Unknown source module: {n}")
            inverse[n].add(r["id"])
        for n in filter(None, r["pruebas_matlab"].split("; ")):
            require(n in refs and "test" in n.lower(), f"Unlinked test: {n}")
    for m in modules:
        require(set(filter(None,m["requisitos"].split("; "))) == inverse[m["nombre"]], f"Broken reverse links: {m['nombre']}")
        require(len(m["sha256"]) == 64 and all(c in "0123456789abcdef" for c in m["sha256"]), "Invalid SHA-256.")
    if reference is not None:
        reference = Path(reference)
        with reference.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        require(digest == meta["reference_sha256"], "Reference archive differs from audited v3.122.")
        with zipfile.ZipFile(reference) as archive:
            require(archive.testzip() is None, "Corrupt reference ZIP.")
            actual = [p for p in archive.namelist() if p.endswith(".m")]
            require(set(actual) == {m["archivo"] for m in modules} and len(actual) == len(modules), "Reference module set differs.")
            for m in modules:
                b = archive.read(m["archivo"])
                require(len(b) == int(m["bytes"]) and hashlib.sha256(b).hexdigest() == m["sha256"], f"Source mismatch: {m['archivo']}")
    return {"requirements": len(requirements), "modules": len(modules), "filters": meta["filter_types"], "reference_verified": reference is not None}
