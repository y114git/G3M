# Changelog

## [3.4.9] - 2026-12-31

### Added

- You can skip a version, turn off automatic update checks or check for updates in **Settings**.
- **Manual Install** picks the game from the mod's GameBanana page, and **Continue Setup** says why it cannot start and takes a mod that downloads as a single file.
- On Linux, the menu entry has an icon and a description.

### Changed

- G3M is a single file on Windows and updates by replacing that file where it is, also on Linux and macOS. Windows asks for administrator permission only when G3M is in a protected folder.
- G3M now offers the stable release to users of its beta.
- Legacy builds check for updates that use the same version of PyQt.
- **Help > Getting Started** shows the options for the selected game and explains what each launch mode does.
- **Manual Install** shows which files still need a destination and tells you when the mod is saved.
- **Full Install** asks before it replaces files in a folder that already has some.
- Long messages stay readable and point to the log viewer, and a file that xdelta cannot open is named.

### Fixed

- Patches that add creation code to rooms or instances could fail to apply.
- When a patch fails, G3M shows the error and lets you skip the failed step if it can safely continue.
- Fixed G3M closing by itself during or after a one-click install from GameBanana.
- Fixed mod card buttons moving to the left after an install.
- The icon and file name follow the pointer until you drop a mod, even when the export takes a while.
- G3M checks the download before installing it. When the new version cannot start, the previous one is put back and started.
- **Manual Install** no longer treats FRICKBEARS3 skin and guard data as readme files.
- Modding tools run on the new G3MTool and G3MLib: a patch no longer carries every sprite and sound when the files next to a data file are missing, and copied scripts and objects of a mod work in the game.
- When G3M was closed while mods were applied, it restores the game files before the next launch, also from a shortcut, and asks you when a file changed in between. Before, a launch could mix files of two sessions.
- Cancelling a patch removes its working files.
- On Linux, folders, files and links open in your own programs instead of failing with a library error. The window shows its icon on Wayland.

## [3.4.8] - 2026-12-11

### Added

- FRICKBEARS3 skins and offices install without Manual installation, like guard addons, from the Mods Browser or by dragging them into G3M. Guards keep the name and voice their author gave them.

### Changed

- **Diagnostics** is out of beta. Problems now name the mods and files involved and say what to click to fix them, the summary shows fewer and clearer counts with hints, and the technical details stay in the log.

### Fixed

- Modding tools run on the new G3MTool and G3MLib: mods converted from xdelta keep their sounds in the right audio groups, merging many mods keeps the audio, events and code of every mod, and mods applied one after another keep their order.
- **Update Mods** finds new GameBanana files that have no version number, picks the file that matches the one you installed when a page has several, and no longer offers an older file as an update. Mods installed by an older G3M get the files uploaded after they were installed, and a page whose files G3M cannot tell apart asks you which one to take.
- Plugins and themes from **Downloads** install again after you switch profiles.
- **Remote Install** picks up a mod you send from GameBanana as soon as you switch back to G3M, instead of up to a minute later.
- Fixed long **Diagnostics** buttons being cut off in Russian and Spanish.
- On Linux, launching a Windows game whose data folder points inside a Steam Proton or Wine prefix now uses that prefix (`STEAM_COMPAT_DATA_PATH` / `WINEPREFIX`), so existing save data is loaded instead of starting fresh.

## [3.4.7] - 2026-12-05

### Added

- Discord status has a **Download G3M** button.

### Changed

- Modding tools run on the new G3MTool and G3MLib: big data files open faster and take much less memory.
- Discord status updates only when something changes.
- **DR Save Manager** follows the current save layout (flags, story sections, chapter data), keeps collection progress and file select summaries, and saves large values with every digit.
- Downloads start faster.

### Fixed

- Patches that delete resources used by other deleted resources apply.
- **Custom Saves Folders** keeps its backups when restoring the game files fails.
- Downloads fail clearly when a file arrives short or is cancelled, instead of leaving a broken file.
- Fixed G3M closing silently at startup on some systems, and the window lagging while it looks for a game started outside G3M.
- Uninstalling a mod deletes only that mod's own folder, and moving your data from an old G3M folder finishes the full copy first and offers itself again if it failed.
- Cell editors in **Manual installation** and the save editor stay inside their rows, also with Linux fonts.

## [3.4.6] - 2026-11-26

### Added

- Added the **Open in G3MStudio** button next to data files in Modding tools. It opens the file in G3MStudio, and a short message explains what to do when G3MStudio is missing.

### Changed

- File dialogs now open in the folder you used last, for importing, exporting and choosing files and folders.
- Patch, merge, diagnostics and Modding tools messages now say what went wrong, which mod file and game file it is about, and what to do. The technical details stay in the log. The diagnostics report is translated too.

### Fixed

- Fixed G3M crashing on Arch Linux and SteamOS when typing text and when a mod is installed through Manual installation. The Linux build now uses the keyboard, glib and font libraries of your system.
- Fixed **Diff** in Modding tools listing hundreds of untouched sprites and sounds as changed, which also made patches and merges carry things the mod never touched. Merging patches also keeps every edit when another patch deletes an object, and keeps the audio of every new sound.
- Fixed a plugin or theme showing **Failed** in Downloads after it was installed, after an update, or after a restart. Retry and Reinstall now download the file again when it is gone.
- Fixed the patching risk warning for files inside your game folder, game data folder or the mod folder. Only paths outside them are reported now, and a new file created there no longer counts as a risk.

## [3.4.5] - 2026-11-04

### Added

- Added the **Mark documents as info files automatically** checkbox: the scan sets .md and .txt files in Manual installation as info files.
- Added the **Use a mod right after it is installed** checkbox: a new mod is turned on at once, with no need to select it and press Use.

### Changed

- Dates now follow your system region format (DD-MM-YYYY, MM/DD/YYYY, and so on).
- When the automatic scan in Manual installation sets up every file of a downloaded mod, the mod now goes straight to the Library without opening the window. The **Always install through Manual installation** checkbox turns this off.

### Fixed

- Fixed several bugs and crashes.

## [3.4.4] - 2026-11-01

### Added

- Added a **+** button beside the game list in Manual installation, so a missing custom game can be added on the spot.
- A custom game can now have its own **Game ID**, also changeable when editing it.
- Added GameBanana **Remote Install**: after pairing G3M on GameBanana, mods you send from the site download here within a minute, with no prompts.
- Added a **Major** warning before launch when installed mods were made for a newer version of G3M and are not shown; it asks you to update G3M.

### Changed

- **Adjustment:** the Linux builds need glibc 2.38 or newer (Ubuntu 24.04, Debian 13, Fedora 39), not 2.34 as the 3.4.0 notes said. On older systems G3M does not start.
- Messages about damaged archives, game launch, shortcuts, exports, and imports now name the affected file, folder, or value.
- The custom game window is wider.
- Progress bars across G3M now fill smoothly, unless animations are disabled.
- **Auto-install** in the GameBanana file list is now **Yes** only for DeltaMod files and mods on the **G3M Verified** list; every other file is installed manually in Downloads.
- Refresh now also checks the GameBanana Remote Install queue right away. Pairing G3M with another GameBanana account replaces the previous pairing.
- Updated the FRICKG3M theme with new background music and font by KirbyKid.

### Fixed

- Fixed G3M not starting when a saved mod version in the Library is a damaged archive. G3M now skips that file and reports it by name.
- Declining **Force restore** after an interrupted game session now keeps your files as they are, removes the leftover backup, and no longer blocks the next launch.
- Mods that finish downloading together are now installed one after another.
- Fixed an installed local mod showing up in Mods Browser as a second card next to the same mod from GameBanana.
- Fixed Cancel not stopping a patch in progress and a deleted mod blocking the next launch; a mod can no longer be deleted while it is being patched or analyzed.
- Fixed long warning and error lists making dialogs taller than the screen. They now show the first lines and point to the log for the rest.
- Fixed the G3M update prompt not appearing when the server answered after the start-up check, or when an update was published while G3M was open. The refresh button now checks for it too.
- Fixed folders made read-only by Windows blocking the restore of game files after the game closed, and then every following launch.
- Fixed an older copy of a mod replacing a newer one in the Library when two folders hold the same mod. The newest version is shown.
- Fixed patching sometimes failing right after a patch tool was stopped, because its temporary files were still in use.
- The GameBanana file list no longer repeats the file description after the file name.

## [3.4.3] - 2026-10-21

### Added

