# Release Process

This repository follows Semantic Versioning. The package starts at `0.1.0`;
the initial framework has not yet been released. There is no automated release
pipeline, package-index publication or container registry configured.

1. Validate the release and update `CHANGELOG.md`.
2. Create a release tag on the reviewed commit.
3. Create a release in GitHub.
4. Communicate the release to its users.

## Release Steps in Poetry

Activate the dedicated Python 3.13 conda environment and run:

```sh
make install
make check
make build
poetry version
```

Update the version without a leading `v`:

```sh
poetry version 0.1.0
```

Update the FastAPI application version to match. Move the applicable changelog
entries under the version and release date, leaving an `Unreleased` section.
Repeat `make check` and `make build` and review the final diff.

If a container is part of the release, run `make podman-build` and verify the
dataset catalog, national summary, provider pagination, demonstration endpoint
and `/openapi.json` using `make podman-run`. Check the image contains the intended
monthly snapshots. Wheel deployments must configure `SQUAD_NHS_DATA_DIR` separately.

After the approved release change is merged, tag the reviewed commit:

```sh
git tag -a v0.1.0 -m "Release v0.1.0"
git push origin v0.1.0
```

## Make Release in GitHub

Create a GitHub release using the version tag and changelog notes. Attach the
wheel and source distribution from `dist/` if required. Package-index or
container-registry publication needs a separately agreed destination,
permissions and credentials; do not assume one exists.

## Additional Information

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines. If a release
is defective, publish a new version rather than rewriting an existing tag.
