# Publishing to PyPI (maintainer guide)

FreeAgent6 publishes with PyPI **trusted publishing** (OIDC) — no API
token is stored in GitHub or anywhere else. The release workflow
(`.github/workflows/release.yml`) already builds the sdist + wheel on a
version tag; the PyPI upload step stays gated behind the
`PUBLISH_TO_PYPI` repository variable until the project is registered.

## One-time setup

1. Create a PyPI account and enable two-factor authentication.
2. On PyPI, go to *Your projects → Publishing → Add a pending
   publisher* and enter:
   - PyPI project name: `freeagent6`
   - Owner: the GitHub account/organisation that owns this repository
   - Repository name: `freeagent6`
   - Workflow name: `release.yml`
   - Environment name: `pypi` (create this environment under the
     repository's *Settings → Environments* if it does not exist)
3. In the GitHub repository, set the Actions variable
   `PUBLISH_TO_PYPI` to `true`
   (*Settings → Secrets and variables → Actions → Variables*).
4. Push a version tag (see below). The first successful upload
   converts the pending publisher into a regular trusted publisher.

## Cutting a release

1. Roll the changelog's *Unreleased* section into a dated version
   section and bump the version in `pyproject.toml` and
   `freeagent6/__init__.py` (a test enforces they match).
2. Run the full test suite and the secret scanner:
   `python3 -m unittest discover -s tests` and
   `python3 -m freeagent6 scan-secrets .`
3. Build locally to sanity-check metadata:
   `python3 -m pip wheel . -w dist --no-deps` (and, with the `build`
   package installed, `python3 -m build` for sdist + wheel, then
   `twine check dist/*`).
4. Tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`.
   The workflow builds, creates the GitHub release from the changelog
   section, and — once enabled — uploads to PyPI via trusted
   publishing.
5. After the first PyPI release, restore the PyPI badge in the README
   and verify `pipx install freeagent6` / `pip install freeagent6`
   from a clean environment.

## Rules

- Never publish with a long-lived API token when trusted publishing is
  available; never commit tokens or `.env` files (the secret scanner
  and CI enforce this).
- Version numbers are never reused on PyPI; a bad release gets a new
  patch version, not a re-upload.