- Added the **FB-Addon** tag for FRICKBEARS3 content, which converted addons receive automatically. It and **CYOP/AFOM** can be chosen in Mod Editor and the web editor only while FRICKBEARS3 or Pizza Tower is selected.
- Mods Browser cards now show badges before the likes: **G3M** badge for safe mods confirmed to install without Manual installation, a work-in-progress badge, and a note badge (For some additional info). The new **G3M Verified** filter lists only confirmed **G3M Badge** mods.
- Mods with saved versions can now be exported and installed selectively. Exporting asks whether to include only the active version or also chosen saved versions, and installing a G3M mod that contains `mod_versions` lets you pick which versions to keep and which one is active. Only versions with a supported config are offered. Dragging a mod out of the Library shows the file you are dragging and exports it only when you drop it. **Mod Versions** in Library settings can skip the question by always choosing only the active version or all versions.

### Changed

- The **G3M Verified** list now records the game and the supported game version of each mod; the version appears in mod details.
- A download that does not match GameBanana's checksum is now kept with a warning, and you decide whether to install it.

### Fixed

- A G3M mod made for a game that is not set up in G3M no longer fails. You can install it manually as usual or add the game right away, with its ID and GameBanana game filled in from the mod. The mod is installed as soon as the game is added.
- Fixed GameBanana mods already in G3M format being sent to Manual installation. Unsupported tags are now converted to the closest supported tag, or to `other`.
- Fixed updates through Manual installation or conversions leaving a second copy of the mod in the Library.
- Fixed the filters bar border being cut off at the window edges when the filters do not fit; it now stays in place while the filters scroll.

## [3.4.2] - 2026-10-10

### Fixed

- Fixed game detection for games launched through Wine and other process wrappers. G3M now confirms process exit before starting session cleanup, and prevents concurrent instances while forwarding activation requests to the running instance.
- Fixed GameBanana imports from mod and WIP pages. Imports retain the selected file's version and available mod details, including its icon.
- Fixed DR Save Manager's collection prompt running outside the GUI thread and appearing for games other than DELTARUNE.

## [3.4.1] - 2026-10-04

### Changed

- **Manual installation improvements**

  - Configure files from downloaded archives or local folders in one window before saving. G3M fills in available GameBanana information, including the description and icon.
  - G3M checks `.xdelta` and `.g3mpatch` files against the selected game's installation and data folders, including subfolders, and fills in a destination after a successful check. Game files stay untouched during this check. Switching games repeats the check and preserves your choices for files with no confirmed match.
  - Select multiple files to set their actions and destinations together. **Browse** selects destination files or folders and fills in the appropriate folder reference automatically.
  - Expand folders to configure individual files, or choose an action for a whole folder. **Copy / Replace** copies a file or replaces the selected destination; **Extract** places a folder's or archive's contents into a destination folder or a supported writable archive.
  - **Hide configured files** leaves only files that still need a choice. G3M remembers this option between installations and restarts.
  - **Files and instructions** lets you read TXT, Markdown, HTML, and PDF files while configuring the mod, or open a file in your system's default application.
  - Choose an action for every file or folder before saving. **Skip** keeps it in the mod without installing it. **Save** checks your setup and adds the mod to the Library. Hover over a disabled save button to see why saving is unavailable.
  - If an xdelta or G3MPatch cannot be verified against the selected game files, **Save** offers a warning. You can save the mod anyway or cancel to change its configuration.
  - **Save and configure** adds the mod and opens Mod Editor for further customization.
- **Other improvements and bug fixes**

  - Added more space between adjacent action buttons, including **Download** and **Close** in mod details.
  - Manual installation is 25 pixels wider where screen space allows.
  - Open dialogs update their language, theme, font, and scale without restarting G3M. Updates preserve entered text, selections, and operation progress.

### Fixed

- **Other improvements and bug fixes**

  - Theme and plugin icons fit their containers without cropping or stretching out of proportion.
  - Long patching warnings scroll while **Continue**, **Cancel**, and **Open Report** remain visible. Modding Tools and manual installation also fit smaller screens.
  - Closing manual installation from **Continue setup** no longer reopens the setup prompt.
  - Fixed manual installation losing available GameBanana descriptions, icons, and other mod details. The selected download's version is also preserved.
  - Fixed folder names ending in an archive extension being treated as archives during mod installation.
  - Fixed URL installation failing when connecting the download worker.
  - Markdown links in INFO/README files use the selected theme's text color.

## [3.4.0] - 2026-10-01

### Added

- **System requirements update**

  - G3M 3.4.0 is now available as native x86_64 and ARM64 builds for Windows, Linux, and macOS. ARM64 builds for Windows and Linux are new in this release.
- **New mod format: mod_config.json 2.0.0**

  - `mod_config.json`, the file that tells G3M how to apply a mod, now uses the **2.0.0** format. Mod authors can combine patches, file replacements, and archive contents in one package.
  - **Action order and groups:** replace a file before patching it, or unpack files before changing them. Arrange actions in order and organize them into named groups.
  - **Replacement choices:** replace matching files, add only missing files, or replace a destination folder's contents. The same choices are available when unpacking archives.
  - **Files inside archives:** use files stored in supported archives and modify their contents without asking players to unpack them first. Changing an archive requires a format G3M can write.
  - **Reusable paths:** refer to the mod folder, game installation, game data folder, or player's home folder. Define custom names, called *placeholders*, for paths used throughout the mod.
  - **Mod requirements:** list required and incompatible mods and specify their order, including which mods belong in earlier or later steps.
  - **Required file versions:** specify the game or source file a patch needs. G3M reports a mismatch before applying it.
  - **Contributors and documentation:** credit multiple authors and include documents for players to read in G3M.
- **Game data folders**

  - *Settings > Game* now has a separate data-folder field for games that keep saves or other user files outside the installation folder. G3M detects common locations when possible.
  - Mods using the new format can place files in that folder using the player's configured location.
- **Required mods before launch**

  - When a mod declares a requirement, G3M can offer to activate it if installed or download it from GameBanana if missing.
  - When the selected mods need a different order, G3M shows a proposed arrangement. You can apply it, launch with the current order, or cancel.
  - Diagnostics also shows missing requirements and conflicts for the selected mods.
- **Launch modes**

  - The menu beside **Launch** now offers three choices: restore game files after closing the game, keep the applied changes, or apply mods without starting the game.
  - The selected mode is also used by shortcuts. Modes that keep changes leave the patched files in place until you restore them yourself.
- **Mod information**

  - The Library's mod summary shows the files a mod changes and lets you expand the full list.
  - The INFO/README viewer now has a **Show unlisted files** option for additional supported documents, including documents stored inside supported archives.
- **Modding Tools**

  - Convert mods in the new format between full DATA files, `.g3mpatch`, and `.xdelta`, including mods that combine file replacements and patches.
  - The **Diff** tab has a **Full report** option for more detailed comparisons.
- **Update Mods**

  - A new **Update Mods** button in the Library checks GameBanana-linked mods in the selected profile.
  - Install several updates together, saving the previous versions by default. You can also choose direct replacement.
  - In *Settings > Library*, automatic updates can be enabled for the selected game, the current profile, or all profiles. The Update Mods button can also be hidden.
- **Catalog**

  - Browse themes with icons, descriptions, and theme tags. Install, apply, or remove them directly from the Catalog; installed themes also remain available in *Appearance*.

### Changed

- **System requirements update**

  - G3M 3.4.0 uses a newer PyQt version, so the minimum supported systems are now:

    - Windows 10 version 1809 or newer
    - Linux with glibc 2.34 or newer (previously 2.28)
    - macOS 13 or newer (previously macOS 11)
- **Mod Editor**

  - The redesigned editor lets you create mods in the new format without writing JSON by hand.
  - **Metadata** contains the name, version, authors, description, and other information shown to players.
  - **Files** lets you choose each action, its source and destination, and its replacement rule. Drag entries to change their order or organize them into groups.
  - **Placeholders** lets you define reusable paths. Renaming a placeholder updates the entries that use it.
  - **Compatibility** lets you specify required mods, incompatible mods, and their relative order.
  - **Help** explains these options and shows how the folder references resolve on your computer.
  - Missing or incomplete entries are highlighted before you save.
  - Manual Install now selects files first and opens the editor for the remaining setup, so downloaded archives and local folders use the same setup screens.
- **Mods Browser and media**

  - Search keeps results visible while loading more and offers **Retry** if a GameBanana request fails.
  - Mod details have an updated layout for descriptions, screenshots, INFO files, and actions.
  - Screenshot viewers have previous/next buttons, position dots, resizing, and options to open or copy an image.
