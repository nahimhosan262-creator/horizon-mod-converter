import io
import json
import zipfile

import pytest

from app.main import convert_jar_bytes


def make_jar(entries=None):
    entries = entries or {
        "fabric.mod.json": json.dumps({
            "schemaVersion": 1,
            "id": "sample_mod",
            "version": "1.2.3",
            "name": "Sample Mod",
            "authors": ["Test"]
        }),
        "assets/sample_mod/lang/en_us.json": '{"item.sample_mod.gem":"Gem"}',
        "data/sample_mod/recipe/gem.json": '{"type":"minecraft:crafting_shaped"}',
        "com/example/Mod.class": b"not included",
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, value in entries.items():
            archive.writestr(name, value)
    return out.getvalue()


def test_builds_hmod_with_manifest_and_resources():
    package, report = convert_jar_bytes(make_jar(), "sample.jar")
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        names = set(archive.namelist())
        assert "horizon-mod.toml" in names
        assert "assets/sample_mod/lang/en_us.json" in names
        assert "data/sample_mod/recipe/gem.json" in names
        assert not any(name.endswith(".class") for name in names)
        manifest = archive.read("horizon-mod.toml").decode()
        assert 'api = "0.2"' in manifest
        assert 'capabilities = ["registries"]' in manifest
    assert report["files_copied"] == 2
    assert report["files_skipped"] >= 2


def test_rejects_non_fabric_archive():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("hello.txt", "hello")
    with pytest.raises(ValueError, match="fabric.mod.json"):
        convert_jar_bytes(out.getvalue(), "not-a-mod.jar")


def test_rejects_path_traversal():
    with pytest.raises(ValueError, match="Unsafe archive path"):
        convert_jar_bytes(make_jar({
            "fabric.mod.json": json.dumps({"id": "bad", "version": "1"}),
            "../escape.txt": "bad"
        }), "bad.jar")


def test_rejects_invalid_json_resource():
    with pytest.raises(ValueError, match="No valid resource files"):
        convert_jar_bytes(make_jar({
            "fabric.mod.json": json.dumps({"id": "broken", "version": "1"}),
            "assets/broken/lang/en_us.json": "{invalid"
        }), "broken.jar")


def test_rejects_invalid_mod_id():
    with pytest.raises(ValueError, match="invalid id"):
        convert_jar_bytes(make_jar({
            "fabric.mod.json": json.dumps({"id": "../bad", "version": "1"}),
            "assets/example/file.txt": "x"
        }), "bad.jar")



def test_official_horizon_build_and_check_are_required(monkeypatch):
    from pathlib import Path
    import subprocess

    from app.main import build_horizon_mod

    package, _ = convert_jar_bytes(make_jar(), "sample.jar")
    calls = []

    def fake_run(args, cwd, **kwargs):
        calls.append(args)
        if args[-1] == "build":
            output = Path(cwd) / "target" / "horizon-mod" / "sample_mod.hmod"
            output.parent.mkdir(parents=True)
            output.write_bytes(b"official-hmod")
        return subprocess.CompletedProcess(args, 0, stdout="validated", stderr="")

    monkeypatch.setattr("app.main.subprocess.run", fake_run)
    result, log = build_horizon_mod(package, "sample_mod")

    assert result == b"official-hmod"
    assert len(calls) == 2
    assert calls[0] == ["cargo-horizon-mod", "build"]
    assert calls[1][0:2] == ["cargo-horizon-mod", "check"]
    assert "validated" in log


def test_official_horizon_build_failure_is_not_downloaded(monkeypatch):
    import subprocess

    from app.main import build_horizon_mod

    package, _ = convert_jar_bytes(make_jar(), "sample.jar")

    def fake_run(args, cwd, **kwargs):
        return subprocess.CompletedProcess(args, 1, stdout="", stderr="invalid manifest")

    monkeypatch.setattr("app.main.subprocess.run", fake_run)
    with pytest.raises(ValueError, match="Horizon build rejected"):
        build_horizon_mod(package, "sample_mod")
