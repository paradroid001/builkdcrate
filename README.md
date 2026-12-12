## BUILDCRATE
A collection of build tools and a build dashboard

## Building the container
```
cd <buildcrate directory>
docker build -t buildcrate -f docker/Dockerfile .
```

For the smaller Debian Bookworm-based multi-stage image:

```sh
docker build -t buildcrate-slim -f docker/Dockerfile_slim .
```

The slim image retains the Buildctrl build toolchains but downloads and stages
them outside the final layer and removes package metadata, documentation, and
language/tool caches.

This devcontainer contains build tools - gcc, cmake, and others, to be used by other projects. These projects would mount their source code into the container and use FastAPI endpoints to configure project properties and build parameters and configure workflows to be able to run builds via cmake, make, and other build tools for various platforms.

The FastAPI build bridge source is in `buildctrl`. JSON endpoints are under `/api/`, and dashboard pages are under `/dashboard/`.

`GET /api/` returns the current tool snapshot as JSON. `GET /dashboard/` renders the same snapshot as a lightweight Jinja HTML dashboard. The snapshot covers compilation, build, documentation, and runtime-testing tools.

Tools and additional installation roots are configured in `buildctrl/tool_catalog.json`. Availability is refreshed on each request, and an alternate catalog can be selected with `BUILDCTRL_TOOL_CATALOG`. Extra colon-separated search directories can be supplied through `BUILDCTRL_TOOL_SEARCH_PATH`.

The externally mounted `/projects` directory is the user workspace. Buildcrate stores every managed project under `/projects/.crates/<project>`. A project's `src` entry is a symlink to the source directory selected by the user, while the persistent `crate` directory contains `conf`, `logs`, `bin` build artifacts, and `history.json`.

`GET /api/projects` lists managed projects and their available kits and variants. Kit-to-compiler mappings are stored per project in `/projects/.crates/<project>/crate/conf/kits.json` and recreated from detected defaults when absent. Automatically generated kit names include the detected compiler name and version. `GET /api/projects/<project>/options?kit=<kit>&variant=<variant>` configures that combination and returns its available CMake targets. `POST /api/projects/<project>/build` starts a background build with a kit, variant, and target, returning a job ID. Artifacts and build files are isolated under `/projects/.crates/<project>/crate/bin/<kit>/<variant>`. Build output and status are persisted under `/projects/.crates/<project>/crate/logs`, and build history is stored in `/projects/.crates/<project>/crate/history.json`. Poll `GET /api/logs/<job>?offset=<bytes>` for incremental output and completion status. The dashboard performs this polling, displays the log live, and provides output-directory browsing.

`POST /api/projects` requires a name and source directory, for example `{"name":"example","source_directory":"/projects/example"}`. It creates `/projects/.crates/example`, links `src` to the selected source directory, and initializes `crate/conf` and `crate/bin`. If an external mount changes and the stored link becomes invalid, the dashboard flags the project and allows a replacement source directory to be selected. `PATCH /api/projects/<project>/source` accepts `{"source_directory":"/new/path"}` and atomically updates the link. `DELETE /api/projects/<project>` deletes only the managed project directory and leaves the linked source directory untouched. The dashboard provides source directory pickers and the same project controls.