- **Catalog**

  - The **Plugins** tab in Settings is now **Catalog**, with separate **Plugins** and **Themes** sections.
  - The themes previously bundled with G3M are now downloaded from the Catalog.
- **Plugin updates**

  - **DR Save Manager 1.2.2:** improved Save Editor colors and keyboard focus. When using the keep-changes launch mode, the original save collection returns after playing while mods stay applied.
  - **Custom Saves Folders 1.1.5:** selected mods can place files in the chosen save folder, and folder lists keep their order in settings dialogs.

### Fixed

- **Other improvements and bug fixes**

  - Fixed Game Versions using the wrong profile's mod files or missing its patching steps.
  - Fixed importing some mod packages with nested folders.
  - Failed report exports now show an error message.
  - Fixed display problems with missing images and long descriptions in Community feed cards.
  - Background music now stops when G3M exits unexpectedly instead of continuing to play.

## [3.3.4] - 2026-09-01

### Fixed

- **Improvements and Bug Fixes**

  - Fixed Bad CPU Error on macOS-arm64. G3MTool using separate xdelta for x64 and arm64 architectures for macOS now.
  - Fixed bug when G3M couldn't detect whether game is stopped on Linux Mint.
  - Fixed bug when G3M couldn't convert or merge Pet.Net mods.

## [3.3.3] - 2026-08-15

### Fixed

- **Improvements and Bug Fixes**

  - G3M recovers cleanly when a launch is cancelled, so you can start another launch right away.
  - G3MTool handles more compatible merge combinations and keeps script-only changes when creating a patch.
  - Modding Tools keeps shared scripts and same-named patch files separate during conversion.
  - Backup recovery, log cleanup, and image loading handle interrupted work more reliably.

## [3.3.2] - 2026-08-11

### Changed

- **Patching and Merging**

  - New `.g3mpatch` files omit unchanged code and unnecessary ordering data when it is safe, making many patches much smaller without losing index-aware changes.
  - Large merges now use lower-memory recovery when needed, preserve required audiogroup files, and keep ordinary merges on the faster pipeline.
  - Non-integrity compatibility checks now warn instead of stopping patch creation or application. Real patch and file errors still show their reason and let you choose how to continue.

### Fixed

- **Other Improvements and Bug Fixes**

  - Fixed CSX dependency handling, so normal relative `#load` imports and resource paths stay available inside the mod folder without being copied into the game installation.
  - DELTAMOD import and conversion now preserve valid relative patch paths more reliably and reject unsafe package paths.
  - Custom Saves Folders 1.1.4 fixes false “game files changed” warnings after a normal launch and keeps its backup when a restore must be retried.
  - Fixed *Windows > Support Packager* in packaged Windows builds, formatted update and error dialogs, and unnecessary Mod Browser background threads.

## [3.3.1] - 2026-08-05

### Added

- **Diagnostics and DATA Mods**

  - Launch Preflight now reports resource conflicts found during the simulated launch.
- **DELTAMOD and Mod Editor**

  - G3M now supports the updated DELTAMOD format.
  - The Mod Editor can mark Extra files and folders as dependencies. Scripts can use them inside the mod, and G3M excludes them from the game installation.
- **DR Save Manager 1.2.0**

  - DR Save Manager now supports save data from all five DELTARUNE chapters.
  - Added undo and redo, change summaries, manual flag editing, and updated simple-mode fields.
- **Support Packager**

  - Added *Windows > Support Packager* for creating a local diagnostic archive with logs, settings, installed mods, system details, and file structures.
  - Package contents can be selected before saving. User and computer names, along with recognized secret values, are removed automatically.

### Fixed

- **Launch and Restoration Fixes**

  - Fixed cases where a mod remained in the game after switching profiles or launching with no mods. G3M also recovers interrupted sessions before the next launch.
  - G3M leaves game files untouched if the player or another program changes them after applying a mod.
- **Diagnostics and DATA Mods**

  - G3M now copies full `data.win` replacements directly. This reduces loading times and fixes failures with translations, downpatches, and other full DATA mods.

## [3.3.0] - 2026-07-25

### Added

- **Getting Started Guide**

  - An interactive first-run tour now opens the relevant screens and highlights the actual controls while explaining game setup, mod installation, profiles, Priority & Steps, diagnostics, Modding Tools, downloads, shortcuts, safe launch restoration, and common errors.
  - The tour can be started again from *Help*.
- **Mod Priority & Steps**

  - Mod priority is no longer limited to one big merge. You can now split mods into steps: every step uses the result of the previous one as its base.
  - This makes it possible to launch addons that require another mod, apply a version patch before an incompatible mod, or build longer mod chains while still merging compatible mods inside the same step.
- **Launch Preflight Diagnostics**

  - Diagnostics can now perform the same patching process as a real launch without starting the game or touching the original installation.
  - The resulting report shows the planned steps, changed files and resources, winning conflicts, patch details, hashes, warnings, and errors for DATA files, `.g3mpatch`, `.xdelta`, `.csx`, and Extra files.
  - You can inspect reports in G3M or export them as JSON or HTML for troubleshooting and bug reports.
- **Custom G3M Data Location**

  - The G3M data folder can now be moved from *Settings > App > Advanced*.
  - You can move the existing profiles, mods, plugins, themes, and other data into the selected folder, or start there as if G3M was launched for the first time.
  - The default location has not changed, so existing installations and shortcuts continue to work normally.
- **Community**

  - Community now shows GameBanana feeds for recent and featured submissions.
  - You can browse New or Featured submissions for one supported game or all configured games together, including custom games with a GameBanana ID or link.
- **Other Improvements and Bug Fixes**

  - The new TOML-based DELTAMOD package format is now supported during import and conversion.

### Changed

- **Other Improvements and Bug Fixes**

  - Game launch and exit detection was improved for direct launches, Steam, Wine, PortProton, and macOS. The G3M window now returns much sooner after the game closes, before file restoration finishes.
  - Mod deletion, immediate reimport, Mod Versions updates, download retries, archive cancellation, localization refresh, patch ordering, and error reporting were improved.

### Fixed

- **Other Improvements and Bug Fixes**

  - A lot of crashes, stale interface states, silent patching failures, and problems involving DATA files, Extra files, worker shutdown, or backup restoration were fixed.

### Removed

- **Analytics Removed**

  - Analytics and the related background requests were removed from G3M.

## [3.2.1] - 2026-06-25

### Fixed

- **Lot of stupid bugs fix, if you have 3.2.0, delete it and install 3.2.1. Really sorry for those bugs, hope you'll enjoy chapter 5 and new mods normally now!**

## [3.2.0] - 2026-06-22

### Added

- **FRICKBEARS3 Addons Support**

  - Mods that are meant to go into the `addons/` folder are now installed there automatically, without needing Manual Install.
  - If you are creating a mod, you can now point an Extra file to `addons/` or `addons.zip`, and its contents will go to the correct `addons/` folder instead of the main game folder.
- **DELTARUNE Chapter 5 Support**

  - DELTARUNE TOMORROW!
- **Mod Diagnostics (BETA)**

  - There is now a new **Diagnostics** button next to **Add Mod**. It opens a dialog where you can inspect mods, their state, their contents, the exact changes they will make before launch, detect conflict points in advance, compare them, preview relevant files, and more. This feature is still in BETA, so any ideas and feedback are welcome.
- **Discord Rich Presence**

  - Congratulations, now everyone on Discord can envy you, the happy owner of G3M, while you patch games, download mods, customize G3M, and so on in maximum comfort. You can disable it in *Settings > Appearance > Advanced > Disable Discord Rich Presence*.
- **Batch Operations**

  - Modding Tools now support batch conversion, patching, merging, and more. This should save you a lot of time when doing repetitive work, especially because batch operations use heavier caching, so identical mods are not processed again, which can reduce the time needed for large mod sets many times over.
- **Other Improvements and Bug Fixes**

  - HTML file and markup support were improved, and `img src` tags are now supported too, both local and remote.

### Changed

- **Other Improvements and Bug Fixes**

  - During Modding Tools operations, just like during a normal launch, problems now produce proper informative warnings and errors, with the option to skip them or stop the process. You can also now check a box to hide specific warnings in the future and restore them later in *Settings > Game > Manage warnings*.

### Fixed

- **Other Improvements and Bug Fixes**

  - G3M now properly detects when you are launching a native Linux binary and when you are launching an `.exe`, which means it no longer tries to use Wine or PortProton all the time, only when needed.
  - Plugins were improved a bit, performance was improved, and a lot of work was done to catch different situations where the launcher could silently crash during certain actions or combinations of actions. The number of such cases was reduced heavily, and they are now logged properly.

