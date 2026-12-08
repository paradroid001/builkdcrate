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

Each project uses `/projects/<project>/src` for source code and `/projects/<project>/crate` for everything else. Mount the project's source directory at `src` and its persistent crate directory at `crate`; the crate contains `conf`, `logs`, `bin` build artifacts, and `history.json`. Optional devcontainer bind mounts are shown for the repository's `example` directory at `/projects/example/src` and `.devcontainer/projects/example` at `/projects/example/crate`.

`GET /api/projects` lists mounted projects and their available kits and variants. Kit-to-compiler mappings are stored per project in `/projects/<project>/crate/conf/kits.json` and recreated from detected defaults when absent. Automatically generated kit names include the detected compiler name and version. `GET /api/projects/<project>/options?kit=<kit>&variant=<variant>` configures that combination and returns its available CMake targets. `POST /api/projects/<project>/build` starts a background build with a kit, variant, and target, returning a job ID. Artifacts and build files are isolated under `/projects/<project>/crate/bin/<kit>/<variant>`. Build output and status are persisted under `/projects/<project>/crate/logs`, and build history is stored in `/projects/<project>/crate/history.json`. Poll `GET /api/logs/<job>?offset=<bytes>` for incremental output and completion status. The dashboard performs this polling, displays the log live, and provides output-directory browsing.

`POST /api/projects` creates `src` and `crate` for a new project, with `crate/conf` and `crate/bin` initialized. Pass `{"name":"example"}` to create normal directories, or include `"source_directory":"/path/to/source"` and optionally `"crate_directory":"/path/to/crate"` to bind-mount existing directories visible inside the container. Without `crate_directory`, `crate` remains a normal directory. Existing crate configuration and artifacts are preserved. If the container's sudo policy requires authentication, include `"sudo_password":"..."`; the password is passed to sudo over stdin rather than as a command argument. Mount operations run through a root-owned helper that is the only command permitted by the `buildcrate` user's sudo policy. The container still needs `CAP_SYS_ADMIN` at runtime; the devcontainer configuration adds that capability. `DELETE /api/projects/<project>` unmounts `src` and `crate` when they are mount points, then deletes the project directory; mounted directory contents remain intact. Use an optional JSON body containing the same `sudo_password` field when authentication is required. The dashboard provides directory pickers, masked password, and project controls for the same operations. Rebuild the image to install the updated mount helper.
