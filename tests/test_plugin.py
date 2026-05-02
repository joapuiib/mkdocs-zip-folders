import os
import subprocess
import tarfile
import zipfile

import pytest
import yaml


# ---------------------------------------------------------------------------
# Session fixture: one build, all scenarios
# ---------------------------------------------------------------------------

DOCS = {
    # Used by: TestFormats, TestFiltering (allFiles)
    "allFiles/main.c":        "int main(){}",
    "allFiles/main.h":        "// header",
    "allFiles/main.o":        "binary",
    "allFiles/sub/helper.c":  "void help(){}",
    "allFiles/sub/helper.o":  "binary",

    # Used by: TestFiltering (exclude *.o)
    "excludeO/main.c":        "int main(){}",
    "excludeO/main.h":        "// header",
    "excludeO/main.o":        "binary",
    "excludeO/sub/helper.c":  "void help(){}",
    "excludeO/sub/helper.o":  "binary",

    # Used by: TestFiltering (include *.c only)
    "includeC/main.c":        "int main(){}",
    "includeC/main.h":        "// header",
    "includeC/main.o":        "binary",
    "includeC/sub/helper.c":  "void help(){}",

    # Used by: TestFiltering (include *.c + *.o, exclude main.o)
    "combined/main.c":        "int main(){}",
    "combined/main.h":        "// header",
    "combined/main.o":        "binary",
    "combined/sub/helper.o":  "binary",

    # Used by: TestFiltering (exclude sub/*)
    "subExclude/main.c":      "int main(){}",
    "subExclude/sub/help.c":  "void help(){}",

    # Used by: TestMultipleFolders
    "folderA/file_a.txt":     "hello",
    "folderB/script.py":      "pass",
    "folderB/script.pyc":     "bytecode",

    # Used by: TestEdgeCases
    "singleFile/placeholder.txt": "",
}

PLUGIN_CONFIG = {
    "folders": [
        "allFiles",
        {"excludeO":    {"exclude": ["*.o"]}},
        {"includeC":    {"include": ["*.c"]}},
        {"combined":    {"include": ["*.c", "*.o"], "exclude": ["main.o"]}},
        {"subExclude":  {"exclude": ["sub/*"]}},
        "folderA",
        {"folderB":     {"exclude": ["*.pyc"]}},
        "singleFile",
        "nonexistent",
    ],
    "formats": ["zip", "tar.gz"],
}


@pytest.fixture(scope="session")
def site(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("project")
    docs_dir = tmp / "docs"
    docs_dir.mkdir()
    (docs_dir / "index.md").write_text("# Home")

    for rel, content in DOCS.items():
        p = docs_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    mkdocs_config = {
        "site_name": "Test",
        "docs_dir":  "docs",
        "site_dir":  "site",
        "plugins":   [{"zip_folders": PLUGIN_CONFIG}],
    }
    (tmp / "mkdocs.yml").write_text(yaml.dump(mkdocs_config))

    result = subprocess.run(
        ["mkdocs", "build"],
        cwd=str(tmp),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr

    return tmp / "site"


def zip_names(site, folder):
    with zipfile.ZipFile(site / f"{folder}.zip") as zf:
        return set(zf.namelist())


def tar_names(site, folder):
    with tarfile.open(site / f"{folder}.tar.gz") as tf:
        return set(tf.getnames())


# ---------------------------------------------------------------------------
# Archive formats
# ---------------------------------------------------------------------------

class TestFormats:
    def test_zip_created(self, site):
        assert (site / "allFiles.zip").exists()

    def test_tar_gz_created(self, site):
        assert (site / "allFiles.tar.gz").exists()

    def test_tar_gz_contains_files(self, site):
        members = tar_names(site, "allFiles")
        assert "main.c" in members
        assert os.path.join("sub", "helper.c") in members


# ---------------------------------------------------------------------------
# File filtering
# ---------------------------------------------------------------------------

class TestFiltering:
    def test_no_filter_includes_all_files(self, site):
        members = zip_names(site, "allFiles")
        assert {"main.c", "main.h", "main.o"}.issubset(members)
        assert os.path.join("sub", "helper.c") in members
        assert os.path.join("sub", "helper.o") in members

    def test_exclude_pattern(self, site):
        members = zip_names(site, "excludeO")
        assert "main.c" in members
        assert "main.h" in members
        assert "main.o" not in members
        assert os.path.join("sub", "helper.o") not in members
        assert os.path.join("sub", "helper.c") in members

    def test_include_pattern(self, site):
        members = zip_names(site, "includeC")
        assert "main.c" in members
        assert os.path.join("sub", "helper.c") in members
        assert "main.h" not in members
        assert "main.o" not in members

    def test_include_and_exclude_combined(self, site):
        members = zip_names(site, "combined")
        assert "main.c" in members
        assert "main.o" not in members                          # excluded explicitly
        assert os.path.join("sub", "helper.o") in members      # .o but not main.o

    def test_subdirectory_exclude(self, site):
        members = zip_names(site, "subExclude")
        assert "main.c" in members
        assert os.path.join("sub", "help.c") not in members


# ---------------------------------------------------------------------------
# Multiple folders
# ---------------------------------------------------------------------------

class TestMultipleFolders:
    def test_each_folder_gets_own_zip(self, site):
        assert (site / "folderA.zip").exists()
        assert (site / "folderB.zip").exists()

    def test_filtered_folder_respects_exclude(self, site):
        members = zip_names(site, "folderB")
        assert "script.py" in members
        assert "script.pyc" not in members

    def test_plain_folder_includes_all(self, site):
        members = zip_names(site, "folderA")
        assert "file_a.txt" in members


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_missing_folder_does_not_crash_build(self, site):
        assert not (site / "nonexistent.zip").exists()

    def test_single_file_folder(self, site):
        members = zip_names(site, "singleFile")
        assert "placeholder.txt" in members