## [3.1.2] - 2026-06-05

### Fixed

- Just small bugfixes with flickereing, crashes etc.

## [3.1.1] - 2026-06-02

### Fixed

- Fixed few bugs with analytics
- Fixed Custom Save Folder plugin bugs (e.g. border radius bugs and etc.)

## [3.1.0] - 2026-06-01

### Added

- **FRICKBEARS3 support**

  - G3M now fully supports **FRICKBEARS3**.
  - Game path setup, launch detection, full install, mod usage, patching, tabs, and game-specific settings now work for FRICKBEARS3 like they do for the other supported games.
- **Japanese and Korean localization**

  - Japanese and Korean were added as bundled languages.
- **INFO files**

  - Mods can now include **INFO files** for readmes, instructions, descriptions, licenses, and other important bundled information.
  - The mod editor now lets you configure INFO file order and visibility.
  - Players can open those files directly from G3M instead of searching through the mod folder manually.
  - Supported formats: `.md`, `.markdown`, `.txt`, `.html`, `.htm`, `.pdf`.
- **Windows menu and Log Viewer**

  - A new **Windows** category was added to the top bar next to Help.
  - A new **Log Viewer** was added there, so logs can be viewed directly inside the app.
- **G3MTool cache**

  - G3M now integrates with the G3MTool cache.
  - This should speed up repeated patching, merging, and other G3MTool-based operations.
  - The cache can be cleared from `Settings > Game > Patching / Merging`.
- **Plugin API 1.1.0**

  - New hooks were added for shortcuts, patching, restore steps, main views, and settings views.
  - Plugins can now integrate more deeply with mod launch flows, shortcut flows, and the G3M interface.
- **Mods Browser improvements**

  - WIP mods now have their own label, making them easier to distinguish from regular releases.

### Changed

- **Japanese and Korean localization**

  - The Simplified Chinese font was also updated, so the interface should look cleaner and more consistent on different systems.
- **Patching and merge warnings**

  - Patching and merge warnings were reworked.
  - Instead of one broad skip option, warnings can now be managed more precisely.
  - You can enable, disable, and hide specific warning types without turning off every important safety message.
- **Plugin API 1.1.0**

  - Plugin API was updated to `1.1.0`.
- **Custom Saves Folders 1.1.0**

  - Custom Saves Folders was updated to `1.1.0` and heavily reworked.
  - The plugin now supports per-mod rules, profiles, more flexible save folder bindings, a better interface, and migration from older settings.
  - Thanks to @jevil_deltarune1 for the ideas. Without him, this plugin would not exist in the first place.
- **DR Save Manager 1.1.0**

  - DR Save Manager was updated to `1.1.0`.
  - It now supports the new Plugin API, shortcut integration, improved shortcut-flow behavior, and updated translations.
- **Settings improvements**

  - Settings were reworked in several places.
  - In `Settings > Game`, path selection is no longer just a row of buttons. Paths are now shown in proper fields, making them easier to review and change.
  - Plugin Details now opens a compact details dialog first instead of immediately opening the plugin homepage.
- **Mods Browser improvements**

  - Mods Browser scrolling should now feel noticeably smoother.
  - Card refreshing and list behavior were cleaned up.
- **Modding Tools and archive handling**

  - Deltamod and G3M archive handling was improved across import, Downloads auto-use, one-click install, and mod versions.
  - Pizza Oven, CYOP/AFOM, extra files, and modpack archive flows were cleaned up so the same mod behaves more consistently across different parts of the app.
- **Small quality-of-life and bug fixes**

  - Improved extra file preservation during import, export, and modpack workflows.
  - Game folder selection is now stricter and clearer: G3M checks that the selected folder contains a supported executable.
  - Patching errors now more often show the real G3MTool/xdelta reason instead of a vague `unknown failure`.
  - Merge conflict handling and conflict report saving were improved.
  - App shutdown, temporary cleanup, and background task completion were made more reliable.
  - Dependencies were updated and test coverage was expanded across patching, shortcuts, plugins, settings, dialogs, startup, and UI.

### Fixed

- **Settings improvements**

  - In `Settings > Plugins`, several bugs were fixed.
- **Small quality-of-life and bug fixes**

  - Fixed cases where DATA files could fail to copy when selected as extra files.
  - Fixed cross-game file leakage while creating modpacks.
  - Fixed a game path picker issue that could break the file dialog in tests and on some systems.
  - Startup recovery was improved for cases where the main window stayed hidden after the splash screen.
  - Fixed cases where a second app instance could show an unnecessary duplicate-instance error during protocol link handoff.

### Removed

- **Small quality-of-life and bug fixes**

  - Removed the Report Issue button from the About dialog because it was no longer needed.

## [3.0.3] - 2026-04-06

### Added

- Added the ability to convert your mods into data.win or game.ios format (You can perform the conversion once and in the future applying the desired mod will be instant, however the mod will take up as much space as the original game plus the patch)

### Fixed

- Fixed a bunch of bugs related to the library, mod editor, and tests

## [3.0.2] - 2026-04-05

### Added

- Added a new built-in theme SUGARYG3M (Thanks to @Super Bear5 65 real)
- New plugin for custom save folders (Requested by Jevil)

### Changed

- Significantly sped up the patching and merging process.
- If you enable the DELTAG3M theme, something interesting will happen to the name of one of the tabs

### Fixed

- Fixed both Chinese translations (Huge thanks to @chesscloudy)
- Fixed an auto-update error related to incorrect checksums (For those who have 3.0.0 or 3.0.1 and encounter this error, you will need to manually update to 3.0.2)
- Fixed a bunch of bugs related to G3MTool and G3MPATCH

## [3.0.1] - 2026-04-02

### Added

- **Modding Tools improvements**

  - **Modding Tools** now work with more source formats.
  - **CSX scripts** can now be used in patch/conversion workflows as supported sources.
- **Small quality-of-life and stability fixes**

  - There is now an option to **stop background music when G3M is unfocused or minimized**. It doesn't pause it tho due to lot of Python limitations(

### Changed

- **Manual Install and DELTARUNE file placement improvements**

  - Manual installation handles **extra files for DELTARUNE** more cleanly now.
  - You can now bind extra files to a specific chapter more explicitly instead of everything awkwardly falling into the wrong place.
  - Chapter-prefixed paths such as `chapter_1/` and `chapter1_windows/` are now recognized properly during setup.
  - Additional patch target paths are also chosen more accurately for the chapter they are meant to affect.
- **Modding Tools improvements**

  - Suggested output names in patching and merge tools are now much clearer, so it is easier to see what file will be created before you run the action.

### Fixed

- **Modding Tools improvements**

  - `zip`-packed **G3M patches** are now recognized properly where patch files are expected.
- **Small quality-of-life and stability fixes**

  - Fixed huge bugs with mod creating and editing (Really sorry about that)
  - A few edge cases around search/background tasks and launch state refresh were also cleaned up, which should make the app feel a bit more stable overall.

## [3.0.0] - 2026-03-30

### Added

- **DELTAHUB is now G3M (GameMaker Mod Manager)**

  - `g3m://` one-click install links are now supported as the main format.
- **Profiles system**

  - G3M now supports full **profiles** for your library.
  - Each profile keeps its own active mods and launch settings, so you can separate different playstyles, setups, or test environments.
  - Profiles can be created, duplicated, renamed, deleted, reordered, exported, and imported.
  - Switching between profiles is now part of the normal library workflow instead of something you have to manage manually.
- **Game Manager and Custom Games**

  - G3M now includes a proper **Game Manager**.
  - Built-in games can be shown or hidden, and the visible game order can be changed.
  - You can add your own **custom games/fangames** directly inside the app.
  - Custom games can define their executable, target DATA file, optional Steam identifier, and optional GameBanana identifier.
  - This means custom games can become real first-class entries in the launcher instead of awkward manual workarounds.
  - Custom games can also be edited or removed later.
  - When removing a custom game, G3M can also clean up related profile references and saved game versions tied to it.
- **PizzaOven and CYOP/AFOM mods support**

  - G3M now also supports **CYOP/AFOM-style Pizza Tower mods**, but this support works differently from PizzaOven conversion.
  - CYOP/AFOM archives are recognized from their own folder layout and level `.ini` data.
  - When such an archive is imported, G3M converts it into a Pizza Tower mod that keeps the required `towers` content in the right structure.
  - During use and launch, that `towers` content is then copied to `AppData/Roaming/PizzaTower_GM2/towers/`.
  - A dedicated **CYOP/AFOM** tag/filter was also added, so these mods are easier to identify in the browser and library.
  - You can also create **CYOP/AFOM** yourself! You can add extra file (Folder or Archive) with `towers` in name and if it's Pizza Tower mod, everything from this folder will be copied to `AppData/Roaming/PizzaTower_GM2/towers/`.
