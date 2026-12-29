# Skywitness

Checks claims about physical change at a place against free satellite images, and shows the evidence.

**Status:** early. It checks English claims about burnt area (also of a whole province), lakes that lost water and cleared forest, on a website, on the command line and through an HTTP API. A result can be saved as an image or a PDF, with its sources and credits. Fires and lakes can go back to 1985. It is not ready for the public. The [write-up](docs/write-up.md) tells what it does, how well, and what we learned. See [SPEC.md](SPEC.md) for the plan and [next steps](docs/next-steps.md) for where to go on.

## Try it

You need Podman, and a model file for reading the claim. Get the model first. It is 4.6 GB, free and under Apache-2.0:

```
mkdir -p ~/.local/share/skywitness/models && cd ~/.local/share/skywitness/models
curl -LO https://huggingface.co/ggml-org/gemma-4-E4B-it-GGUF/resolve/main/gemma-4-E4B-it-Q4_0.gguf
echo "a555b900214b477d8880e7832e0b8925e139b0159640036b09fe472b6f2097f2  gemma-4-E4B-it-Q4_0.gguf" | sha256sum -c
```

Then, in the folder of this repository. The first run builds the dev container:

```
cp .env.example .env                  # then set a database password in it, in both places
deploy/dev_db.sh                      # saved checks, on port 5433 of this machine only
evals/llm_server.sh gemma-4-E4B-it-Q4_0.gguf
.devcontainer/run.sh uv sync
.devcontainer/run.sh uv run skywitness check "The fire near Paüls burned 5,000 hectares in July 2025."
```

It shows the places it found and stops. Nothing is measured before you confirm the place:

```
.devcontainer/run.sh uv run skywitness confirm CHECK_ID --place 1
```

### On the website

The same website as the demo, but it checks new claims. It has no accounts and no limits, so do not open it to the internet:

```
.devcontainer/run.sh sh -c "cd web && npm ci && npm run build"
SKYWITNESS_PUBLISH=8000 .devcontainer/run.sh uv run uvicorn skywitness.api:app --host 0.0.0.0
```

Then open http://127.0.0.1:8000. The API is described at http://127.0.0.1:8000/docs.

You can also paste a link to an English article. Code finds sentences in it that can be checked, and you pick one. The model never reads the article, and nothing of it is saved.

Each check has its own address, and "Past checks" lists all of them. Below the evidence you can copy a text with all sources, save the card as an image, or print it as a PDF. Checks are kept for good. Their pictures are deleted after 90 days and drawn again when you open the check. Visitors can report a wrong result. Read the reports with:

```
.devcontainer/run.sh uv run skywitness reports
```

### One fire, without a claim

This needs no model and no database:

```
.devcontainer/run.sh uv run skywitness measure \
    --bbox 0.359137 40.816165 0.622263 40.951723 --before 2025-06-28 --after 2025-07-15
```

`--before` and `--after` are limits: the closest clear satellite pass outside them is used. No account or key is needed.

## The demo website

The demo is at https://rkoslowski.github.io/skywitness/. `web/` replays finished checks on a map, with a slider between the images from before and after. It is only files: no server and no model. It checks no new claims, unless the API serves it, as above.

```
SKYWITNESS_PUBLISH=8000 .devcontainer/run.sh sh -c "cd web && npm ci && npm run dev"
```

`npm run build` writes the site to `web/dist`, for any web server. A change in `web/` on `main` is published by `.github/workflows/pages.yml`. To run the example checks again, start the model server first:

```
.devcontainer/run.sh uv run python web/export.py
```

## Credits

Contains modified Copernicus Sentinel data 2019 to 2026. Landsat images courtesy of the U.S. Geological Survey. Farm fields: © ESA WorldCover project 2021, CC BY 4.0. Places are searched with Nominatim, © OpenStreetMap contributors, ODbL. Images are read from [Earth Search](https://earth-search.aws.element84.com/v1) and [Planetary Computer](https://planetarycomputer.microsoft.com). The demo map comes from [OpenFreeMap](https://openfreemap.org), © OpenMapTiles, data from OpenStreetMap. All sources and licences are in [docs/sources.md](docs/sources.md).

Fonts: [B612](src/skywitness/fonts/B612-LICENSE) and [Besley](src/skywitness/fonts/Besley-LICENSE), SIL Open Font License 1.1.

Code: [Apache-2.0](LICENSE).
