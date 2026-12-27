# Skywitness

Checks claims about physical change at a place against free satellite images, and shows the evidence.

**Status:** early. It can measure the burnt area of one wildfire. It does not read or judge claims yet. See [SPEC.md](SPEC.md) for the plan.

## Try it

You need Podman. The first run builds the dev container.

```
.devcontainer/run.sh uv sync
.devcontainer/run.sh uv run skywitness measure \
    --bbox 0.359137 40.816165 0.622263 40.951723 --before 2025-06-28 --after 2025-07-15
```

This measures the July 2025 fire near Paüls, Spain. `--before` and `--after` are limits: the closest clear satellite pass outside them is used. No account or key is needed.

## Credits

Contains modified Copernicus Sentinel data 2025. Images are read from [Earth Search](https://earth-search.aws.element84.com/v1). All sources and licences are in [docs/sources.md](docs/sources.md).

Code: [Apache-2.0](LICENSE).