- **Built-in Mod Editor**

  - You can now create and edit local mods without installing any extra plugin first.
- **Mod Versions**

  - Mods can now keep their own **saved versions**.
  - You can save the current state of a mod as a version snapshot before making changes.
  - You can switch a mod back to any saved version at any time.
  - Old versions can be deleted when you no longer need them.
  - A version can be imported from a file instead of rebuilding it by hand.
  - If you import a mod that already exists in your library, G3M now keeps it as a **new version of that mod** instead of simply colliding with the existing copy.
  - For mods linked to GameBanana, versions can also be downloaded directly from GameBanana into the version manager.
- **Built-in Modding Tools**

  - A new **Modding Tools** window brings patch-related tools together in one place.
  - You can create patches, apply patches, merge multiple patches, inspect patch information, and compare two files with a visual diff report.
  - Diff reports can be exported, which is useful when you need to study exactly what changed.
  - DATA patch conversion is now built in as a proper workflow, so existing patch-based mods can be converted into other usable mod versions more easily.
  - This makes patch work much less dependent on separate external tools and much easier to keep inside one app workflow.
- **Downloads Queue**

  - G3M now has a full **Downloads** window instead of treating every download like a one-off action.
  - Downloads from GameBanana, external links, one-click protocol links, and local imports can now go through one queue.
  - Each item shows clear status, including downloading, installing, ready to install, conflict, manual install required, installed, failed, and cancelled.
  - You can retry, cancel, reinstall, overwrite, continue setup, or delete individual download entries.
  - Downloaded files can be kept for later reuse instead of immediately disappearing.
  - New download settings let you stop automatic installation after download.
  - New download settings let you delete downloaded files after use.
  - New download settings let you keep local imports in Downloads history.
  - External one-click installs are now confirmed before download starts.
- **Game Versions and Restore Points**

  - You can now save full **game versions** as restore points for supported games.
  - A saved game version can be applied back to the game folder later, exported as an archive, or deleted when no longer needed.
  - Imported game version archives are also supported.
  - When creating a game version, you can save the current game state as-is or save a version tied to a selected profile setup.
  - There is also an option for a more complete restore that removes files not present in the saved version, which is useful when you want a cleaner rollback.
- **Catalog, New Plugin Management and Plugin API**

  - Plugins are no longer just a local list. G3M now has an **online catalog** inside the app.
  - Plugins can be filtered more clearly, including an installed-only view and tag-based filtering.
  - Plugin cards now show clearer status, including enabled, incompatible, and local-only states.
  - Each plugin now has a more complete details view with version, author, status, homepage, update action, settings access, and delete action.
  - Local plugins are now clearly marked when they exist only on your machine and are not part of the online catalog.
  - Now it's more easier to make plugins to G3M, check Wiki for more info.
- **Blocklist Manager**

  - G3M now includes a dedicated **Blocklist Manager** for the Mods Browser.
  - You can hide specific mods from search results instead of having to ignore them manually every time.
  - Blocking can be done by **ID**, **name**, or **category**, depending on how specific you want the filter to be.
  - The blocklist can be set for one game only or used globally across the browser.
  - This is especially useful if you want to hide joke mods, NSFW content, low-quality uploads, duplicate pages, or categories you simply never use.
- **Themes, Settings, and Interface Options**

  - Built-in themes are now included directly with the app.
  - More appearance controls were added or expanded, including UI scale, border radius, custom hover/select colors, and theme-related media options.
  - There is now a dedicated option to keep the app window visible while the game is running.
- **New Menu bar at the top and Help tab**

  - G3M now uses a new **top menu bar**, which makes important app-level actions easier to find.
  - A dedicated **Help** menu was added instead of scattering these actions around the interface.
  - From the Help menu, users can quickly open the built-in **Changelog** window and the **About** window.
  - The built-in changelog viewer makes it easier to check what changed without leaving the app.
  - The About window gives quick access to releases, wiki, issues, and the G3M data folder.
- **Compatibility, Launch, and Quality-of-Life Improvements**

  - Archive support was expanded further, including broader support for `.tar`, `.tar.bz2`, `.tar.xz`, `.tgz`, `.tbz2`, and `.txz` packages.

### Changed

- **DELTAHUB is now G3M (GameMaker Mod Manager)**

  - DELTAHUB is now **G3M**.
  - The application name, branding, icons, links, and one-click install format were updated for the new name.
  - Older `deltahub://` links are still recognized, and the app can move your old DELTAHUB data into the new G3M folder on first launch.
- **PizzaOven and CYOP/AFOM mods support**

  - PizzaOven support was expanded into a much more exact workflow instead of treating every PizzaOven package like the same type of mod.
  - G3M now inspects a PizzaOven archive first and checks what kind of PizzaOven mod it actually is.
  - For PO mods, G3M makes a temporary copy of your Pizza Tower files, applies the PizzaOven mod there, compares the changed result against the original game, and then rebuilds that result as a normal G3M mod.
  - Because of this, the final converted mod is based on the real in-game file changes produced by the PizzaOven mod, not just on blindly copying files into a new archive.
  - If the PizzaOven mod changes `data.win`, G3M can keep that result as a proper patch or as a full file when needed.
  - If the PizzaOven mod changes other files, those changes are also collected and saved into the final G3M mod as normal extra files.
  - After conversion, the result is much easier to manage inside G3M as a regular Pizza Tower mod.
  - Mods whose authors explicitly disabled PizzaOven one-click integration are not force-converted by this workflow.
  - **GMLoader mods are detected separately and are not supported**
- **Built-in Mod Editor**

  - Extra files, folders, and archives are handled more cleanly, which makes it easier to build larger mods without awkward setup.
  - Exporting a local mod is now part of the same workflow, so creating, editing, and sharing a mod feels like one system instead of separate tools.
- **DR Save Manager Catalog Release**

  - **DR Save Manager** existed before, but it is now available through the plugin catalog as a proper downloadable plugin.
  - This makes it easier for players to find, install, update, and manage it like other optional features.
  - The plugin now comes as a more complete catalog release with its own translated interface.
  - Save collection handling remains a core part of the plugin, including choosing which collection to use for a session, renaming collections, deleting them, and importing or exporting saves.
  - The save editor is now split into **Simple mode** and **Advanced mode**.
  - **Simple mode** is designed more like a classic player-friendly editor in the style of Spamton/Tenna save editors, with cleaner grouped categories and easier-to-understand values.
  - **Advanced mode** remains available for users who want direct access to a much wider range of save values and flags.
- **Mods Browser and Library Improvements**

  - Mod cards and mod details were heavily upgraded.
  - The details view is now richer and easier to browse, with better presentation for screenshots, descriptions, readmes, and metadata.
  - You can now open screenshot images in the browser, copy images, or copy image URLs more easily.
  - Readmes have their own dedicated view, so longer mod instructions are easier to read.
  - Search and library pages now support more polished placeholders, cleaner empty states, and a more consistent layout.
  - Search filters and library presentation were reorganized to make large mod lists easier to manage.
  - If needed, the **Mods Browser** tab or the **Library** tab can now be hidden from settings.
- **Manual Install, Import, and Conversion Improvements**

  - Manual installation was expanded again and is now easier to continue from the Downloads system when a mod cannot be installed automatically.
  - DATA files and extra files are assigned through a clearer setup flow.
  - Additional Xdelta patches for other game files can now be configured more explicitly, including the target path inside the game folder.
  - Deltamod import and conversion support was also strengthened, especially when archives are packed in unusual ways or when a mod with the same ID already exists.
- **GameBanana Improvements**

  - GameBanana integration was expanded across the app.
  - Mod details, file picking, downloads, and version handling now work together much more cleanly.
  - File selection gives clearer information when a GameBanana post has multiple possible downloads.
  - GameBanana-linked mods can work with the new version system, which is useful when a mod has multiple downloadable builds.
  - Better error handling was added for rate limits and failed requests, so the app behaves more predictably when GameBanana is slow or temporarily restricted.
