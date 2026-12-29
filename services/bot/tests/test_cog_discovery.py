from __future__ import annotations

from pathlib import Path

from core.bot import discover_cogs


def test_discovers_modules_and_extension_packages_only(tmp_path):
	names = discover_cogs(Path("cogs"))

	assert "basic" in names
	assert "mod" in names  # package with setup()

	(tmp_path / "plain").mkdir()
	(tmp_path / "plain" / "__init__.py").touch()  # package without setup()
	assert discover_cogs(tmp_path) == []
