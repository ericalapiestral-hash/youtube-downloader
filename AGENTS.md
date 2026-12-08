# Connector releases

Publish completed app improvements, fixes, and additions as automatic updates. Bump `VERSION` and record the changes in `README.md`. After local validation, push the release commit to `main` to run `.github/workflows/release.yml`.

Wait for the Windows build, packaged executable startup, and update and rollback checks to pass. Resolve any failures before releasing. After publication, verify that GitHub reports the expected version as the latest release and that the app's updater can detect and stage the package with its published checksum.