- **Themes, Settings, and Interface Options**

  - Settings were reorganized into clearer sections such as General, Game, Appearance, Library, Mods Browser, and Plugins.
  - Theme management was improved with a clearer summary of what your current theme actually changes.
  - Theme import, export, apply, save, and delete actions were polished into a cleaner workflow.
  - Anonymous analytics is now opt-in and clearly presented as optional help for improving the project.
- **Compatibility, Launch, and Quality-of-Life Improvements**

  - Launch flow is now clearer when using Steam together with mods, especially in cases where Steam may start the game from a different folder than the one configured in the app.
  - This is particularly helpful for Steam Deck and other setups where the real launch path may differ from the obvious one.
  - Shortcut creation was improved and now presents a clearer summary of what the shortcut will launch.
  - Better warnings were added for patch/file mismatches, missing original files, and partial patching situations, so players get more understandable prompts instead of silent failures.

### Fixed

- **Compatibility, Launch, and Quality-of-Life Improvements**

  - `.rar` handling is more reliable thanks to bundled extraction support.

### Removed

- **Built-in Mod Editor**

  - The separate **Mod Editor plugin** was removed. Its functionality is now built directly into the main app.
- **Built-in Modding Tools**

  - The separate **Xdelta Patcher plugin** was removed. Its functionality is now built directly into the main app.
- **Themes, Settings, and Interface Options**

  - The old animated splash screen is no longer used. Because of that, the old **Disable splash** setting was removed. In its place, there is now a **Disable startup sound** option for users who want a quieter startup without changing the rest of the interface.

## [2.4.7] - 2026-01-16

### Added

- **Major Mod Merge Improvements**

  - Full support for creating NEW resources that don't exist in the base game. Previously, mods could only modify existing assets. Now mods can add completely new Sounds, Fonts, Paths, AudioGroups, Timelines, Extensions, Shaders, and Rooms.
- **Custom Logo Support**

  - You can now set a custom logo for DELTAHUB! Find the new option in the customization settings.
- Also, you can scroll chat horizontally (ye).

### Changed

- **Archive Extraction Fixes**

  - Improved .rar archive extraction reliability.

### Fixed

- **Major Mod Merge Improvements**

  - Fixed critical bug with font registration that caused game crashes when mods added new fonts.
  - Fixed import order: all resource types (fonts, sounds, rooms, etc.) are now imported BEFORE GML code, ensuring the compiler correctly recognizes new resources.
- **Archive Extraction Fixes**

  - Fixed .7z archive extraction that was failing due to incorrect argument handling.
- **Manual Installation Improvements**

  - Fixed bug that prevented manual mod installation when there is no DATA file but Extra files are present.

## [2.4.6] - 2026-01-11

### Added

- **Additional xdelta patches for Manual installation**

  - If mod have more than 1 .xdelta patch, then you can now write path to file that you want patch with it.

### Changed

- **Optimization and Fixes**

  - Optimized assets exporting, increasing merging speed.

### Fixed

- **Optimization and Fixes**

  - Fixed bugs with manual installation and etc.
  - Fixed bug with mod list flickering.
  - Fixed crash when deleting mods or creating modpacks under certain circumstances.

## [2.4.5] - 2026-01-07

### Added

- **Manual Install Functionality**

  - DELTAHUB now supports downloading ANY mod, even if it's not in compatible format. New manual install feature will allow you to configure mod files so now you don't have to use deltapatcher all time or create mods in Mod Editor.
- **Hide Mods without Files Feature**

  - You can now enable this feature to hide every mod that you can't download (Because there is no download files), for example Wip mods.

### Changed

- **Custom exe Rework**

  - Custom executable checkbox was removed and now there is unique button for each game, so you can choose any executable you want without problem! Also if you had problems with game folder validation, just use Custom exe feature, choose .exe in your game folder and there will be no more problems with it!

## [2.4.4] - 2026-01-06

### Added

- **Sugary Spire Support**

  - DELTAHUB now supports the Pizza Tower fan game, Sugary Spire!

### Changed

- **Bug Fixes**

  - Some text has been slightly tweaked to make it easier to understand

### Fixed

- **Bug Fixes**

  - Fixed a bug with local mod icons render in the library

## [2.4.3] - 2026-01-05

### Fixed

- **Small update with bugfixes**

  - Fixed search bug, autoupdating bug and splash screen stuck bug.

## [2.4.2] - 2026-01-01

### Added

- **Small update with bugfixes**

  - Added support to Wip mods.

### Fixed

- **Small update with bugfixes**

  - Lot of minor bugfixes and one major bugfix with merging and pizzaoven.

## [2.4.1] - 2025-12-21

### Added

- **New resource support and bug fixes**

  - DELTAHUB now supports merging Extensions, Audio Groups, Paths, and Timelines.

### Fixed

- **New resource support and bug fixes**

  - Bugs that caused crashes when deleting mods and importing mods have been fixed.

## [2.4.0] - 2025-12-13

### Added

- **Full Support for Pizza Tower and Pizza Oven**

  - DELTAHUB now supports Pizza Tower! No differences from other games in the program, browse mods, download and explore them right in DH, and play with mods as if nothing happened!
  - Also, since almost all mods for Pizza Tower are created for Pizza Oven, DELTAHUB also supports this format, so there should be no problems with it, but I want to note that unlike, for example, Deltamod, Pizza Oven uses a format without a config file, it simply iterates through files and determines where to place them itself. To avoid breaking the logic and not struggling with adaptation, I simply adapted this format, and now the application has 2 mod formats for Pizza Tower - pizzatower (standard for DELTAHUB, with a config file) and pizzaoven (uses Pizza Oven logic). Both fall under Pizza Tower and will work. If you discover any bugs, please report them through the new "Report a Bug" button.
- **"Report a Bug" Button Instead of "Help and Info"**

  - No more struggling with finding logs, trying to contact administration in a separate place, and so on. Now you simply click on the new "Report a Bug" button, fill out a maximally convenient form, and after sending, your report will be sent directly to me and will be fixed even faster!
- **Complete Merge System Rework and Fast Merge Function**

  - Also, to speed up the merge process, a fast merge function has been added, which allows the process to handle mods not one by one, but simultaneously, saving a lot of time, especially when selecting multiple mods.
- **Huge Number of Bugfixes and Optimizations**

  - You can now create modpacks in xdelta format, instead of data.win/ios

### Changed

