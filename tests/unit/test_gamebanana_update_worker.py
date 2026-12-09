from workers.gamebanana.update_worker import ResolveGameBananaUpdatesThread


def _file(file_id, version, timestamp=0, name=None):
    return {
        "metadata": {
            "gb_file_id": file_id,
            "timestamp": timestamp,
            "file_version": version,
            "version": version or "9.9",  # the page version a resolution falls back to
            "file_name": name,
        }
    }


def _updates(candidate, files):
    return ResolveGameBananaUpdatesThread._newer_resolutions(candidate, files)


def test_the_same_version_in_any_package_is_not_an_update():
    candidate = {"file_id": 10, "file_timestamp": 10, "version": "1.0"}

    assert _updates(candidate, [_file(11, "1.0.0", 20), _file(12, "1.0", 30)]) == ([], False)


def test_a_mod_without_file_marker_compares_its_own_version():
    newer = _file(11, "2.0.0")

    assert _updates({"version": "1.0.0"}, [newer]) == ([newer], False)


def test_every_file_of_a_newer_release_is_offered():
    candidate = {"file_id": 10, "file_timestamp": 100, "version": "0.1.1"}
    files = [_file(12, "0.1.2", 212), _file(11, "0.1.2", 211)]

    assert _updates(candidate, files) == (files, False)


def test_only_higher_versions_are_offered():
    candidate = {"file_id": 10, "file_timestamp": 100, "version": "1.0"}
    older, newer = _file(11, "0.9", 300), _file(12, "1.1", 5)

    assert _updates(candidate, [older, newer])[0] == [newer]


def test_a_release_under_new_file_names_is_offered_for_a_choice():
    installed = _file(1, "1.0.0", 10, "old.zip")
    windows, linux = _file(2, "1.0.1", 20, "windows.zip"), _file(3, "1.0.1", 21, "linux.zip")
    middle = _file(4, "1.0.0.5", 15, "old.zip")

    assert _updates({"file_id": 1}, [linux, windows, middle, installed]) == ([linux, windows], True)


def test_a_new_unversioned_upload_is_offered_although_the_page_keeps_its_version():
    installed, upload = _file(10, "", 10, "mod.zip"), _file(11, "", 20, "mod.zip")
    candidate = {"file_id": 10, "version": "9.9"}

    assert _updates(candidate, [upload, installed]) == ([upload], False)


def test_the_installed_unversioned_file_is_not_offered_again():
    installed = _file(11, "", 20, "mod.zip")

    assert _updates({"file_id": 11, "version": "9.9"}, [installed, _file(10, "", 10, "mod.zip")]) == ([], False)


def test_only_the_newest_unversioned_upload_is_offered():
    files = [_file(13, "", 30, "mod.zip"), _file(12, "", 20, "mod.zip"), _file(10, "", 10, "mod.zip")]

    assert _updates({"file_id": 10}, files)[0] == [files[0]]


def test_a_newer_unversioned_file_updates_a_versioned_install():
    installed, upload = _file(10, "1.0", 10, "mod_v1.0.zip"), _file(11, "", 20, "mod.zip")

    assert _updates({"file_id": 10}, [upload, installed])[0] == [upload]


def test_an_older_versioned_file_does_not_replace_a_newer_unversioned_install():
    installed, older = _file(11, "", 20, "mod.zip"), _file(10, "2.0", 10, "mod_v2.0.zip")

    assert _updates({"file_id": 11, "version": "9.9"}, [installed, older]) == ([], False)


def test_a_later_versioned_file_updates_an_unversioned_install():
    installed, release = _file(10, "", 10, "mod.zip"), _file(11, "2.0", 20, "mod_v2.0.zip")

    assert _updates({"file_id": 10}, [release, installed])[0] == [release]


def test_the_update_comes_from_the_installed_file_variant():
    windows_old, linux_old = _file(1, "", 10, "Mod_Windows.zip"), _file(2, "", 11, "Mod_Linux.zip")
    windows_new, linux_new = _file(3, "", 20, "Mod_Windows.zip"), _file(4, "", 21, "Mod_Linux.zip")
    files = [linux_new, windows_new, linux_old, windows_old]

    assert _updates({"file_id": 1}, files) == ([windows_new], False)


def test_another_variant_alone_is_no_update():
    addon_installed, main_new = _file(1, "", 10, "Addon.zip"), _file(2, "", 20, "Main.zip")

    assert _updates({"file_id": 1}, [main_new, addon_installed]) == ([], False)


def test_the_stored_file_name_finds_the_variant_when_the_file_left_the_page():
    windows_new, linux_new = _file(3, "1.1", 20, "Mod_v1.1_Windows.zip"), _file(4, "1.1", 21, "Mod_v1.1_Linux.zip")
    candidate = {"file_id": 1, "file_timestamp": 10, "file_version": "1.0", "file_name": "Mod_v1.0_Windows.zip"}

    assert _updates(candidate, [linux_new, windows_new]) == ([windows_new], False)


def test_an_unknown_variant_on_a_page_with_several_needs_a_choice():
    windows_new, linux_new = _file(3, "", 20, "Mod_Windows.zip"), _file(4, "", 21, "Mod_Linux.zip")

    assert _updates({"file_id": 1, "file_timestamp": 10}, [linux_new, windows_new]) == ([linux_new, windows_new], True)


def test_a_mod_from_an_older_g3m_takes_only_uploads_after_its_install():
    before, after = _file(10, "", 50), _file(11, "", 150)

    assert _updates({"version": "1.0.0", "installed_at": 100}, [after, before])[0] == [after]
    assert _updates({"version": "1.0.0", "installed_at": 200}, [after, before]) == ([], False)


def test_nothing_is_offered_without_anything_to_compare():
    assert _updates({}, [_file(11, "", 20)]) == ([], False)


def test_a_marker_without_timestamp_takes_it_from_the_page():
    installed, sibling = _file(10, "", 10), _file(11, "", 20)

    assert _updates({"file_id": 10}, [installed, sibling])[0] == [sibling]
