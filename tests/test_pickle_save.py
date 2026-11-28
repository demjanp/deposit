import pytest

from deposit import Store
from deposit.datasource import JSON, Pickle
from deposit.datasource.abstract_dbsource import AbstractDBSource


@pytest.mark.parametrize("extension", ["pickle", "json"])
def test_save_open_file_database(tmp_path, extension):
	path = tmp_path / "new directory" / f"data.{extension}"
	store = Store(keep_temp=True)
	assert store.save(path=path)
	assert store.load(path=path)

	(path.parent / f"directory.{extension}").mkdir()
	(path.parent / f"directory.{extension}" / f"nested.{extension}").touch()
	(path.parent / f"unrelated.{extension}.part").touch()
	store.add_class("Saved on update")
	assert store.save(url=path.as_uri())
	assert store.load(path=path)
	assert store.get_class("Saved on update") is not None
	assert len(list((path.parent / "_backup").glob(f"*.{extension}"))) == 1


@pytest.mark.parametrize("extension", ["pickle", "json"])
@pytest.mark.parametrize("target_name", ["second", "existing"])
def test_reject_save_with_existing_file_database(tmp_path, target_name, extension):
	folder = tmp_path / "database"
	path = folder / f"existing.{extension}"
	original = Store(keep_temp=True)
	assert original.save(path=path)
	before = path.read_bytes()

	store = Store(keep_temp=True)
	resource = tmp_path / "attachment.txt"
	resource.write_text("attachment")
	obj = store.add_object()
	obj.set_resource_descriptor("Attachment", str(resource))
	assert obj.get_descriptor("Attachment").value[2]

	with pytest.raises(Exception, match=f"Directory already contains a {extension} file") as exc:
		store.save(path=folder / f"{target_name}.{extension}")
	assert str(exc.value).endswith(str(path))
	assert path.read_bytes() == before
	assert list(folder.iterdir()) == [path]
	assert not store.is_saved()


@pytest.mark.parametrize("extension", ["pickle", "json"])
def test_reject_save_with_uppercase_sibling(tmp_path, extension):
	path = tmp_path / f"data.{extension}"
	store = Store(keep_temp=True)
	assert store.save(path=path)
	assert store.load(path=path)
	store.set_auto_backup(False)

	sibling = tmp_path / f"unrelated.{extension.upper()}"
	sibling.write_bytes(b"unrelated contents")
	before = path.read_bytes()
	with pytest.raises(Exception, match=f"Directory already contains a {extension} file") as exc:
		store.save()
	assert str(exc.value).endswith(str(sibling))
	assert path.read_bytes() == before
	assert sibling.read_bytes() == b"unrelated contents"


@pytest.mark.parametrize("datasource", [Pickle, JSON])
def test_rejected_save_keeps_configured_path(tmp_path, datasource):
	extension = datasource.EXTENSION
	path = tmp_path / f"data.{extension}"
	conflict = tmp_path / f"other.{extension}"
	conflict.touch()
	source = datasource()
	original_path = tmp_path / "original" / f"data.{extension}"
	source.set_path(original_path)
	store = Store(keep_temp=True)

	with pytest.raises(Exception, match=f"Directory already contains a {extension} file"):
		source.save(store, path=path.with_suffix(".custom"))
	assert source.get_path() == str(original_path)
	assert not path.exists()


@pytest.mark.parametrize("extension", ["pickle", "json"])
def test_save_allows_multiple_files_in_backup_directory(tmp_path, extension):
	folder = tmp_path / "_backup"
	store = Store(keep_temp=True)
	assert store.save(path=folder / f"first.{extension}")
	assert store.save(path=folder / f"second.{extension}")
	assert len(list(folder.glob(f"*.{extension}"))) == 2


def test_versioned_postgresql_backups_can_share_directory(tmp_path):
	folder = tmp_path / "_backup"
	folder.mkdir()
	store = Store(keep_temp=True)
	datasource = AbstractDBSource()
	store.set_datasource(datasource)
	saved = []
	store.set_callback_saved(saved.append)

	store.add_class("First snapshot")
	datasource.backup(store, folder)
	store.add_class("Second snapshot")
	datasource.backup(store, folder)

	snapshots = sorted(folder.glob("*.pickle"))
	assert len(snapshots) == 2
	assert [source.get_path() for source in saved] == [str(path) for path in snapshots]
	loaded = Store(keep_temp=True)
	assert loaded.load(path=snapshots[0])
	assert loaded.get_class("Second snapshot") is None
	assert loaded.load(path=snapshots[1])
	assert loaded.get_class("Second snapshot") is not None