- **Complete Merge System Rework and Fast Merge Function**

  - Before this update, it turns out the merge system had so many bugs and logical problems that the number of successful merges was less than 1% (and besides code and sprites, other resources weren't even being merged)! However, 3 weeks of fixes and reworks have paid off. Now the merge system COMPLETELY and perfectly merges all selected mods without any problems! You won't even notice any difference. This applies to fonts, sounds, rooms, and so on. Of course, if several mods modify the same resource, then depending on priority, only one will make it into the game for now, but this is much better than before! Also, smart code merging will be released soon, which still needs some refinement, but thanks to it, the number of successful merges will increase even more!
- **Huge Number of Bugfixes and Optimizations**

  - When you were browsing mods, you might have noticed that some mods move to previous pages. This was due to auto-sorting, which automatically sorted mods so they were in the right places. Now auto-sorting is disabled by default, you can enable it by clicking the checkbox to the right of the field for entering the maximum number of mods per page.
  - Now the buttons for specifying the path to the game folder are located in the library, not in settings.
  - Many more small and even larger optimizations have been made for the interface, process handling, and game, bugfixes, and so on, so in this update, the application should feel much more pleasant.

### Fixed

- **Huge Number of Bugfixes and Optimizations**

  - Many bugs have been fixed, and YOU reported many of them to me! For which I am very grateful!
  - The most annoying bug has been fixed, when at program startup, during mod loading, there was some strange flickering or rapid appearance of small windows. Now the problem is resolved.
  - Fixed the issue where when importing mods created on the DELTAHUB-MCE website, you would get an "Invalid mod format" error.

### Removed

- **"Report a Bug" Button Instead of "Help and Info"**

  - The "Help and Info" button was removed as unnecessary.

## [2.3.4] - 2025-11-27

### Fixed

- **Mod search page optimization and bug fixes**

  - Fixed bugs with freezes when broken mods are present, cleaned up code from unnecessary clutter, and fixed many instances where the background flickered. Also fixed some artifacts and sped up mod loading.

### Removed

- **Mod search page optimization and bug fixes**

  - Now you can only select one game on the mod search page, and mods are loaded for it, not for all games at once, which will noticeably speed up their loading and optimize many aspects. You can no longer select all mods at once, but it's not needed anyway.

## [2.3.3] - 2025-11-25

### Changed

- **Improved optimization and fixed some bugs**

  - Improved launcher optimization, fixed some bugs.

## [2.3.2] - 2025-11-19

### Fixed

- **Bugfixes and icons relative paths**

  - Fixed some bugs and also, now you can either in mod_config.json write in icon relative path like modfolder/icon.png and DELTAHUB will use icon from this path.

## [2.3.1] - 2025-11-17

### Added

- **GameBanana File Selection Dialog**

  - When installing a mod from GameBanana that has multiple compatible files, a new dialog will now appear allowing you to choose which file to install. You'll be able to see detailed information about each file, including version, size, format, security status, and description, helping you make the best choice for your needs.

### Changed

- **Improved deltahub:// URL Support**

  - The deltahub:// protocol handler has been significantly improved. Now it automatically detects the content type (mod, plugin, or theme) and installs it accordingly. You can now install mods, plugins, and themes directly via deltahub:// links without worrying about what type of content it is (Just make sure to follow the rules described in the Wiki).
- **Better GameBanana Installation**

  - Improved compatibility checking for GameBanana mods; you'll immediately see if a mod is compatible or not, even before clicking the install button.
  - Better progress tracking during GameBanana mod installation, with real-time updates in the search interface.
- **Fixes and Improvements**

  - Improved search page loading logic for GameBanana mods, making pagination and mod discovery more efficient.
  - Better handling of mod installation states and button updates throughout the interface.

## [2.3.0] - 2025-11-16

### Added

- **Full Support for All Resource Types**

  - When merging mods, in addition to code and textures, fonts, rooms, shaders, sounds, and tilesets are now also merged.
- **Merge Conflict Warnings**

  - When merging multiple mods, if conflicts are detected between them (when different mods modify the same resources), a special dialog will now be shown with information about the conflicts. You'll be able to see which mods conflict with each other, and optionally open detailed logs for a more detailed study of the problem.

### Changed

- **Fixes and Improvements**

  - Improved cleanup of temporary files after mod merging, which should slightly speed up the launcher and free up more disk space.

### Fixed

- **Fixes and Improvements**

  - Fixed an issue with pagination on the mod search page; page navigation now works correctly.

## [2.2.0] - 2025-11-11

### Added

- **Undertale Yellow Support**

  - Rejoice, Yellow fans! You can now launch Undertale Yellow in DELTAHUB, download mods for it, and if you haven't installed it before, you can use the full installation function to download it immediately (just like for DELTARUNEdemo). After installation, all paths will be automatically set, and you'll only need to launch the game.
- **Plugin System + Migration of Save Manager, Mod Editor, and XDELTA Patcher to Plugin Format**

  - For those who wanted to extend DELTAHUB's functionality, a convenient plugin system has been added, along with a Plugins page where you can configure plugins, enable/disable them, download and import them (even via URL). All details about this system are in the [G3MWiki](https://g3m.gitbook.io/).
  - Also, the built-in functions of Mod Management, XDELTA Patcher, and Save Manager are now separate plugins. The migration was made because not everyone needed these functions, and for some they were just clutter on the screen. Now you can choose and download what you need yourself.
- **Built-in Chat**

  - Instead of the button to go to the save manager at the bottom right, there's now a Chat button. The chat is completely anonymous, and you can switch between 5 different channels for your languages. In the future, this function might also become a plugin, and instead there will be a button that you can configure to do anything (for example, the same Chat, some tab, game launch, or a plugin).
- **PortProton Support**

  - Now, if you're using Linux, you can enable an option to use PortProton instead of Wine.
- **Spanish Language Support**

  - Spanish language has been added to DELTAHUB! A huge thank you to the Spanish community for their support.
- **Bug Fixes, Optimization, and Other Minor Changes**

  - In settings, you can now open the DELTAHUB folder with a single button, where mods, settings, plugins, and localization files are stored.

### Changed

- **Complete Library Rework + Multi-Mod System**

  - The library no longer has slots, now you simply click on a mod and use it. Thanks to the multi-mod system, you can select multiple mods at once. This works through step-by-step merging of mod files, but be warned: some mods may override each other. To avoid this, when selecting 2+ mods, you can configure priority for mods. Those with higher priority will be merged last, meaning if several mods affect the same point, the final change will come from the mod with the highest priority.
  - Also, to avoid waiting a long time for mod merging, I recommend creating a modpack after selecting your mods. When launching a modpack, the game will start instantly with the selected mods and priority set during modpack creation. You can now also import (even via URL) or export mods (in both DELTAHUB and DELTAMOD formats).
- **Search Page Rework + GameBanana Mod Support**

  - Now on the mod search page, you can also install mods directly from GameBanana (and from other sources in the future). While you'll see all mods, if a mod wasn't created for the DELTAHUB format or at least DELTAMOD format, it won't be possible to install it automatically (though you can still view all the necessary information about it). You'll need to contact the author and ask them to add DELTAHUB support.
  - You can now also choose the number of mods per page. The more you specify, the wider the search will be, but the load will also be higher.
- **Bug Fixes, Optimization, and Other Minor Changes**

  - Everything that could be optimized has been maximally optimized, caching and asynchrony have been added everywhere possible. Using the program should now be much easier and more pleasant.

### Fixed

- **Bug Fixes, Optimization, and Other Minor Changes**

  - This update can rightfully be called the biggest bug-fixing update. You may never know this, but during the development of this update, more than 47 bugs were fixed, from minor to truly major ones (for which a separate patch could have been released). Huge work was done, and I hope my efforts won't disappoint you!

## [2.1.2/3] - 2025-10-13

### Added

- **Library Filters!**

  - Now you can filter mods not only on the main page but also in the library! In addition to the main tags, you can now also sort mods based on whether they are local or not.
- **Save Collection Selection and Management**

  - If you've created at least one save collection, you can now choose exactly which collection to play with when launching the game. After you finish playing, all your saved actions will be automatically saved back into the collection you selected.

### Fixed

- **Linux Launch Fix**

  - Now, if you are launching the game without Steam, the launcher will immediately attempt to start it using Wine. Please make sure you have it installed.

## [2.1.1] - 2025-10-03

### Added

- **Versioning for Lang files**
  - Language files now can have a version number. If you manually edit one of default lang files, you must also increase its version inside the file. Otherwise, the launcher will restore the original file to prevent issues. This does not affect custom/fan-made language files.

### Changed

- **GameBanana URL > External URL**
  - The "GameBanana URL" field has been replaced by "External URL," allowing links to any site (itch.io, ModDB, etc.). For better security, a new validation check blocks direct download links. The banana icon has also been removed.

## [2.1.0] - 2025-09-03

### Added

- **Complete Localization System Remake + Chinese Language Support**
  - Previously, you could only use the languages built into the launcher, and you had to restart the launcher to switch, plus there were a lot of bugs. However, the era of localization has now arrived! From now on, languages are stored in the `lang` folder, next to the `settings` and `mods` folders. In addition to the official languages (A huge thank you to the Chinese community for their support), you can now add your own fan translations or even make FUNNY translations (WHAT?!). What's more, you can now choose the font for the launcher yourself by simply editing the lang file. In the `font` field, specify the name of the font file, which must be in the same folder as the language file! All other details are in the [G3M documentation](https://g3m.gitbook.io/).
- **Deltamod Compatibility + .LZMA and .TAR.GZ Support**
  - In addition to supporting two new archive formats, you can now literally drop a mod created for the Deltamod format into the `mods` folder (regardless of whether it's an archive or a folder) and DELTAHUB will automatically convert it to the local mod format for DH! Downloading via links (`deltahub://`) is also fully supported, so mod developers won't have to worry either. More details in the [G3M documentation](https://g3m.gitbook.io/).
- **Theme Manager**
  - You can now **import and export** your launcher's appearance settings! A new button has appeared in the customization settings that allows you to save your colors, background image, music, and sounds into a single `.dhtheme` file and share it with friends.
- **Beta Updates**
  - An option has been added to the settings to receive **experimental beta versions** of the launcher. Turn it on if you want to be the first to try new features!
- **Full Screen Mode**
  - For full immersion, a checkbox has been added to the settings to launch the application in **full screen mode**.
- **Against Piracy!**
  - Now, when you try to disable Xdelta mode when creating or editing a mod, or when installing a mod that uses file replacement, you will receive a warning. You can only continue to use or create such a mod if you agree to the terms and take full responsibility.

### Changed

- The code has been greatly cleaned up, and the launcher's performance has been slightly accelerated (if anyone cares).

### Fixed

- **_icon for Local Mods**
  - The issue with icon display for local mods has been fixed. Also, for a local mod to have an icon, an `_icon` file (`.png`, `.jpg`, etc.) must be in the mod's folder, next to `config.json`.
- **Offline Interface**
  - Now you can create local mods even without an internet connection (this should have been the case before, but there was a small bug).

## [2.0.0 Alpha] - 2025-08-16

### Added

- **Complete mod management**
  - Now you can create your own mods and publish them. You can update them yourself, customize them, and have full control over them.
  - Now, if you need to update a file, you can update just one of the mod's components, and users will no longer need to reinstall the entire mod from scratch, as was the case before. It will be enough to simply update only the changed components.
  - You can also add your own local mods and now, you can even edit them!
- **Full launcher customization and other changes:**
  - You can now customize the launcher to suit your preferences: ABSOLUTELY EVERYTHING! The background music, the splash screen sound, the background, the color of backgrounds, the color of text and other elements, and so on!

### Changed

- **YLauncher is now DELTAHUB!** This is more than just a name change: the launcher has been rebranded and is now a full-fledged platform for not only translations, but for any mods. You now have a huge library with a convenient search function at your disposal.
- **A completely new interface!** The launcher has received a fully redesigned look that is more modern and convenient. Finally!
  - **Updated startup screen:** Now, when you launch the launcher, you are greeted not by just an icon, but by an animated splash screen. You can turn it off in the settings.
  - **Built-in mod library:** All your installed mods are now in one place, where you can configure anything you want, such as whether to launch a mod immediately without any extra settings, or to set up mods for each chapter separately. Also, the DEMO VERSION checkbox has been moved from the settings to the library.
- **Full launcher customization and other changes:**
  - The launcher now runs even faster. The basic initialization has been sped up many times over, and you can make the launcher start even faster by disabling the splash screen in the settings.
  - The button to update the interface and mod information is now located to the right of the Settings button.
  - Now, when you launch the game with a mod, the files are no longer mindlessly copied into the game folder. Instead, the original files are moved to a temporary folder while the game is running, and when the game ends, the mod files are deleted from the game folder, and the original files are returned to their place.
  - Many other minor changes, which I advise you to check out for yourself

### Removed

- **Full launcher customization and other changes:**
  - The Erase button is gone; in its place, the save manager has been moved from the settings.

## [1.7.4] - 2025-07-23

### Fixed

- Minor bug fixes + fixes for MacOS issues.

## [1.7.3] - 2025-07-19

### Fixed

- Minor bug fixes.

## [1.7.2] - 2025-07-18

### Fixed

- **A few bug fixes!**
- Now, each time you launch, it will not constantly ask you to re-select the game folder.
- The online counter used to jump around like crazy, but now it shouldn't.
- The launcher window should now always appear on top of the screen, and you don't have to constantly click on it in the taskbar to open it.

## [1.7.1] - 2025-07-16

### Added

- Now, while the launcher is starting, you can look at a cool icon that appears in the center of the screen (Ahahahah).
- Now, when exporting save slots, if they were completed, not only the main file is exported, but also the completion file associated with it.

### Changed

- **Micro-update!**

### Fixed

- For some, the launcher did not start properly after the last patch, and for others, the launcher could freeze almost every 5 seconds. In this update, I tried to fix this.

## [1.7.0] - 2025-07-15

### Added

- **Full support for the Deltarune demo version!**
- Now you can launch and manage the demo version of the game directly from the launcher without any extra hassle!
- If you haven't installed the DEMO version yet, you can download it from scratch in the launcher thanks to the Full Installation feature!
- Automatic search and installation of the demo version, including downloading the latest build directly from the interface.
- Fully compatible with Steam.
- New "Backup Server" feature: now, even if the main servers are unavailable, you can always download the translation you need.
- Support for new archive formats: now the launcher works easily not only with ZIP, but also with RAR files.
- An online counter has been added, which displays the number of players who launched the game through the launcher.

### Changed

- **Improved translation manager:**
- Improved system for searching and downloading translations: faster, more convenient, more stable!
- **Interface updates:**
- The launcher's interface has become even more user-friendly, and compatibility with Linux and macOS has been improved.
- Advanced dialogues for saving and managing translations.
- Improved adaptability, new tips, and quick access to the necessary functions.
- **Additional improvements and fixes:**
- Builds on MacOS are now immediately signed, and you do not need to constantly run them from the console.
- Improved support for custom executable files for advanced users.

### Fixed

- Optimized work with the Internet and temporary files, fixed rare errors when downloading translations.
- Increased stability on all supported systems.

## [1.6.0] - 2025-07-12

### Added

- New feature: Save Manager! Now you can manage your saves directly in the launcher.
- How to open: Go to "Settings" and click the new "Saves" button.
- Collections: Create separate "collections" of saves for each chapter. This is ideal for storing saves from different playthroughs (for example, "pacifist" and "genocide") and not getting confused.
- Backup: Easily copy saves from the main slots to any collection and back. You can copy one selected slot or all three at once.
- Direct editing: For advanced users! Just double-click on an occupied slot to open a simple editor and manually change the values in the save file. Soon there will be a much more convenient and understandable editor!
- Added support for animated .gif as a background.

### Changed

Interface and usability improvements:

- The launcher window can now be stretched, and its size is saved after closing.
- Completely redesigned appearance: navigation through chapters is moved to the center, and the Telegram and Discord buttons are now always at hand on the main screen.
- Now the launcher itself understands when to launch the game without changes.

Other changes:

- The auto-update logic has been slightly updated.

### Fixed

- Minor bugs have been fixed.

### Removed

- The "Forced launch" checkbox has been removed.

## [1.5.3] - 2025-07-06

### Added

- More extensive support for MacOS systems (Supports all architectures, but only if the version is above 11.0).

### Fixed

- Visual bugs with local translations have been fixed.

## [1.5.2] - 2025-07-05

### Fixed

- Minor fixes and bug fixes, especially with the fact that translations were not shown on the first installation.

## [1.5.1] - 2025-06-30

### Fixed

- For those who received an error about a lack of access rights to the game folder, the launcher now tries to fix this automatically, and if it fails, it displays a message asking you to run as an administrator or manually change the folder rights.

## [1.5.0] - 2025-06-28

### Added

- **2 New features: Direct launch and Your own translation!** By enabling direct launch, when you launch the game through the launcher, selecting the desired chapter (Chapter tab), the game will start immediately from that chapter, without the need to first select the chapter separately in the main menu of the game. Due to technical problems, it only works on Windows/Linux, and is also not compatible with launching through Steam.
- **The second feature is Your own translation**, now you can add your own translation/mod/changes for each chapter separately, your added translation is saved in the list and you can select several custom translations and switch between them, if you are too lazy to add a translation for each chapter, you can take an archive that contains everything you need, and also in the folders with chapters, and just add the translation specifically through the Main menu of the game tab (Since everything there works on the root folder). You can give any name to your translation separately, and the most interesting thing is that you can add your own translation directly from a URL without the need to download anything separately.
- A little more compatibility with MacOS has been added.

### Changed

- Now the No Changes option is grayer, local translations (Which you added) are always yellow and at the top of the list, and the main translations are white if they have not yet been downloaded, green if they have been downloaded and do not need to be updated, and orange if they have been downloaded but need to be updated.
- All new features are fully compatible with each other, including Shortcuts.

### Fixed

- Problems with a lack of rights for some users have been fixed.
- Several critical bugs that could lead to the launcher freezing or incorrect operation have been fixed.

## [1.4.2/1.4.3] - 2025-06-23

### Fixed

- The problem with the normal display of text in descriptions has been fixed.
- Several more critical bugs have been fixed.

## [1.4.0/1.4.1] - 2025-06-23

### Added

- **New feature: Shortcuts! (Hey!)** Now you can create a shortcut to launch with your settings. Just set everything up as you like, click "Shortcut", and the launcher will create a special launch file. When you click on it, the game will start with the selected translations and settings, and the launcher itself will not even appear on the screen.
- "Change log" has been added.
- A check and a warning have been added when selecting a chapter folder instead of a game folder.

### Changed

- The "Update" button has been replaced with "Shortcut". The list of translations is now updated automatically on launch. However, you can now perform a Check for Updates, right from the settings menu.
- The launcher's core has been changed, which made it much more stable and pleasant.
- Now by default the launcher has a new beautiful Deltarune theme, but in the settings you can still choose the Legacy Theme, which will return the old, good look of the launcher up to 1.4.0

### Fixed

- 2 critical bugs have been fixed, one of which did complete nonsense when the data.win file was missing in the game folder.
