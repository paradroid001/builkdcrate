## BUILDCRATE
A collection of build tools and a build dashboard

## Building the container
```
cd <buildcrate directory>
docker build -t buildcrate -f docker/Dockerfile .
```

This devcontainer contains build tools - gcc, cmake, and others, to be used by other projects. These projects would mount their source code into the container and use FastAPI endpoints to configure project properties and build parameters and configure workflows to be able to run builds via cmake, make, and other build tools for various platforms.

The FastAPI build bridge source is in `buildctrl`. JSON endpoints are under `/api/`, and dashboard pages are under `/dashboard/`.

`GET /api/` returns the current tool snapshot as JSON. `GET /dashboard/` renders the same snapshot as a lightweight Jinja HTML dashboard. The snapshot covers compilation, build, documentation, and runtime-testing tools.

Tools and additional installation roots are configured in `buildctrl/tool_catalog.json`. Availability is refreshed on each request, and an alternate catalog can be selected with `BUILDCTRL_TOOL_CATALOG`. Extra colon-separated search directories can be supplied through `BUILDCTRL_TOOL_SEARCH_PATH`.

Each external project uses `/projects/<project>/conf`, `/projects/<project>/src`, and `/projects/<project>/bin`. Mount a project's contents, with whatever internal layout it already uses, into `src`; persist serialized project state in `conf`; and export build artifacts from `bin`. The devcontainer mounts the repository's `example` directory at `/projects/example/src`, with development state directories mounted alongside it.

`GET /api/projects` lists mounted projects and their available kits and variants. Kit-to-compiler mappings are stored per project in `/projects/<project>/conf/kits.json` and recreated from detected defaults when absent. Automatically generated kit names include the detected compiler name and version. `GET /api/projects/<project>/options?kit=<kit>&variant=<variant>` configures that combination and returns its available CMake targets. `POST /api/projects/<project>/build` starts a background build with a kit, variant, and target, returning a job ID. Artifacts and build files are isolated under `/projects/<project>/bin/<kit>/<variant>`. Build output and status are persisted under `/projects/<project>/conf/logs`. Poll `GET /api/logs/<job>?offset=<bytes>` for incremental output and completion status. The dashboard performs this polling, displays the log live, and provides output-directory browsing.

`POST /api/projects` creates `conf`, `src`, and `bin` for a new project. Pass `{"name":"example"}` to leave source mounting for later, or include `"source_directory":"/path/to/source"` to bind-mount a directory already visible inside the container. If the container's sudo policy requires authentication, include `"sudo_password":"..."`; the password is passed to sudo over stdin rather than as a command argument. Mount operations run through a root-owned helper that is the only command permitted by the `buildcrate` user's sudo policy. The container still needs `CAP_SYS_ADMIN` at runtime; the devcontainer configuration adds that capability. `DELETE /api/projects/<project>` unmounts `src` when it is a mount point, then deletes the project directory; use an optional JSON body containing the same `sudo_password` field when authentication is required. The dashboard provides masked password and project controls for the same operations.
